"""Handle conditional updates to the session clipboard."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .handler import Handler


def update(request: Handler) -> None:
    server = request.server
    settings = server.settings
    if settings.mode != "both" or not settings.text_bytes:
        return request.send_error(403)
    text = ""
    if request.command == "PUT":
        lengths = request.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,18}", lengths[0]):
            return request.send_error(400)
        size = int(lengths[0])
        if size > settings.text_bytes:
            return request.send_error(413)
        try:
            body = request.rfile.read(size)
            text = body.decode("utf-8")
        except UnicodeDecodeError:
            return request.send_error(400)
        except TimeoutError:
            return request.send_error(408)
        if not text or len(body) != size:
            return request.send_error(400)
    with server.events:
        # A delayed clear must never erase another browser's newer text.
        if request.headers.get("If-Match") != f'"{server.text_revision}"':
            return request.send_error(412)
        server.clipboard = text
        server.text_revision += 1
        server.changed()
    request.send_response(204)
    request.end_headers()
