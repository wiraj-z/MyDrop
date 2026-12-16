"""Shared file naming, partial uploads and download ranges."""
from contextlib import contextmanager, suppress
import errno
import secrets
import stat
import hashlib
import os
import re
import shutil
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path

from filelock import FileLock, Timeout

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
            # Filesystem without hard links: claim the name, then swap in.
            try:
                fd = os.open(candidate, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                n += 1
                continue
            os.close(fd)
            try:
                os.replace(tmp_path, candidate)
            except OSError:
                candidate.unlink(missing_ok=True)
                raise
            return candidate


def valid_name(name):
    return (name not in {"", ".", ".."} and not name.startswith(".")
            and not any(c in name for c in "/\\\x00:")
            and not Path(name).drive)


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
            if path.is_file(follow_symlinks=False):
                yield name, path
            elif settings.folders and path.is_dir() and name != "_app":
                yield from visit(path)
    yield from visit(settings.folder)


def byte_range(header, size):
    if not header:
        return 0, size
    match = re.fullmatch(r"bytes=([0-9]*)-([0-9]*)", header)
    if not match:
        raise ValueError
    first, last = match.groups()
    start = int(first) if first else max(0, size - int(last))
    stop = min(size, int(last) + 1) if first and last else size
    if start >= stop:
        raise ValueError
    return start, stop


@dataclass
class Transfer:
    name: Path
    total: int
    path: Path
    offset: int = 0
    saved: Path | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)


class Transfers:
    """Keep retry state for this session. Never reuse a client ID as a path."""
    def __init__(self, folder):
        self.folder = folder
        self.items = {}
        self.lock = threading.Lock()
        # Servers sharing a folder coordinate active reservations, including
        # plain PUTs. Keep the lock outside the public file listing.
        key = hashlib.sha256(os.fsencode(folder.resolve())).hexdigest()
        self.writer = FileLock(Path(tempfile.gettempdir()) / f"mydrop-{key}.lock",
                               thread_local=False, blocking=False)

        self.writers = 0
        self.owner = secrets.token_hex(16)
        self.lease = FileLock(folder / f".upload-{self.owner}.lock", thread_local=False)

    def start(self):
        self.lease.acquire()
        # Only clean files with a matching abandoned MyDrop session lock.
        for marker in self.folder.glob(".upload-*.lock"):
            if marker.name == Path(self.lease.lock_file).name or not re.fullmatch(r"\.upload-[a-f0-9]{32}\.lock", marker.name):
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
        return tempfile.NamedTemporaryFile(dir=self.folder, prefix=f".upload-{self.owner}-",
                                           suffix=".tmp", delete=False)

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

    def get(self, uid, name, total):
        with self.lock:
            if uid not in self.items:
                tmp = self.temporary()
                tmp.close()
                self.items[uid] = Transfer(name, total, Path(tmp.name))
            return self.items[uid]

    def discard(self, uid):
        with self.lock:
            transfer = self.items.get(uid)
            if transfer and not transfer.saved and transfer.lock.acquire(False):
                try:
                    transfer.path.unlink(missing_ok=True)
                    del self.items[uid]
                finally:
                    transfer.lock.release()

    def close(self):
        for uid in list(self.items):
            self.discard(uid)
        if self.lease.is_locked:
            self.lease.release()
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
