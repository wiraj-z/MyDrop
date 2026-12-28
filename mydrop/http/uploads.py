"""Accept ordinary PUTs and verified resumable uploads."""

from __future__ import annotations

import errno
import re
import shutil
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import quote

from filelock import Timeout as LockTimeout

from ..storage import commit_upload, receive_chunk

if TYPE_CHECKING:
    from .handler import Handler


def handle_upload(request: Handler, path: Path) -> None:
    if not request.server.uploads.acquire(blocking=False):
        return request.send_error(503)
    try:
        with request.server.transfers.writing():
            receive(request, path)
    except LockTimeout:
        request.send_error(503)
    finally:
        request.server.uploads.release()


def receive(request: Handler, path: Path) -> None:
    lengths = request.headers.get_all("Content-Length")
    if not lengths:
        return request.send_error(411)
    if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit():
        return request.send_error(400)
    try:
        size = int(lengths[0])
    except ValueError:
        return request.send_error(400)

    settings = request.server.settings
    if settings.max_bytes is not None and size > settings.max_bytes:
        return request.send_error(413)
    try:
        if "Upload-Id" in request.headers:
            return receive_part(request, path, size, request.headers["Upload-Id"])
        with request.server.reserve(size) as written:
            # Only remove our own temporary file. Other servers may use this folder.
            out = request.server.transfers.temporary()
            tmp_path = Path(out.name)
            try:
                with out:
                    remaining = size
                    while remaining:
                        chunk = request.rfile.read(min(remaining, shutil.COPY_BUFSIZE))
                        if not chunk:
                            return request.send_error(400)
                        out.write(chunk)
                        written(len(chunk))
                        remaining -= len(chunk)
                path.parent.mkdir(parents=True, exist_ok=True)
                saved = commit_upload(path.parent, tmp_path, path.name)
                request.server.received(saved)
            finally:
                request.server.transfers.cleanup(tmp_path)
    except TimeoutError:
        return request.send_error(408)
    except ConnectionError:
        return
    except OSError as exc:
        return request.send_error(
            507 if exc.errno in (errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC)) else 500
        )
    request.send_response(201)
    request.send_header("Location", quote(saved.relative_to(settings.folder).as_posix()))
    request.send_header("Content-Length", "0")
    request.end_headers()


def receive_part(request: Handler, path: Path, size: int, uid: str) -> None:
    settings = request.server.settings
    try:
        total = int(request.headers["Upload-Length"])
        offset = int(request.headers["Upload-Offset"])
    except (ValueError, TypeError):
        return request.send_error(400)
    if (
        not re.fullmatch("[0-9a-f]{32}", uid)
        or offset < 0
        or offset + size > total
        or size > settings.chunk_bytes
        or (total and not size)
    ):
        return request.send_error(400)
    if settings.max_bytes is not None and total > settings.max_bytes:
        return request.send_error(413)
    with request.server.transfers.use(uid, path, total, offset) as transfer:
        if transfer is None:
            return request.send_error(409 if offset else 503)
        if transfer.cancelled or transfer.name != path or transfer.total != total:
            return request.send_error(409)
        if transfer.saved or offset < transfer.offset:
            # Consume repeated bytes before replying to a lost acknowledgement.
            if len(request.rfile.read(size)) != size:
                return request.send_error(400)
        elif offset != transfer.offset:
            return request.send_error(409)
        else:
            with request.server.reserve(total - offset):
                result = receive_chunk(
                    request.rfile, transfer, size, request.headers.get("Upload-SHA256")
                )
            if result != 204:
                return request.send_error(result)
        if transfer.cancelled:
            return request.send_error(409)
        if not transfer.saved and transfer.offset == total:
            path.parent.mkdir(parents=True, exist_ok=True)
            transfer.saved = commit_upload(path.parent, transfer.path, path.name)
            # A discard can arrive while the filesystem publishes the file.
            # Once publication wins, the receipt must remain replayable.
            transfer.cancelled = False
            request.server.transfers.cleanup(transfer.path)
            request.server.received(transfer.saved)
        request.send_response(201 if transfer.saved else 204)
        request.send_header("Upload-Offset", str(transfer.offset))
        if transfer.saved:
            request.send_header(
                "Location",
                quote(transfer.saved.relative_to(settings.folder).as_posix()),
            )
        request.send_header("Content-Length", "0")
        request.end_headers()
