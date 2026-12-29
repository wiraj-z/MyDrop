"""Exercise the recipient rebuild from the exact source ZIP before publication."""

import hashlib
import secrets
import shutil
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from importlib.metadata import distribution
from pathlib import Path

from check_install import verify
from PyInstaller.archive.readers import CArchiveReader
from rebuild import ROOT, libraries


def check_sources(root, module, source):
    dist = distribution("python-xlib" if module == "Xlib" else "pystray")
    installed = {
        Path(entry).relative_to(module): Path(dist.locate_file(entry))
        for entry in dist.files or ()
        if entry.parts[0] == module and entry.suffix == ".py"
    }
    supplied = {p.relative_to(root / source): p for p in (root / source).rglob("*.py")}
    if not installed or installed.keys() != supplied.keys():
        raise ValueError(f"Source file list differs for {module}")
    for path, file in installed.items():
        if file.read_bytes().replace(b"\r\n", b"\n") != supplied[path].read_bytes().replace(
            b"\r\n", b"\n"
        ):
            raise ValueError(f"Source differs from wheel: {module}/{path}")
    print(f"Verified {len(installed)} source files for {module}")


def check(archive, expected):
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]
    stem = f"MyDrop-{version}-source"
    if (
        archive.name != stem + ".zip"
        or hashlib.sha256(archive.read_bytes()).hexdigest() != expected
    ):
        raise ValueError("Unexpected source archive name or checksum")
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(archive) as package:
            package.extractall(tmp)
        root = Path(tmp) / stem
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip()
        record = (root / "third-party/SOURCES.txt").read_text(encoding="utf-8")
        if record.splitlines()[0] != f"MyDrop {version} commit {revision}":
            raise ValueError("Wrong source revision")

        markers = {}
        for module, source in libraries():
            check_sources(root, module, source)
            marker = markers[module] = secrets.token_hex(16)
            with (root / source / "__init__.py").open("a", encoding="utf-8") as out:
                print(f"\n_mydrop_rebuild_check = {marker!r}", file=out)

        npm = shutil.which("npm")
        subprocess.run([npm, "ci"], cwd=root, check=True)
        subprocess.run([npm, "run", "build"], cwd=root, check=True)
        if (root / "mydrop/web/app.js").read_bytes() != (ROOT / "mydrop/web/app.js").read_bytes():
            raise ValueError("Rebuilt browser client differs")
        subprocess.run([sys.executable, "scripts/rebuild.py"], cwd=root, check=True)
        binary = root / "release" / ("MyDrop.exe" if sys.platform == "win32" else "MyDrop")
        frozen = CArchiveReader(str(binary)).open_embedded_archive("PYZ.pyz")
        for module, marker in markers.items():
            if marker not in frozen.extract(module).co_consts:
                raise ValueError(f"Modified {module} missing from the executable")
            print(f"Verified modified {module} inside the rebuilt executable")
        verify(str(binary))


if __name__ == "__main__":
    check(Path(sys.argv[1]), sys.argv[2])
