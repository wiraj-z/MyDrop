"""Check a native ZIP end to end on its disposable build runner."""

import hashlib
import os
import subprocess
import sys
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path

from check_install import verify


def digest(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


@contextmanager
def installer(root):
    if sys.platform != "win32":
        env = dict(os.environ, XDG_BIN_HOME=str(root / "bin"))
        yield ["sh", str(root / "install.sh")], env, root / "bin/mydrop"
        return

    import winreg

    # install.ps1 edits the persistent user Path. Only run on a disposable
    # Windows runner, redirect the files and restore the original registry value.
    env = dict(os.environ, LOCALAPPDATA=str(root))
    command = ["pwsh", "-NoProfile", "-NonInteractive", "-File", str(root / "install.ps1")]
    binary = root / "Programs/MyDrop/mydrop.exe"
    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE
    ) as key:
        try:
            previous = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            previous = None
        try:
            yield command, env, binary
            if str(binary.parent) not in winreg.QueryValueEx(key, "Path")[0].split(";"):
                raise RuntimeError("Installer did not register its directory")
        finally:
            if previous is None:
                try:
                    winreg.DeleteValue(key, "Path")
                except FileNotFoundError:
                    pass
            else:
                winreg.SetValueEx(key, "Path", 0, previous[1], previous[0])
                if winreg.QueryValueEx(key, "Path") != previous:
                    raise RuntimeError("Failed to restore the runner's user Path")


def check(archive, expected):
    if digest(archive) != expected:
        raise ValueError("Standalone ZIP checksum mismatch")
    exe, script = ("MyDrop.exe", "install.ps1") if os.name == "nt" else ("MyDrop", "install.sh")
    notice = "MyDrop-NOTICES.txt"
    with tempfile.TemporaryDirectory(prefix="MyDrop test ") as folder:
        root = Path(folder)
        with zipfile.ZipFile(archive) as package:
            if package.namelist() != [exe, script, notice, "LICENSE", "noble-hashes.LICENSE"]:
                raise ValueError("Unexpected ZIP contents")
            package.extractall(root)
        with installer(root) as (command, env, binary):
            installed = binary.with_name(notice)
            subprocess.run(command, env=env, check=True, timeout=45)
            retry = subprocess.run(command, env=env, check=False, capture_output=True, timeout=45)
            if not retry.returncode or b"already exists" not in retry.stderr:
                raise RuntimeError("Expected installer to refuse a second installation")
            for source, copy in [(root / exe, binary), (root / notice, installed)]:
                if not source.stat().st_size or digest(source) != digest(copy):
                    raise ValueError(f"Installed {source.name} differs from ZIP")
                print(f"Installed {source.name} SHA-256 {digest(copy)}")
            verify(str(binary))
            binary.unlink()
            installed.unlink()
            binary.parent.rmdir()
    print("Verified ZIP, installer, overwrite refusal, installed session and manual removal.")


if __name__ == "__main__":
    check(Path(sys.argv[1]), sys.argv[2])
