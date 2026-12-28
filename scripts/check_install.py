"""Exercise an installed MyDrop command outside its source directory."""

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener


def running(status, pid):
    return any(
        re.fullmatch(rf"PID {re.escape(pid)}  background  running  both  .+", line)
        for line in status.splitlines()
    )


def verify(executable):
    if not __debug__:
        raise RuntimeError("Installation checks require Python assertions")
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

        project = Path(__file__).resolve().parents[1] / "pyproject.toml"
        version = tomllib.loads(project.read_text(encoding="utf-8"))["project"]["version"]
        assert run("--version").strip() == f"mydrop {version}"
        assert "--approve" in run("--help")
        print(f"Verified mydrop {version} and CLI help.")
        output = run(
            "start",
            "--background",
            "--host",
            "127.0.0.1",
            "--approve",
            "--folders",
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
            # Verify listing and archive visibility on the native filesystem.
            private = root / "inbox/.private"
            private.write_bytes(b"hidden")
            (elsewhere / "outside.txt").write_bytes(b"outside")
            link = root / "inbox/alias"
            if os.name == "nt":
                hidden = root / "inbox/hidden.txt"
                hidden.write_bytes(b"hidden")
                subprocess.run(["attrib", "+H", hidden], check=True, timeout=10)
                subprocess.run(
                    ["cmd", "/d", "/c", "mklink", "/J", "inbox\\alias", "another directory"],
                    cwd=root,
                    check=True,
                    capture_output=True,
                    timeout=10,
                )
                assert link.is_junction()
            else:
                link.symlink_to(elsewhere, target_is_directory=True)
                assert link.is_symlink()
            assert len(json.loads(read("_app/files"))["files"]) == 2
            with zipfile.ZipFile(io.BytesIO(read("_app/all.zip"))) as archive:
                assert sorted(archive.namelist()) == ["sample.txt", "second.txt"]
                assert archive.read("sample.txt") == b"Hello"
                assert archive.read("second.txt") == b"Second"
            # Exercise a real chunk receipt, replay and collision on the installed OS.
            name = "資料 #1.bin"
            data = bytes(range(256)) * 4096
            digest = hashlib.sha256(data).hexdigest()
            headers = {
                "Upload-Id": os.urandom(16).hex(),
                "Upload-Length": str(len(data)),
                "Upload-Offset": "0",
                "Upload-SHA256": digest,
            }
            for _ in range(2):
                req = Request(url + quote(name), method="PUT", data=data, headers=headers)
                with browser.open(req, timeout=15) as response:
                    assert response.status == 201
                    assert response.headers["Upload-Offset"] == str(len(data))
                    assert response.headers["Location"] == quote(name)
            assert hashlib.sha256(read(quote(name))).hexdigest() == digest
            assert (root / "inbox" / name).read_bytes() == data
            read(quote(name), data=b"", method="PUT")
            assert read(quote("資料 #1 (1).bin")) == b""
            assert read(quote(name)) == data
            assert len(json.loads(read("_app/files"))["files"]) == 4
            assert (elsewhere / "outside.txt").read_bytes() == b"outside"
            print(f"Verified Unicode upload, replay, empty collision and download SHA-256 {digest}")
            read(
                "_app/clipboard",
                data="Hello 📝".encode(),
                method="PUT",
                headers={"If-Match": '"0"'},
            )
            assert json.loads(read("_app/files"))["clipboard"]["text"] == "Hello 📝"
        finally:
            run("stop", *target, cwd=elsewhere)
        assert not list((root / "inbox").glob(".upload-*"))
        assert run("status", *target).strip() == "No running MyDrop session."
        print("Verified background launch, pairing, bundled assets, transfers and shutdown.")


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "mydrop"
    path = Path(shutil.which(command) or command).absolute()
    if os.name == "nt" and path.suffix.lower() != ".exe":
        path = path.with_suffix(".exe")
    verify(str(path))
