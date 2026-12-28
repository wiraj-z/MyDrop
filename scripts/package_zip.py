"""Assemble the release ZIP and compare its payload with the verified build."""

import sys
import zipfile

from notices import NOTICE, ROOT, generate


def package():
    platform = {"win32": "Windows", "darwin": "macOS", "linux": "Linux"}[sys.platform]
    release = ROOT / "release"
    exe = release / ("MyDrop.exe" if platform == "Windows" else "MyDrop")
    installer = release / ("install.ps1" if platform == "Windows" else "install.sh")
    notices = release / NOTICE
    if notices.read_bytes() != generate(exe):
        raise ValueError("Frozen inventory and notice bundle differ")
    files = [exe, installer, notices, ROOT / "LICENSE", ROOT / "mydrop/web/noble-hashes.LICENSE"]
    output = ROOT / f"MyDrop-{platform}.zip"
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for file in files:
            archive.write(file, file.name)
    with zipfile.ZipFile(output) as archive:
        if archive.namelist() != [f.name for f in files]:
            raise ValueError("ZIP member mismatch")
        for file in files:
            if not file.stat().st_size or archive.read(file.name) != file.read_bytes():
                raise ValueError(f"ZIP content mismatch for {file.name}")
    print(f"Verified {output.name}")


if __name__ == "__main__":
    package()
