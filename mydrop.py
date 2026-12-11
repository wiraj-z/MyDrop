"""MyDrop: share files between your computer and phone over your own Wi-Fi."""

import argparse
import errno
import json
import math
import os
import secrets
import shutil
import socket
import tempfile
import threading
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote

ROOT = Path(__file__).resolve().parent
TEMP_PREFIX = ".upload-"


@dataclass(frozen=True)
class Settings:
    folder: Path = ROOT / "shared"
    host: str = "0.0.0.0"
    port: int = 0
    timeout: float = 30
    refresh: float = 5
    max_bytes: int | None = None
    reserve_bytes: int = 0


def parse_args(argv=None):
    defaults = Settings()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("--folder", type=Path, default=defaults.folder, help="Folder to share")
    parser.add_argument("--host", default=defaults.host, help="IPv4 address to listen on")
    parser.add_argument("--port", type=int, default=defaults.port, help="TCP port, 0 picks a free port")
    parser.add_argument("--timeout", type=float, default=defaults.timeout, help="Idle socket timeout in seconds")
    parser.add_argument("--refresh", type=float, default=defaults.refresh,
                        help="File list refresh interval in seconds, 0 for manual updates")
    parser.add_argument("--max-bytes", type=int, help="Optional per-file upload limit in bytes")
    parser.add_argument("--reserve-bytes", type=int, default=defaults.reserve_bytes,
                        help="Disk space to leave free in bytes")
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        parser.error("port must be between 0 and 65535")
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("timeout must be positive and finite")
    if not math.isfinite(args.refresh) or args.refresh < 0:
        parser.error("refresh must be nonnegative and finite")
    if args.reserve_bytes < 0 or (args.max_bytes is not None and args.max_bytes < 0):
        parser.error("byte limits cannot be negative")
    args.folder = args.folder.expanduser().resolve()
    return Settings(**vars(args))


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
    return (name not in {"", ".", ".."} and not name.casefold().startswith(TEMP_PREFIX)
            and not any(c in name for c in "/\\\x00")
            and not Path(name).drive)


class MyDropServer(ThreadingHTTPServer):
    def __init__(self, settings):
        self.settings = settings
        self.key = secrets.token_urlsafe()
        self._lock = threading.Lock()
        self._reserved = 0
        settings.folder.mkdir(parents=True, exist_ok=True)
        super().__init__((settings.host, settings.port), Handler)

    def get_request(self):
        conn, address = super().get_request()
        conn.settimeout(self.settings.timeout)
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
        return parts[2]

    def end_headers(self):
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
            for path in settings.folder.iterdir():
                if valid_name(path.name) and path.is_file(follow_symlinks=False):
                    try:
                        info = path.stat(follow_symlinks=False)
                    except FileNotFoundError:
                        continue
                    files.append(dict(name=path.name, size=info.st_size, modified=info.st_mtime))
        except OSError:
            return self.send_error(500)
        files.sort(key=lambda item: item["modified"], reverse=True)
        data = dict(files=files, maxBytes=settings.max_bytes, refresh=settings.refresh)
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
                    dir=settings.folder, prefix=TEMP_PREFIX, suffix=".tmp", delete=False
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
        url = f"http://{ip}:{port}/{server.key}/"
        show_qr(url)
        print(f"Scan the code or open this on your phone:  {url}")
        if ip == "127.0.0.1":
            print("Loopback address. Use your LAN interface to connect from another device.")
        print("Use only on trusted networks. Anyone with the HTTP link can upload and download.")
        print(f"Files are kept in: {settings.folder}\nPress Ctrl+C to stop.")
        with suppress(KeyboardInterrupt):
            server.serve_forever()


if __name__ == "__main__":
    main()
