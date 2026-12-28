"""File visibility, collision-free naming and partial upload storage."""

import errno
import hashlib
import os
import re
import secrets
import shutil
import stat
import sys
import tempfile
import threading
import time
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path

from filelock import FileLock, Timeout


def rename_exclusive(source, destination):
    """Publish in one operation on filesystems without hard links."""
    if os.name == "nt":
        os.rename(source, destination)  # Windows refuses an existing target.
        return

    import ctypes

    libc = ctypes.CDLL(None, use_errno=True)
    src, dst = os.fsencode(source), os.fsencode(destination)
    if sys.platform == "linux" and hasattr(libc, "renameat2"):
        # AT_FDCWD, RENAME_NOREPLACE
        result = libc.renameat2(-100, src, -100, dst, 1)
    elif sys.platform == "darwin" and hasattr(libc, "renamex_np"):
        result = libc.renamex_np(src, dst, 4)  # RENAME_EXCL
    else:
        raise OSError(errno.ENOTSUP, "Atomic no-replace rename unavailable")
    if result:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))


def commit_upload(folder, tmp_path, name):
    """Move tmp_path into folder under name without ever overwriting a file."""
    src = Path(name)
    n = 0
    while True:
        candidate = folder / (name if n == 0 else f"{src.stem} ({n}){src.suffix}")
        try:
            os.link(tmp_path, candidate)  # atomic, fails if candidate exists
            return candidate
        except FileExistsError:
            n += 1
        except OSError as exc:
            if exc.errno not in (errno.EPERM, errno.ENOTSUP, errno.EXDEV):
                raise
            try:
                rename_exclusive(tmp_path, candidate)
                return candidate
            except FileExistsError:
                n += 1


def valid_name(name):
    return (
        name not in {"", ".", ".."}
        and not name.startswith(".")
        and not any(c in name for c in "/\\\x00:")
        and not Path(name).drive
    )


def hidden_on_windows(path):
    if os.name != "nt":
        return False
    if os.path.isreserved(path.name):
        return True
    try:
        return bool(path.stat().st_file_attributes & stat.FILE_ATTRIBUTE_HIDDEN)
    except FileNotFoundError:
        return False


def safe_path(settings, name):
    parts = name.split("/")
    if len(parts) > 1 and (not settings.folders or parts[0] == "_app"):
        return None
    path = settings.folder
    for part in parts:
        if not valid_name(part):
            return None
        path /= part
        if path.is_symlink() or path.is_junction() or hidden_on_windows(path):
            return None
    return path


def shared_files(settings):
    def visit(folder):
        for path in folder.iterdir():
            name = path.relative_to(settings.folder).as_posix()
            if safe_path(settings, name) is None:
                continue
            mode = path.stat(follow_symlinks=False).st_mode
            if stat.S_ISREG(mode):
                yield name, path
            elif settings.folders and stat.S_ISDIR(mode) and name != "_app":
                yield from visit(path)

    yield from visit(settings.folder)


@dataclass
class Transfer:
    name: Path
    total: int
    path: Path
    offset: int = 0
    saved: Path | None = None
    active: int = 0
    cancelled: bool = False
    retire: bool = False
    touched: float = field(default_factory=time.monotonic)
    lock: threading.Lock = field(default_factory=threading.Lock)


class Transfers:
    """Keep retry state for this session. Never reuse a client ID as a path."""

    limit = 65536
    idle_seconds = 30 * 60

    def __init__(self, folder):
        self.next_sweep = 0.0
        self.expired = False
        self.folder = folder
        self.items = {}
        self.pending_cleanup = set()
        self.lock = threading.Lock()
        # Servers sharing a folder coordinate active reservations, including
        # plain PUTs. Keep the lock outside the public file listing.
        key = hashlib.sha256(os.fsencode(folder.resolve())).hexdigest()
        self.writer = FileLock(
            Path(tempfile.gettempdir()) / f"mydrop-{key}.lock", thread_local=False, blocking=False
        )

        self.writers = 0
        self.owner = secrets.token_hex(16)
        self.lease = FileLock(folder / f".upload-{self.owner}.lock", thread_local=False)

    def start(self):
        self.lease.acquire()
        # Only clean files with a matching abandoned MyDrop session lock.
        for marker in self.folder.glob(".upload-*.lock"):
            if marker.name == Path(self.lease.lock_file).name or not re.fullmatch(
                r"\.upload-[a-f0-9]{32}\.lock", marker.name
            ):
                continue
            if marker.is_symlink():
                continue
            with suppress(Timeout, OSError):
                with FileLock(marker, blocking=False):
                    for path in self.folder.glob(marker.stem + "-*.tmp"):
                        if re.fullmatch(r"\.upload-[a-f0-9]{32}-[a-z0-9_]+\.tmp", path.name):
                            path.unlink(missing_ok=True)
                marker.unlink(missing_ok=True)

    def temporary(self):
        return tempfile.NamedTemporaryFile(
            dir=self.folder, prefix=f".upload-{self.owner}-", suffix=".tmp", delete=False
        )

    @contextmanager
    def writing(self):
        # One lease per process instance, regardless of the number of workers.
        with self.lock:
            if not self.writers:
                self.writer.acquire()
            self.writers += 1
        try:
            yield
        finally:
            with self.lock:
                self.writers -= 1
                if not self.writers:
                    self.writer.release()

    @contextmanager
    def use(self, uid, name, total, offset):
        # Pin the record before waiting for the per-upload lock. Never wait
        # for an upload while holding the registry lock.
        with self.lock:
            transfer = self.items.get(uid)
            if transfer is None and offset == 0 and len(self.items) < self.limit:
                with self.temporary() as tmp:
                    transfer = self.items[uid] = Transfer(name, total, Path(tmp.name))
            if transfer:
                transfer.active += 1
        if transfer is None:
            yield None
            return
        try:
            with transfer.lock:
                yield transfer
        finally:
            with self.lock:
                transfer.active -= 1
                transfer.touched = time.monotonic()
                if (transfer.cancelled or transfer.retire) and not transfer.saved:
                    self._discard(uid, transfer)

    def _discard(self, uid, transfer):
        transfer.cancelled = True
        if transfer.active:
            return False
        try:
            transfer.path.unlink(missing_ok=True)
        except OSError:
            return False  # keep ownership and retry at the next sweep
        del self.items[uid]
        return True

    def discard(self, uid):
        with self.lock:
            transfer = self.items.get(uid)
            return not transfer or transfer.saved is not None or self._discard(uid, transfer)

    def cleanup(self, path):
        # A transient failure after publication must not turn a save into a failed PUT.
        try:
            path.unlink(missing_ok=True)
        except OSError:
            with self.lock:
                self.pending_cleanup.add(path)

    def sweep(self, expired=False):
        now = time.monotonic()
        if now < self.next_sweep and (not expired or self.expired):
            return
        self.next_sweep = now + 30
        self.expired = expired
        with self.lock:
            for path in list(self.pending_cleanup):
                with suppress(OSError):
                    path.unlink(missing_ok=True)
                    self.pending_cleanup.remove(path)
            for uid, transfer in list(self.items.items()):
                if transfer.saved:
                    continue
                if transfer.active:
                    # Expiry stops future requests but lets an admitted final chunk finish.
                    transfer.retire |= bool(expired)
                elif expired or transfer.cancelled or now - transfer.touched >= self.idle_seconds:
                    self._discard(uid, transfer)

    def close(self):
        self.next_sweep = 0
        self.sweep(expired=True)
        if self.lease.is_locked:
            self.lease.release()
            # A failed unlink must leave a marker for next-start cleanup.
            if not self.pending_cleanup and all(t.saved for t in self.items.values()):
                with suppress(OSError):
                    Path(self.lease.lock_file).unlink(missing_ok=True)


def receive_chunk(stream, transfer, count, checksum):
    """Roll back an unverified chunk and keep the last acknowledged offset."""
    digest = hashlib.sha256()
    with transfer.path.open("r+b") as out:
        out.seek(transfer.offset)
        try:
            left = count
            while left:
                data = stream.read(min(left, shutil.COPY_BUFSIZE))
                if not data:
                    return 400
                out.write(data)
                digest.update(data)
                left -= len(data)
            if digest.hexdigest() != checksum:
                return 422
            out.flush()
            transfer.offset += count
        finally:
            out.truncate(transfer.offset)
    return 204
