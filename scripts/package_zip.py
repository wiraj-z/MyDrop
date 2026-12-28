"""Assemble the release ZIP and compare its payload with the verified build."""

import hashlib
import os
import sys
import zipfile

from notices import NOTICE, ROOT, generate


def verify_architecture(exe, platform):
    with exe.open("rb") as stream:
        header = stream.read(64)
        if platform == "Linux":
            valid = header.startswith(b"\x7fELF\x02\x01") and header[18:20] == b"\x3e\x00"
        elif platform == "Windows":
            stream.seek(int.from_bytes(header[60:64], "little"))
            valid = header.startswith(b"MZ") and stream.read(6) == b"PE\x00\x00\x64\x86"
        else:
            valid = header.startswith(b"\xcf\xfa\xed\xfe\x0c\x00\x00\x01")
        if not valid:
            raise ValueError(f"Unexpected {platform} architecture or executable format")


def package():
    platform = {"win32": "Windows", "darwin": "macOS", "linux": "Linux"}[sys.platform]
    release = ROOT / "release"
    exe = release / ("MyDrop.exe" if platform == "Windows" else "MyDrop")
    installer = release / ("install.ps1" if platform == "Windows" else "install.sh")
    verify_architecture(exe, platform)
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
    # Pass the digest between build and install steps, without uploading branch artifacts.
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    print(f"Verified {output.name} SHA-256 {digest}")
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as step:
            print(f"sha256={digest}", file=step)
    report = notices.read_text(encoding="utf-8")
    for line in report.splitlines():
        if " — https://pypi.org/project/" in line:
            print(line)
    inventory = report.split("Bundled native files\n", 1)[1]
    print("Frozen inventory excludes PIL.ImageMath and _imagingmath.")
    print("Native files for maintainer review")
    print(inventory.partition("\n\n")[0])


if __name__ == "__main__":
    package()
