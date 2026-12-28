"""Check the wheel payload and both redistributed license texts."""

import hashlib
import tomllib
import zipfile
from email.parser import BytesParser
from pathlib import Path


def check(root):
    version = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]
    wheel = root / f"dist/mydrop-{version}-py3-none-any.whl"
    metadata = f"mydrop-{version}.dist-info"
    with zipfile.ZipFile(wheel) as archive:
        if archive.testzip() or len(archive.namelist()) != len(set(archive.namelist())):
            raise ValueError("Invalid wheel or duplicate members")
        info = BytesParser().parsebytes(archive.read(f"{metadata}/METADATA"))
        if info["Name"] != "mydrop" or info["Version"] != version:
            raise ValueError("Unexpected wheel metadata")
        for src, dst in [
            ("LICENSE", f"{metadata}/licenses/LICENSE"),
            ("mydrop/web/noble-hashes.LICENSE", "mydrop/web/noble-hashes.LICENSE"),
            ("mydrop/web/app.js", "mydrop/web/app.js"),
            ("mydrop/web/style.css", "mydrop/web/style.css"),
            ("mydrop/web/index.html", "mydrop/web/index.html"),
        ]:
            data = archive.read(dst)
            if not data or data != (root / src).read_bytes():
                raise ValueError(f"Incorrect wheel payload for {src}")
    print(f"Verified {wheel.name} SHA-256 {hashlib.sha256(wheel.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    check(Path(__file__).resolve().parents[1])
