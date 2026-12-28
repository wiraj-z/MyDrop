"""Authenticate requests, dispatch routes and set shared response headers."""

from __future__ import annotations

import sys
import time
from contextlib import suppress
from http.server import BaseHTTPRequestHandler
from typing import TYPE_CHECKING
from urllib.parse import unquote

from ..config import ROOT
from ..storage import safe_path
from . import clipboard, downloads, pairing, uploads

if TYPE_CHECKING:
    from ..server import MyDropServer

ASSETS = {
    "": (ROOT / "web/index.html", "text/html; charset=utf-8"),
    "_app/style.css": (ROOT / "web/style.css", "text/css"),
    "_app/app.js": (ROOT / "web/app.js", "text/javascript"),
}


class Handler(BaseHTTPRequestHandler):
    server: MyDropServer

    def route(self) -> str | None:
        parts = self.path.partition("?")[0].split("/", 2)
        if len(parts) != 3 or parts[1] != self.server.key:
            self.send_error(404)
            return None
        route = parts[2]
        if self.server.expired():
            self.send_error(410, "Session expired")
            return None
        if self.server.settings.approve and not pairing.authorized(self):
            if not route and self.command == "GET":
                pairing.challenge_browser(self)
            else:
                self.send_error(403, "Open the session page and request approval")
            return None
        if route not in ("_app/files", "_app/events"):
            self.server.last_active = time.monotonic()
        return route

    def do_POST(self) -> None:
        pairing.approve_browser(self)

    def end_headers(self):
        if hasattr(self, "new_token"):
            secure = "; Secure" if self.server.tls else ""
            self.send_header(
                "Set-Cookie",
                f"mydrop={self.new_token}; Path=/{self.server.key}/; HttpOnly; SameSite=Strict{secure}",
            )
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; object-src 'none'; frame-ancestors 'none'",
        )
        super().end_headers()

    def respond(self, body, mime):
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        with suppress(ConnectionError, TimeoutError):
            self.wfile.write(body)

    def do_GET(self):
        route = self.route()
        if route is None:
            return
        if route in ASSETS:
            asset, mime = ASSETS[route]
            try:
                body = asset.read_bytes()
            except OSError:
                return self.send_error(500, "Missing UI asset")
            return self.respond(body, mime)
        if (
            route == "_app/events"
            and self.server.settings.refresh
            and self.server.settings.connections > 1
        ):
            return self.server.stream(self)
        if route == "_app/files":
            return downloads.list_files(self)

        if not self.server.settings.allow_downloads:
            return self.send_error(403)

        if route == "_app/all.zip":
            return downloads.send_archive(self)
        return downloads.send_file(self, unquote(route))

    def do_DELETE(self):
        route = self.route()
        if route is None:
            return
        if route == "_app/clipboard":
            return clipboard.update(self)
        if route != "_app/partial":
            return self.send_error(404)
        removed = self.server.transfers.discard(self.headers.get("Upload-Id"))
        self.send_response(204 if removed else 202)
        self.end_headers()

    def do_PUT(self):
        route = self.route()
        if route is None:
            return
        if route == "_app/clipboard":
            return clipboard.update(self)
        name = unquote(route)
        path = safe_path(self.server.settings, name)
        if not path:
            return self.send_error(404)
        if not self.server.settings.allow_uploads:
            return self.send_error(403)

        uploads.handle_upload(self, path)

    def log_request(self, code="-", size="-"):
        if self.server.settings.verbose:
            print(self.client_address[0], repr(self.command), code, file=sys.stderr, flush=True)

    def log_message(self, *args):
        pass
