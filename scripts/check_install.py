"""Exercise an installed MyDrop command outside its source directory."""

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener


def running(status, pid):
    return any(
        re.fullmatch(rf"PID {re.escape(pid)}  background  running  both  .+", line)
        for line in status.splitlines()
    )


def verify(executable):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        env = dict(
            os.environ,
            HOME=tmp,
            XDG_CONFIG_HOME=str(root / "config"),
            XDG_STATE_HOME=str(root / "state"),
            USERPROFILE=tmp,
        )
        elsewhere = root / "another directory"
        elsewhere.mkdir()

        def run(*args, cwd=root):
            result = subprocess.run(
                [executable, *args],
                check=False,
                cwd=cwd,
                env=env,
                capture_output=True,
                text=True,
                timeout=45,
            )
            if result.returncode:
                for log in root.rglob("mydrop.log"):
                    if log.is_file():
                        print(log.read_text(encoding="utf-8", errors="replace"), file=sys.stderr)
                raise RuntimeError(result.stderr)
            return result.stdout

        print(run("--version").strip())
        output = run(
            "start",
            "--background",
            "--host",
            "127.0.0.1",
            "--approve",
            "--folder",
            "inbox",
            "--port",
            "0",
        )
        pid = re.search(r"Background PID (\d+)", output)[1]
        target = ["--pid", pid]
        try:
            url = re.search(r"http://127\.0\.0\.1:\d+/[^\s]+/", output)[0]
            assert url in run("qr", *target, cwd=elsewhere)
            status = run("status", *target, cwd=elsewhere)
            assert running(status, pid) and url not in status
            browser = build_opener(ProxyHandler({}), HTTPCookieProcessor(CookieJar()))

            def read(path="", **options):
                with browser.open(Request(url + path, **options), timeout=5) as response:
                    return response.read()

            challenge = re.search(r'name=id value="([^"]+)"', read().decode())[1]
            pending = run("devices", *target)
            code = re.search(rf"{challenge[:6]}\s+(\w+)", pending)[1]
            form = urlencode({"id": challenge, "code": code}).encode()
            assert b"Choose files" in read(data=form)
            assert b"Upload-Id" in read("_app/app.js")
            assert b"#drop" in read("_app/style.css")
            read("sample.txt", data=b"Hello", method="PUT")
            assert (root / "inbox/sample.txt").read_bytes() == b"Hello"
            assert read("sample.txt") == b"Hello"
            (root / "inbox/second.txt").write_bytes(b"Second")
            with zipfile.ZipFile(io.BytesIO(read("_app/all.zip"))) as archive:
                assert sorted(archive.namelist()) == ["sample.txt", "second.txt"]
                assert archive.read("sample.txt") == b"Hello"
                assert archive.read("second.txt") == b"Second"
            read(
                "_app/clipboard",
                data="Hello 📝".encode(),
                method="PUT",
                headers={"If-Match": '"0"'},
            )
            assert json.loads(read("_app/files"))["clipboard"]["text"] == "Hello 📝"
        finally:
            run("stop", *target, cwd=elsewhere)
        assert run("status", *target).strip() == "No running MyDrop session."
        print("Verified background launch, pairing, bundled assets, transfers and shutdown.")


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "mydrop"
    path = Path(shutil.which(command) or command).absolute()
    if os.name == "nt" and path.suffix.lower() != ".exe":
        path = path.with_suffix(".exe")
    verify(str(path))
