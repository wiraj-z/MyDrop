"""MyDrop: share files between your computer and phone over your own Wi-Fi."""

import errno
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import threading
import time
import zipfile
from contextlib import contextmanager, suppress
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote

from filelock import Timeout as LockTimeout

from dropconfig import ROOT, Settings, parse_args
from storage import (
    Transfers,
    byte_range,
    commit_upload,
    receive_chunk,
    safe_path,
    shared_files,
)

ASSETS = {
    "": (ROOT / "static/index.html", "text/html; charset=utf-8"),
    "_app/style.css": (ROOT / "static/style.css", "text/css"),
    "_app/app.js": (ROOT / "dist/app.js", "text/javascript"),
}

PREVIEWS = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".mp4": "video/mp4",
    ".webm": "video/webm",
}


class MyDropServer(ThreadingHTTPServer):
    # Stop accepting new work on Ctrl+C and wait for in-flight requests.
    daemon_threads = False

    def __init__(self, settings):
        self.settings = settings
        self.key = secrets.token_urlsafe()
        self._lock = threading.Lock()
        self._reserved = 0
        settings.folder.mkdir(parents=True, exist_ok=True)
        self.transfers = Transfers(settings.folder)
        self.capacity = threading.BoundedSemaphore(settings.connections)
        self.uploads = threading.BoundedSemaphore(settings.uploads)
        self.events = threading.Condition()
        self.stopping = threading.Event()
        self.stream_slots = threading.BoundedSemaphore(settings.connections // 2)
        self.peers = {}
        self.notify = None
        self.version = 0
        self.clipboard = ""
        self.text_revision = 0
        self.watcher = None
        self.watch_failed = False
        self.last_active = time.monotonic()
        self.devices = {}
        self.approval_lock = threading.Lock()
        self.pairings = {}
        self.tls = None
        if settings.cert:
            self.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            self.tls.load_cert_chain(settings.cert, settings.key)
        host = local_ip() if settings.host == "auto" else settings.host
        super().__init__((host, settings.port), Handler)
        if settings.mode != "send":
            try:
                self.transfers.start()
            except OSError:
                self.server_close()
                raise

    def received(self, path):
        if self.notify:
            with suppress(Exception):
                self.notify(path.name)

    def watch_folder(self):
        from watchfiles import watch

        try:
            for changes in watch(
                self.settings.folder,
                stop_event=self.stopping,
                recursive=self.settings.folders,
                watch_filter=None,
                debounce=250,
                rust_timeout=500,
            ):
                if any(not Path(path).name.startswith(".") for _, path in changes):
                    self.changed()
        except OSError:
            self.watch_failed = True
            self.changed()

    def changed(self):
        with self.events:
            self.version += 1
            self.events.notify_all()

    def stream(self, handler):
        if not self.stream_slots.acquire(blocking=False):
            return handler.send_error(503)
        peer = handler.client_address[0]
        with self.events:
            if not self.watcher:
                self.watcher = threading.Thread(target=self.watch_folder, daemon=True)
                self.watcher.start()
            self.peers[handler] = peer
            if self.settings.verbose:
                print("Connected browsers:", *self.peers.values())
        try:
            handler.send_response(200)
            handler.send_header("Content-Type", "text/event-stream")
            handler.end_headers()
            version = -1
            while (
                not self.stopping.is_set()
                and not self.expired()
                and not self.watch_failed
            ):
                with self.events:
                    self.events.wait_for(
                        lambda: version != self.version, timeout=self.settings.refresh
                    )
                    payload = (
                        f"data: {self.version}\n\n"
                        if version != self.version
                        else ": heartbeat\n\n"
                    )
                    version = self.version
                handler.wfile.write(payload.encode())
        except (ConnectionError, TimeoutError):
            pass
        finally:
            with self.events:
                del self.peers[handler]
            self.stream_slots.release()

    def server_close(self):
        self.stopping.set()
        self.changed()
        if self.watcher:
            self.watcher.join()
        super().server_close()
        self.transfers.close()
        self.clipboard = ""

    def process_request(self, request, client_address):
        if not self.capacity.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.capacity.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.capacity.release()

    def expired(self):
        return (
            self.settings.expire
            and time.monotonic() - self.last_active >= self.settings.expire
        )

    def service_actions(self):
        if self.clipboard and self.expired():
            with self.events:
                self.clipboard = ""
                self.changed()

    def get_request(self):
        conn, address = super().get_request()
        conn.settimeout(self.settings.timeout)
        if self.tls:
            conn = self.tls.wrap_socket(
                conn, server_side=True, do_handshake_on_connect=False
            )
        return conn, address

    @contextmanager
    def reserve(self, size):
        """Account for bytes promised to concurrent uploads but not yet written."""
        with self._lock:
            free = shutil.disk_usage(self.settings.folder).free
            if size + self._reserved + self.settings.reserve_bytes > free:
                raise OSError(errno.ENOSPC, "Insufficient space")
            self._reserved += size
        remaining = size

        def written(count):
            nonlocal remaining
            with self._lock:
                self._reserved -= count
                remaining -= count

        try:
            yield written
        finally:
            with self._lock:
                self._reserved -= remaining


class Handler(BaseHTTPRequestHandler):
    server: MyDropServer

    def route(self):
        parts = self.path.partition("?")[0].split("/", 2)
        if len(parts) != 3 or parts[1] != self.server.key:
            self.send_error(404)
            return None
        route = parts[2]
        if self.server.expired():
            self.send_error(410, "Session expired")
            return None
        if self.server.settings.approve and not self.authorized():
            if not route and self.command == "GET":
                self.pair()
            else:
                self.send_error(403, "Open the session page and request approval")
            return None
        if route not in ("_app/files", "_app/events"):
            self.server.last_active = time.monotonic()
        return route

    def authorized(self):
        cookies = SimpleCookie()
        cookies.load(self.headers.get("Cookie", ""))
        token = cookies.get("mydrop")
        if token and token.value in self.server.devices:
            self.server.devices[token.value] = (
                self.client_address[0],
                time.monotonic(),
            )
            return True
        return False

    def pair(self):
        # Bind the one-time code to this specific browser's request.
        challenge = secrets.token_urlsafe()
        code = secrets.token_hex(4)
        with self.server.approval_lock:
            pending = self.server.pairings
            if len(pending) >= self.server.settings.connections:
                pending.pop(next(iter(pending)))
            pending[challenge] = (code, time.monotonic())
        print(
            f"Pair {self.client_address[0]} ({challenge[:6]}) with code {code}",
            flush=True,
        )
        self.respond(
            f"""<!doctype html><meta name=viewport content="width=device-width,initial-scale=1">
            <title>Pair with MyDrop</title><h1>Pair with MyDrop</h1>
            <p>Ask the computer owner for the code matching request {challenge[:6]}.</p>
            <form method=post><input type=hidden name=id value="{challenge}">
            <label>One-time code <input name=code required autocomplete=off></label>
            <button>Connect</button></form>""".encode(),
            "text/html",
        )

    def do_POST(self):
        if self.path != f"/{self.server.key}/" or not self.server.settings.approve:
            return self.send_error(404)
        length = self.headers.get("Content-Length", "")
        if not length.isdecimal() or len(length) > 4 or int(length) > 1024:
            return self.send_error(400)
        fields = parse_qs(self.rfile.read(int(length)).decode(errors="replace"))
        with self.server.approval_lock:
            entry = self.server.pairings.pop(fields.get("id", [""])[0], None)
        if (
            not entry
            or self.server.expired()
            or time.monotonic() - entry[1] > self.server.settings.timeout
            or fields.get("code") != [entry[0]]
        ):
            return self.send_error(
                403, "Invalid or expired code. Reopen the original session link."
            )
        self.new_token = secrets.token_urlsafe()
        self.server.devices[self.new_token] = (self.client_address[0], time.monotonic())
        self.send_response(303)
        self.send_header("Location", self.path)
        self.end_headers()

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

    def update_clipboard(self):
        server = self.server
        settings = server.settings
        if settings.mode != "both" or not settings.text_bytes:
            return self.send_error(403)
        text = ""
        if self.command == "PUT":
            lengths = self.headers.get_all("Content-Length", [])
            if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,18}", lengths[0]):
                return self.send_error(400)
            size = int(lengths[0])
            if size > settings.text_bytes:
                return self.send_error(413)
            try:
                body = self.rfile.read(size)
                text = body.decode("utf-8")
            except UnicodeDecodeError:
                return self.send_error(400)
            except TimeoutError:
                return self.send_error(408)
            if not text or len(body) != size:
                return self.send_error(400)
        with server.events:
            # A delayed clear must never erase another browser's newer text.
            if self.headers.get("If-Match") != f'"{server.text_revision}"':
                return self.send_error(412)
            server.clipboard = text
            server.text_revision += 1
            server.changed()
        self.send_response(204)
        self.end_headers()

    def list_files(self):
        settings = self.server.settings
        with self.server.events:
            version = self.server.version
            clipboard = None
            if settings.mode == "both" and settings.text_bytes:
                clipboard = dict(text=self.server.clipboard, revision=self.server.text_revision,
                                 limit=settings.text_bytes)
        files = []
        try:
            for name, path in (
                () if settings.mode == "receive" else shared_files(settings)
            ):
                with suppress(FileNotFoundError):
                    info = path.stat(follow_symlinks=False)
                    files.append(
                        dict(
                            name=name,
                            size=info.st_size,
                            modified=info.st_mtime,
                            preview=PREVIEWS.get(path.suffix.lower()),
                        )
                    )
        except OSError:
            return self.send_error(500)
        files.sort(key=lambda item: item["modified"], reverse=True)
        data = dict(
            version=version,
            clipboard=clipboard,
            folders=settings.folders,
            chunkBytes=settings.chunk_bytes,
            parallel=min(settings.uploads, (settings.connections + 1) // 2),
            mode=settings.mode,
            files=files,
            maxBytes=settings.max_bytes,
            refresh=settings.refresh,
        )
        self.respond(json.dumps(data).encode(), "application/json")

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
        if route == "_app/events" and self.server.settings.refresh and self.server.settings.connections > 1:
            return self.server.stream(self)
        if route == "_app/files":
            return self.list_files()

        if self.server.settings.mode == "receive":
            return self.send_error(403)
        name = unquote(route)
        settings = self.server.settings
        if route == "_app/all.zip":
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", 'attachment; filename="MyDrop.zip"')
            self.end_headers()
            with (
                suppress(ConnectionError, TimeoutError),
                zipfile.ZipFile(self.wfile, "w", strict_timestamps=False) as archive,
            ):
                for filename, file in shared_files(settings):
                    with suppress(FileNotFoundError):
                        archive.write(file, filename)
            return
        path = safe_path(settings, name)
        try:
            if not path or not path.is_file(follow_symlinks=False):
                return self.send_error(404)
            src = path.open("rb")
        except OSError:
            return self.send_error(404)
        with src, suppress(ConnectionError, TimeoutError):
            size = os.fstat(src.fileno()).st_size
            header = self.headers.get("Range")
            try:
                start, stop = byte_range(header, size)
            except ValueError:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            self.send_response(206 if header else 200)
            self.send_header("Accept-Ranges", "bytes")
            if header:
                self.send_header("Content-Range", f"bytes {start}-{stop - 1}/{size}")
            mime = (
                PREVIEWS.get(path.suffix.lower())
                if self.path.endswith("?preview")
                else None
            )
            self.send_header("Content-Type", mime or "application/octet-stream")
            if not mime:
                self.send_header(
                    "Content-Disposition",
                    "attachment; filename*=UTF-8''" + quote(path.name),
                )
            self.send_header("Content-Length", str(stop - start))
            self.end_headers()
            src.seek(start)
            while start < stop:
                data = src.read(min(stop - start, shutil.COPY_BUFSIZE))
                if not data:
                    break
                self.wfile.write(data)
                start += len(data)

    def do_DELETE(self):
        route = self.route()
        if route is None:
            return
        if route == "_app/clipboard":
            return self.update_clipboard()
        if route != "_app/partial":
            return self.send_error(404)
        self.server.transfers.discard(self.headers.get("Upload-Id"))
        self.send_response(204)
        self.end_headers()

    def receive_part(self, path, size, uid):
        settings = self.server.settings
        try:
            total = int(self.headers["Upload-Length"])
            offset = int(self.headers["Upload-Offset"])
        except (ValueError, TypeError):
            return self.send_error(400)
        if (
            not re.fullmatch("[0-9a-f]{32}", uid)
            or offset < 0
            or offset + size > total
            or size > settings.chunk_bytes
            or (total and not size)
        ):
            return self.send_error(400)
        if settings.max_bytes is not None and total > settings.max_bytes:
            return self.send_error(413)
        transfer = self.server.transfers.get(uid, path, total)
        with transfer.lock:
            if transfer.name != path or transfer.total != total:
                return self.send_error(409)
            if transfer.saved or offset < transfer.offset:
                # Consume repeated bytes before replying to a lost acknowledgement.
                if len(self.rfile.read(size)) != size:
                    return self.send_error(400)
            elif offset != transfer.offset:
                return self.send_error(409)
            else:
                with self.server.reserve(total - offset):
                    result = receive_chunk(
                        self.rfile, transfer, size, self.headers.get("Upload-SHA256")
                    )
                if result != 204:
                    return self.send_error(result)
            if not transfer.saved and transfer.offset == total:
                path.parent.mkdir(parents=True, exist_ok=True)
                transfer.saved = commit_upload(path.parent, transfer.path, path.name)
                transfer.path.unlink(missing_ok=True)
                self.server.received(transfer.saved)
            self.send_response(201 if transfer.saved else 204)
            self.send_header("Upload-Offset", str(transfer.offset))
            if transfer.saved:
                self.send_header(
                    "Location",
                    quote(transfer.saved.relative_to(settings.folder).as_posix()),
                )
            self.send_header("Content-Length", "0")
            self.end_headers()

    def do_PUT(self):
        route = self.route()
        if route is None:
            return
        if route == "_app/clipboard":
            return self.update_clipboard()
        name = unquote(route)
        path = safe_path(self.server.settings, name)
        if not path:
            return self.send_error(404)
        if self.server.settings.mode == "send":
            return self.send_error(403)
        if not self.server.uploads.acquire(blocking=False):
            return self.send_error(503)
        try:
            with self.server.transfers.writing():
                self.receive(path)
        except LockTimeout:
            self.send_error(503)
        finally:
            self.server.uploads.release()

    def receive(self, path):
        lengths = self.headers.get_all("Content-Length")
        if not lengths:
            return self.send_error(411)
        if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit():
            return self.send_error(400)
        try:
            size = int(lengths[0])
        except ValueError:
            return self.send_error(400)

        settings = self.server.settings
        if settings.max_bytes is not None and size > settings.max_bytes:
            return self.send_error(413)
        try:
            if "Upload-Id" in self.headers:
                return self.receive_part(path, size, self.headers["Upload-Id"])
            with self.server.reserve(size) as written:
                # Only remove our own temporary file. Other servers may use this folder.
                out = self.server.transfers.temporary()
                tmp_path = Path(out.name)
                try:
                    with out:
                        remaining = size
                        while remaining:
                            chunk = self.rfile.read(min(remaining, shutil.COPY_BUFSIZE))
                            if not chunk:
                                return self.send_error(400)
                            out.write(chunk)
                            written(len(chunk))
                            remaining -= len(chunk)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    saved = commit_upload(path.parent, tmp_path, path.name)
                    self.server.received(saved)
                finally:
                    tmp_path.unlink(missing_ok=True)
        except TimeoutError:
            return self.send_error(408)
        except ConnectionError:
            return
        except OSError as exc:
            return self.send_error(
                507 if exc.errno in (errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC)) else 500
            )
        self.send_response(201)
        self.send_header(
            "Location", quote(saved.relative_to(settings.folder).as_posix())
        )
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_request(self, code="-", size="-"):
        if self.server.settings.verbose:
            print(self.client_address[0], repr(self.command), code, flush=True)

    def log_message(self, *args):
        pass


def local_ip():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.connect(("<broadcast>", 0))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def show_qr(url):
    try:
        import qrcode
    except ImportError:
        print("For a QR code, run:  python -m pip install qrcode")
        return
    code = qrcode.QRCode(border=4)
    code.add_data(url)
    try:
        code.print_ascii(invert=True)  # suits a dark terminal
    except UnicodeError:
        print("This terminal can't draw the QR code. Type the address instead.")


def main():
    settings = parse_args()
    if not all(asset.is_file() for asset, _ in ASSETS.values()):
        raise SystemExit(
            "Build the TypeScript client first with: npm ci && npm run build"
        )
    with MyDropServer(settings) as server:
        ip, port = server.server_address
        if ip == "0.0.0.0":
            ip = local_ip()
        scheme = "https" if settings.cert else "http"
        url = f"{scheme}://{ip}:{port}/{server.key}/"
        show_qr(url)
        print(f"Scan the code or open this on your phone:  {url}", flush=True)
        if ip == "127.0.0.1":
            print(
                "Loopback address. Use your LAN interface to connect from another device."
            )
        print(
            f"Use a trusted network. Mode: {settings.mode}. Keep the session link private."
        )
        if settings.approve:
            print("Give the matching one-time code only to browsers you approve.")
        print(f"Files are kept in: {settings.folder}\nPress Ctrl+C to stop.")
        with suppress(KeyboardInterrupt):
            if settings.tray:
                from desktop import run_tray
                run_tray(server, url)
            else:
                server.serve_forever()


if __name__ == "__main__":
    main()
