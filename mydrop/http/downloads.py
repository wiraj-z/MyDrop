"""List shared files and stream individual downloads, previews and archives."""

from __future__ import annotations

import json
import os
import re
import shutil
import zipfile
from contextlib import suppress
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


def list_files(request: Handler) -> None:
    settings = request.server.settings
    with request.server.events:
        version = request.server.version
        clipboard = None
        if settings.mode == "both" and settings.text_bytes:
            clipboard = {
                "text": request.server.clipboard,
                "revision": request.server.text_revision,
                "limit": settings.text_bytes,
            }
    files = []
    try:
        for name, path in () if settings.mode == "receive" else shared_files(settings):
            with suppress(FileNotFoundError):
                info = path.stat(follow_symlinks=False)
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
        "maxBytes": settings.max_bytes,
        "refresh": settings.refresh,
    }
    request.respond(json.dumps(data).encode(), "application/json")


def send_archive(request: Handler) -> None:
    request.send_response(200)
    request.send_header("Content-Type", "application/zip")
    request.send_header("Content-Disposition", 'attachment; filename="MyDrop.zip"')
    request.end_headers()
    with (
        suppress(ConnectionError, TimeoutError),
        zipfile.ZipFile(request.wfile, "w", strict_timestamps=False) as archive,
    ):
        for filename, file in shared_files(request.server.settings):
            with suppress(FileNotFoundError):
                archive.write(file, filename)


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
