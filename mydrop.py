"""MyDrop: share files between your computer and phone over your own Wi-Fi."""

import errno
import html
import os
import secrets
import shutil
import socket
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote

PORT = 8000
FOLDER = Path(__file__).resolve().parent / "shared"
KEY = secrets.token_urlsafe(6)  # new secret link each time you start
TEMP_PREFIX = ".upload-"  # in-progress uploads; never listed or accepted as names

PAGE = """<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>MyDrop</title>
<style>body{font:18px system-ui;max-width:32rem;margin:2rem auto;padding:0 1rem}
li{margin:.8rem 0;overflow-wrap:anywhere}</style>
<h1>MyDrop</h1>
<p><input type="file" id="f" multiple></p><p id="s"></p><ul>%s</ul>
<script>
const f = document.getElementById('f'), s = document.getElementById('s');
function send(file, label) {
  return new Promise((ok, fail) => {
    const x = new XMLHttpRequest();
    x.open('PUT', location.pathname + encodeURIComponent(file.name));
    x.upload.onprogress = e => {
      if (e.total) s.textContent = label + ' ' + Math.round(100 * e.loaded / e.total) + '%%';
    };
    x.onload = () => x.status === 201 ? ok() : fail(x.status);
    x.onerror = () => fail(0);
    x.send(file);
  });
}
f.onchange = async () => {
  let done = 0;
  try {
    for (const file of f.files) { await send(file, file.name); done++; }
    location.reload();
  } catch (status) {
    s.textContent = status
      ? 'Upload failed (HTTP ' + status + ') after ' + done + ' file(s). Try again.'
      : 'Upload failed (connection lost) after ' + done + ' file(s). Try again.';
  } finally {
    f.value = '';
  }
};
</script>"""


def commit_upload(tmp_path, name):
    """Move tmp_path into FOLDER under name without ever overwriting a file."""
    src = Path(name)
    n = 0
    while True:
        candidate = FOLDER / (name if n == 0 else f"{src.stem} ({n}){src.suffix}")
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
            os.replace(tmp_path, candidate)
            return candidate


def clean_temp():
    """Remove leftover in-progress uploads from a previous crash."""
    for p in FOLDER.iterdir():
        if p.name.startswith(TEMP_PREFIX):
            try:
                p.unlink()
            except OSError:
                pass


class Handler(BaseHTTPRequestHandler):
    def name(self):
        """Return the requested file name, or None if the request was rejected."""
        parts = self.path.split("/", 2)
        if len(parts) != 3 or parts[1] != KEY:
            self.send_error(404)
            return None
        raw = unquote(parts[2])
        if "\x00" in raw:
            self.send_error(400)
            return None
        return Path(raw.replace("\\", "/")).name

    def do_GET(self):
        name = self.name()
        if name is None:
            return
        if not name:
            items = []
            try:
                entries = sorted(FOLDER.iterdir())
            except OSError:
                entries = []
            for p in entries:
                try:
                    if p.is_file() and not p.name.startswith(TEMP_PREFIX):
                        items.append(
                            f'<li><a href="{quote(p.name)}">{html.escape(p.name)}</a></li>'
                        )
                except OSError:
                    continue  # file vanished while listing
            body = (PAGE % "".join(items)).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except ConnectionError:
                pass
            return
        path = FOLDER / name
        try:
            if not path.is_file():
                return self.send_error(404)
            size = path.stat().st_size
        except OSError:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header(
            "Content-Disposition", "attachment; filename*=UTF-8''" + quote(name)
        )
        self.send_header("Content-Length", str(size))
        self.end_headers()
        try:
            with path.open("rb") as src:
                shutil.copyfileobj(src, self.wfile)
        except ConnectionError:
            pass  # client aborted the download

    def do_PUT(self):
        name = self.name()
        if name is None:
            return
        if not name or name == ".." or name.startswith(TEMP_PREFIX):
            return self.send_error(400)
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            return self.send_error(411)  # Length Required
        try:
            left = int(raw_len)
        except ValueError:
            return self.send_error(400)
        if left < 0:
            return self.send_error(400)
        fd, tmp = tempfile.mkstemp(dir=FOLDER, prefix=TEMP_PREFIX, suffix=".tmp")
        tmp_path = Path(tmp)
        try:
            with os.fdopen(fd, "wb") as out:
                while left:
                    chunk = self.rfile.read(min(left, 1 << 20))
                    if not chunk:
                        break
                    out.write(chunk)
                    left -= len(chunk)
            if left:
                try:
                    self.send_error(400)  # body ended early
                except OSError:
                    pass
                return
            commit_upload(tmp_path, name)
        finally:
            try:
                tmp_path.unlink()
            except OSError:
                pass
        self.send_response(201)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


def local_ip():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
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


if __name__ == "__main__":
    FOLDER.mkdir(exist_ok=True)
    clean_temp()
    ip = local_ip()
    url = f"http://{ip}:{PORT}/{KEY}/"
    show_qr(url)
    print(f"Scan the code or open this on your phone:  {url}")
    if ip == "127.0.0.1":
        print("Warning: could not detect your Wi-Fi address.")
        print("Connect from your phone using this computer's LAN IP instead.")
    print(f"Files are kept in: {FOLDER}\nPress Ctrl+C to stop.")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
