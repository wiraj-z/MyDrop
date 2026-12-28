"""Local session discovery and lifecycle, independent of the LAN file server."""

import json
import os
import secrets
import socket
import socketserver
import subprocess
import sys
import threading
import time
from contextlib import contextmanager, suppress

from filelock import FileLock, Timeout

from .config import state_dir


def registry():
    folder = state_dir() / ".sessions"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    return folder


class Control(socketserver.StreamRequestHandler):
    """One authenticated local request per connection. Never expose controls over Wi-Fi."""

    timeout = 2

    def handle(self):
        with suppress(OSError, ValueError):
            line = self.rfile.readline(256)
            if not line.endswith(b"\n"):
                return
            token, command = line.rstrip().split(b" ", 1)
            if not secrets.compare_digest(token, self.server.token.encode()):
                return
            app = self.server.app
            info = {
                "pid": os.getpid(),
                "bound": app.server_address[0],
                "stopping": app.stopping.is_set(),
                "expired": bool(app.expired()),
                "folder": str(app.settings.folder),
                "mode": app.settings.mode,
                "background": self.server.background,
                "approval": app.settings.approve,
            }
            if command == b"link" and not info["expired"] and not info["stopping"]:
                info["url"] = self.server.url
            elif command == b"devices":
                with app.events:
                    info["peers"] = sorted(app.peers.values())
                with app.approval_lock:
                    info["pending"] = [
                        f"{key[:6]}  {code}"
                        for key, (code, created) in app.pairings.items()
                        if time.monotonic() - created < app.settings.timeout and not info["expired"]
                    ]
            self.wfile.write(json.dumps(info).encode() + b"\n")
            if command == b"stop" and not info["stopping"]:
                app.stopping.set()
                if app.stop_tray:
                    app.stop_tray()
                else:
                    app.shutdown()


@contextmanager
def manage(app, url, background=False):
    # Only the per-user control credential goes on disk. The share URL,
    # pairing codes and clipboard never enter this file.
    folder = registry()
    record = folder / f"{os.getpid()}.json"
    with socketserver.TCPServer(("127.0.0.1", 0), Control) as server:
        server.app = app
        server.url = url
        server.background = background
        server.token = secrets.token_urlsafe()
        temp = folder / f".{server.token}.tmp"
        worker = threading.Thread(target=server.serve_forever, args=(0.1,), daemon=True)
        worker.start()
        try:
            with os.fdopen(os.open(temp, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "w") as out:
                json.dump([server.server_address[1], server.token], out)
            temp.replace(record)
            yield
        finally:
            # Keep status and repeated stop available until accepted work drains.
            try:
                app.server_close()
            finally:
                record.unlink(missing_ok=True)
                temp.unlink(missing_ok=True)
                server.shutdown()
                worker.join()


def query(record, command="status"):
    try:
        port, token = json.loads(record.read_text())
        with socket.create_connection(("127.0.0.1", port), timeout=2) as conn:
            conn.sendall(f"{token} {command}\n".encode())
            with conn.makefile("rb") as data:
                info = json.loads(data.readline())
                if str(info["pid"]) == record.stem:
                    return info
    except ConnectionRefusedError:
        record.unlink(missing_ok=True)
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return None


def sessions(pid=None):
    records = registry().glob("*.json")
    return [
        (record, info)
        for record in records
        if (pid is None or record.stem == str(pid)) and (info := query(record))
    ]


def start_background(argv):
    """Start a detached copy and wait for a confirmed listening server."""
    try:
        with FileLock(registry() / "startup.lock", timeout=0):
            return _launch(argv)
    except Timeout as exc:
        raise SystemExit("Another MyDrop session is starting.") from exc


def _launch(argv):
    if any(info["background"] for _, info in sessions()):
        raise SystemExit(
            "A background session is already running. Use mydrop status or mydrop stop."
        )
    logs = state_dir() / "logs"
    logs.mkdir(mode=0o700, exist_ok=True)
    log = logs / "mydrop.log"
    command = [sys.executable]
    if not getattr(sys, "frozen", False):
        command.extend(["-I", "-m", "mydrop"])
    options = (
        {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
        if os.name == "nt"
        else {"start_new_session": True}
    )
    env = dict(os.environ, MYDROP_DETACHED="1", PYINSTALLER_RESET_ENVIRONMENT="1")
    with log.open("ab") as errors:
        child = subprocess.Popen(
            command + argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=errors,
            env=env,
            **options,
        )
    deadline = time.monotonic() + 30
    while child.poll() is None and time.monotonic() < deadline:
        for record, info in sessions():
            if info["background"]:
                ready = query(record, "link")
                if ready and "url" in ready:
                    return ready
        time.sleep(0.1)
    raise SystemExit(f"Background startup could not be confirmed. Check mydrop status and {log}.")
