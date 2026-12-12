"""MyDrop: share files between your computer and phone over your own Wi-Fi."""

import errno
import json
import os
import secrets
import shutil
import socket
import ssl
import time
from http.cookies import SimpleCookie
import tempfile
import threading
from contextlib import contextmanager, suppress
from dropconfig import ROOT, Settings, parse_args
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote

ASSETS = {
    "": (ROOT / "static/index.html", "text/html; charset=utf-8"),
    "_app/style.css": (ROOT / "static/style.css", "text/css"),
    "_app/app.js": (ROOT / "dist/app.js", "text/javascript"),
}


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


class MyDropServer(ThreadingHTTPServer):
    # Stop accepting new work on Ctrl+C and wait for in-flight requests.
    daemon_threads = False

    def __init__(self, settings):
        self.settings = settings
        self.key = secrets.token_urlsafe()
        self._lock = threading.Lock()
        self._reserved = 0
        settings.folder.mkdir(parents=True, exist_ok=True)
        self.capacity = threading.BoundedSemaphore(settings.connections)
        self.uploads = threading.BoundedSemaphore(settings.uploads)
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
        return self.settings.expire and time.monotonic() - self.last_active >= self.settings.expire


    def get_request(self):
        conn, address = super().get_request()
        conn.settimeout(self.settings.timeout)
        if self.tls:
            conn = self.tls.wrap_socket(conn, server_side=True, do_handshake_on_connect=False)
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
        if self.server.settings.approve and not self.authorized(route):
            if not route and self.command == "GET":
                self.pair()
            else:
                self.send_error(403, "Open the session page and request approval")
            return None
        if route != "_app/files":
            self.server.last_active = time.monotonic()
        return route

    def authorized(self, route):
        cookies = SimpleCookie()
        cookies.load(self.headers.get("Cookie", ""))
        token = cookies.get("mydrop")
        if token and token.value in self.server.devices:
            self.server.devices[token.value] = (self.client_address[0], time.monotonic())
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
        print(f"Pair {self.client_address[0]} ({challenge[:6]}) with code {code}", flush=True)
        self.respond(f"""<!doctype html><meta name=viewport content="width=device-width,initial-scale=1">
            <title>Pair with MyDrop</title><h1>Pair with MyDrop</h1>
            <p>Ask the computer owner for the code matching request {challenge[:6]}.</p>
            <form method=post><input type=hidden name=id value="{challenge}">
            <label>One-time code <input name=code required autocomplete=off></label>
            <button>Connect</button></form>""".encode(), "text/html")

    def do_POST(self):
        if self.path != f"/{self.server.key}/" or not self.server.settings.approve:
            return self.send_error(404)
        length = self.headers.get("Content-Length", "")
        if not length.isdecimal() or len(length) > 4 or int(length) > 1024:
            return self.send_error(400)
        fields = parse_qs(self.rfile.read(int(length)).decode(errors="replace"))
        with self.server.approval_lock:
            entry = self.server.pairings.pop(fields.get("id", [""])[0], None)
        if (not entry or self.server.expired() or time.monotonic() - entry[1] > self.server.settings.timeout
                or fields.get("code") != [entry[0]]):
            return self.send_error(403, "Invalid or expired code. Reopen the original session link.")
        self.new_token = secrets.token_urlsafe()
        self.server.devices[self.new_token] = (self.client_address[0], time.monotonic())
        self.send_response(303)
        self.send_header("Location", self.path)
        self.end_headers()

    def end_headers(self):
        if hasattr(self, "new_token"):
            secure = "; Secure" if self.server.tls else ""
            self.send_header("Set-Cookie", f"mydrop={self.new_token}; Path=/{self.server.key}/; HttpOnly; SameSite=Strict{secure}")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; frame-ancestors 'none'")
        super().end_headers()

    def respond(self, body, mime):
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        with suppress(ConnectionError, TimeoutError):
            self.wfile.write(body)

    def list_files(self):
        settings = self.server.settings
        files = []
        try:
            for path in (() if settings.mode == "receive" else settings.folder.iterdir()):
                if valid_name(path.name) and path.is_file(follow_symlinks=False):
                    try:
                        info = path.stat(follow_symlinks=False)
                    except FileNotFoundError:
                        continue
                    files.append(dict(name=path.name, size=info.st_size, modified=info.st_mtime))
        except OSError:
            return self.send_error(500)
        files.sort(key=lambda item: item["modified"], reverse=True)
        data = dict(mode=settings.mode, files=files, maxBytes=settings.max_bytes, refresh=settings.refresh)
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
        if route == "_app/files":
            return self.list_files()

        if self.server.settings.mode == "receive":
            return self.send_error(403)
        name = unquote(route)
        if not valid_name(name):
            return self.send_error(404)
        path = self.server.settings.folder / name
        try:
            if not path.is_file(follow_symlinks=False):
                return self.send_error(404)
            src = path.open("rb")
        except OSError:
            return self.send_error(404)
        with src, suppress(ConnectionError, TimeoutError):
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(name))
            self.send_header("Content-Length", str(os.fstat(src.fileno()).st_size))
            self.end_headers()
            shutil.copyfileobj(src, self.wfile)

    def do_PUT(self):
        route = self.route()
        if route is None:
            return
        name = unquote(route)
        if not valid_name(name):
            return self.send_error(404)
        if self.server.settings.mode == "send":
            return self.send_error(403)
        if not self.server.uploads.acquire(blocking=False):
            return self.send_error(503)
        try:
            self.receive(name)
        finally:
            self.server.uploads.release()

    def receive(self, name):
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
            with self.server.reserve(size) as written:
                # Only remove our own temporary file. Other servers may use this folder.
                out = tempfile.NamedTemporaryFile(
                    dir=settings.folder, prefix=".upload-", suffix=".tmp", delete=False
                )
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
                    saved = commit_upload(settings.folder, tmp_path, name)
                finally:
                    tmp_path.unlink(missing_ok=True)
        except TimeoutError:
            return self.send_error(408)
        except ConnectionError:
            return
        except OSError as exc:
            return self.send_error(507 if exc.errno in (errno.ENOSPC, errno.EDQUOT) else 500)
        self.send_response(201)
        self.send_header("Location", quote(saved.name))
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
        raise SystemExit("Build the TypeScript client first with: npm ci && npm run build")
    with MyDropServer(settings) as server:
        ip, port = server.server_address
        if ip == "0.0.0.0":
            ip = local_ip()
        scheme = "https" if settings.cert else "http"
        url = f"{scheme}://{ip}:{port}/{server.key}/"
        show_qr(url)
        print(f"Scan the code or open this on your phone:  {url}")
        if ip == "127.0.0.1":
            print("Loopback address. Use your LAN interface to connect from another device.")
        print(f"Use a trusted network. Mode: {settings.mode}. Keep the session link private.")
        if settings.approve:
            print("Give the matching one-time code only to browsers you approve.")
        print(f"Files are kept in: {settings.folder}\nPress Ctrl+C to stop.")
        with suppress(KeyboardInterrupt):
            server.serve_forever()


if __name__ == "__main__":
    main()
