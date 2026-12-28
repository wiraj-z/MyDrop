"""Lifecycle, live updates and resource limits for a sharing session."""

import errno
import secrets
import shutil
import socket
import socketserver
import ssl
import threading
import time
from contextlib import contextmanager, suppress
from http.server import ThreadingHTTPServer
from pathlib import Path

from .config import Settings
from .http.handler import Handler
from .storage import Transfers


class MyDropServer(ThreadingHTTPServer):
    # Stop accepting new work on Ctrl+C and wait for in-flight requests.
    daemon_threads = False

    def server_bind(self):
        # The QR code uses the bound IP, so startup does not need a DNS lookup.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.key = secrets.token_urlsafe()
        self._lock = threading.Lock()
        self._reserved = 0
        settings.folder.mkdir(parents=True, exist_ok=True)
        self.transfers = Transfers(settings.folder)
        self.capacity = threading.BoundedSemaphore(settings.connections)
        self.archive_slot = threading.BoundedSemaphore(1)
        self.uploads = threading.BoundedSemaphore(settings.uploads)
        self.events = threading.Condition()
        self.stopping = threading.Event()
        self.stream_slots = threading.BoundedSemaphore(settings.connections // 2)
        self.peers = {}
        self.notify = None
        self.detached = False
        self.stop_tray = None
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
        if settings.allow_uploads:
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

        first_poll = True
        try:
            for changes in watch(
                self.settings.folder,
                stop_event=self.stopping,
                recursive=self.settings.folders,
                watch_filter=None,
                debounce=250,
                rust_timeout=500,
                yield_on_timeout=True,
            ):
                # Refresh once after the watcher starts to catch changes made before it was ready.
                if first_poll or any(not Path(path).name.startswith(".") for _, path in changes):
                    self.changed()
                first_poll = False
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
            while not self.stopping.is_set() and not self.expired() and not self.watch_failed:
                with self.events:
                    self.events.wait_for(
                        lambda current=version: current != self.version,
                        timeout=self.settings.refresh,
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
        if getattr(self, "_closed", False):
            return
        self.stopping.set()
        self.changed()
        if self.watcher:
            self.watcher.join()
        super().server_close()
        self.transfers.close()
        self.clipboard = ""
        self._closed = True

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

    def service_actions(self):
        expired = self.expired()
        self.transfers.sweep(expired)
        if self.clipboard and expired:
            with self.events:
                self.clipboard = ""
                self.changed()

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


def local_ip() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.connect(("<broadcast>", 0))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"
