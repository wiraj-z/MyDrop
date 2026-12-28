"""List shared files and stream individual downloads, previews and archives."""

from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import quote

from ..storage import safe_path, shared_files

if TYPE_CHECKING:
    from .handler import Handler

PREVIEWS = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".mp4": "video/mp4",
    ".webm": "video/webm",
}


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


def identity(info):
    # Windows stat reports creation time as ctime, but fstat can report change time.
    stamp = info.st_birthtime_ns if sys.platform == "win32" else info.st_ctime_ns
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, stamp


def fingerprint(entries):
    digest = hashlib.sha256()
    for name, _, info in sorted(entries, key=lambda entry: entry[0]):
        digest.update(json.dumps((name, identity(info))).encode())
    return digest.hexdigest()


def list_files(request: Handler) -> None:
    settings = request.server.settings
    with request.server.events:
        version = request.server.version
        clipboard = None
        if settings.clipboard_enabled:
            clipboard = {
                "text": request.server.clipboard,
                "revision": request.server.text_revision,
                "limit": settings.text_bytes,
            }
    files = []
    entries = []
    try:
        for name, path in shared_files(settings) if settings.allow_downloads else ():
            with suppress(FileNotFoundError):
                info = path.stat(follow_symlinks=False)
                entries.append((name, path, info))
                files.append(
                    {
                        "name": name,
                        "size": info.st_size,
                        "modified": info.st_mtime,
                        "preview": PREVIEWS.get(path.suffix.lower()),
                    }
                )
    except OSError:
        return request.send_error(500)
    files.sort(key=lambda item: item["modified"], reverse=True)
    data = {
        "version": version,
        "clipboard": clipboard,
        "folders": settings.folders,
        "chunkBytes": settings.chunk_bytes,
        "parallel": min(settings.uploads, (settings.connections + 1) // 2),
        "mode": settings.mode,
        "files": files,
        "archive": fingerprint(entries),
        "maxBytes": settings.max_bytes,
        "refresh": settings.refresh,
    }
    request.respond(json.dumps(data).encode(), "application/json")


class ArchiveChanged(Exception):
    """The requested listing is no longer available."""


def prepare_archive(settings, query, output, temporary):
    entries = [
        (name, path, path.stat(follow_symlinks=False)) for name, path in shared_files(settings)
    ]
    if query and query != "listing=" + fingerprint(entries):
        raise ArchiveChanged
    # ZIP_STORED plus conservative allowances for ZIP64 records and filenames.
    needed = 128 + sum(info.st_size + 256 + 2 * len(name.encode()) for name, _, info in entries)
    if needed + settings.reserve_bytes > shutil.disk_usage(temporary).free:
        raise OSError(errno.ENOSPC, "Not enough space")

    with zipfile.ZipFile(output, "w", strict_timestamps=False) as archive:
        for name, path, info in entries:
            if safe_path(settings, name) != path or not path.is_file(follow_symlinks=False):
                raise ArchiveChanged
            with path.open("rb") as src:
                before = os.fstat(src.fileno())
                if identity(before) != identity(info):
                    raise ArchiveChanged
                member = zipfile.ZipInfo.from_file(path, name, strict_timestamps=False)
                with archive.open(member, "w") as dst:
                    remaining = info.st_size
                    while remaining:
                        block = src.read(min(remaining, shutil.COPY_BUFSIZE))
                        if not block:
                            raise ArchiveChanged
                        dst.write(block)
                        remaining -= len(block)
                after = os.fstat(src.fileno())
                if identity(after) != identity(before) or after.st_ctime_ns != before.st_ctime_ns:
                    raise ArchiveChanged
    output.flush()
    with zipfile.ZipFile(output) as completed:
        if [(m.filename, m.file_size) for m in completed.infolist()] != [
            (name, info.st_size) for name, _, info in entries
        ]:
            raise ArchiveChanged
    for name, path, info in entries:
        if safe_path(settings, name) != path or identity(
            path.stat(follow_symlinks=False)
        ) != identity(info):
            raise ArchiveChanged
    size = output.seek(0, os.SEEK_END)
    output.seek(0)
    return size


def send_archive(request: Handler) -> None:
    server = request.server
    if not server.archive_slot.acquire(blocking=False):
        return request.send_error(503, "Another ZIP is in progress. Try again shortly.")
    started = False
    try:
        temporary = Path(tempfile.gettempdir()).resolve()
        if temporary.is_relative_to(server.settings.folder.resolve()):
            return request.send_error(503, "ZIP needs temporary storage outside the shared folder.")
        with tempfile.TemporaryFile(dir=temporary) as output:
            size = prepare_archive(
                server.settings, request.path.partition("?")[2], output, temporary
            )
            # Once headers start, a delivery failure must terminate the response.
            started = True
            with suppress(OSError):
                request.send_response(200)
                request.send_header("Content-Type", "application/zip")
                request.send_header("Content-Disposition", 'attachment; filename="MyDrop.zip"')
                request.send_header("Content-Length", str(size))
                request.end_headers()
                shutil.copyfileobj(output, request.wfile, shutil.COPY_BUFSIZE)
    except (ArchiveChanged, FileNotFoundError):
        if started:
            return
        request.send_error(409, "Shared files changed. Refresh the list and try again.")
    except (OSError, ValueError, zipfile.BadZipFile, zipfile.LargeZipFile) as exc:
        if started:
            return
        if getattr(exc, "errno", None) in (errno.ENOSPC, getattr(errno, "EDQUOT", -1)):
            return request.send_error(507, "Not enough temporary space for the ZIP.")
        request.send_error(500, "ZIP unavailable. Check file permissions and temporary storage.")
    finally:
        server.archive_slot.release()


def send_file(request: Handler, name: str) -> None:
    path = safe_path(request.server.settings, name)
    try:
        if not path or not path.is_file(follow_symlinks=False):
            return request.send_error(404)
        src = path.open("rb")
    except OSError:
        return request.send_error(404)
    with src, suppress(ConnectionError, TimeoutError):
        size = os.fstat(src.fileno()).st_size
        header = request.headers.get("Range")
        try:
            start, stop = byte_range(header, size)
        except ValueError:
            request.send_response(416)
            request.send_header("Content-Range", f"bytes */{size}")
            request.end_headers()
            return
        request.send_response(206 if header else 200)
        request.send_header("Accept-Ranges", "bytes")
        if header:
            request.send_header("Content-Range", f"bytes {start}-{stop - 1}/{size}")
        mime = PREVIEWS.get(path.suffix.lower()) if request.path.endswith("?preview") else None
        request.send_header("Content-Type", mime or "application/octet-stream")
        if not mime:
            request.send_header(
                "Content-Disposition",
                "attachment; filename*=UTF-8''" + quote(path.name),
            )
        request.send_header("Content-Length", str(stop - start))
        request.end_headers()
        src.seek(start)
        while start < stop:
            data = src.read(min(stop - start, shutil.COPY_BUFSIZE))
            if not data:
                break
            request.wfile.write(data)
            start += len(data)
