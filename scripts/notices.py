"""Collect redistribution notices from the actual frozen build and locked inputs."""

import json
import platform
import sys
import tomllib
from importlib.metadata import distribution, packages_distributions
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MATERIALS = ROOT / "packaging" / "licenses"
NOTICE = "MyDrop-NOTICES.txt"


def text(path):
    content = path.read_text(encoding="utf-8").strip()
    if not content:
        raise ValueError(f"Empty notice: {path.name}")
    return content


def python_notices(name, locked):
    dist = distribution(name)
    key = dist.name.lower().replace("_", "-")
    if locked.get(key) != dist.version:
        raise ValueError(f"Unreviewed distribution: {key} {dist.version}")
    files = sorted(
        entry
        for entry in dist.files or ()
        if entry.parts[0].endswith(".dist-info")
        and entry.name.upper().startswith(("LICENSE", "COPYING", "NOTICE"))
    )
    if not files or (
        key == "pystray" and not {"COPYING", "COPYING.LGPL"} <= {f.name for f in files}
    ):
        raise ValueError(f"Missing license materials for {name}")
    yield f"{key} {dist.version} — https://pypi.org/project/{key}/{dist.version}/"
    for file in files:
        yield f"{file.name}\n{text(Path(dist.locate_file(file)))}"


def collect(binary):
    from PyInstaller.archive.readers import CArchiveReader

    archive = CArchiveReader(str(binary))
    modules = {n.split(".")[0] for n in archive.open_embedded_archive("PYZ.pyz").toc}
    owners = packages_distributions()
    packages = {"pyinstaller"}
    if not {"PIL", "pystray", "watchfiles", "qrcode", "filelock", "platformdirs"} <= modules:
        raise ValueError("Incomplete frozen application inventory")
    for module in sorted(modules - sys.stdlib_module_names - {"mydrop"}):
        if module.startswith("_sysconfigdata_"):
            continue
        if module not in owners:
            raise ValueError(f"Unmapped frozen module: {module}")
        packages.update(owners[module])

    lock = tomllib.loads(text(ROOT / "uv.lock"))
    locked = {p["name"]: p["version"] for p in lock["package"]}
    if locked["watchfiles"] != "1.3.0":
        raise ValueError("Refresh the watchfiles Rust notices")
    metadata = {
        Path(n).as_posix() for n in archive.toc if n.startswith("mydrop-") and ".dist-info" in n
    }
    if metadata != {f"mydrop-{locked['mydrop']}.dist-info/METADATA"}:
        raise ValueError("Unexpected local build metadata in executable")
    version = platform.python_version()
    if version != "3.14.7" or text(Path(sys.base_prefix) / "BUILD") != "20260901":
        raise ValueError("Refresh the standalone Python license inventory before bundling")
    js = ROOT / "mydrop/web/noble-hashes.LICENSE"
    if js.read_bytes() != (ROOT / "node_modules/@noble/hashes/LICENSE").read_bytes():
        raise ValueError("Browser license differs from the installed dependency")
    noble = json.loads(text(ROOT / "package-lock.json"))["packages"]["node_modules/@noble/hashes"]
    native = sorted(Path(k).as_posix() for k, v in archive.toc.items() if v[-1] == "b")
    yield f"MyDrop {locked['mydrop']} for {sys.platform} {platform.machine()}"
    yield text(ROOT / "LICENSE")
    yield f"@noble/hashes {noble['version']} — {noble['resolved']}\n{text(js)}"
    if sys.platform.startswith("linux"):
        for item in native:
            if not item.startswith(
                ("PIL/", "pillow.libs/", "watchfiles/", "lib-dynload/")
            ) and item not in {
                "libpython3.14.so.1.0",
                "libgcc_s.so.1",
                "libstdc++.so.6",
                "libz.so.1",
            }:
                raise ValueError(f"Review native dependency: {item}")
    yield "Bundled native files\n" + "\n".join(native)
    yield "CPython " + version + " — https://www.python.org/"
    yield text(MATERIALS / "python-runtime.txt")
    if sys.platform.startswith("linux"):
        yield text(MATERIALS / "linux-runtime.txt")
    yield "pystray — Copyright (C) 2016-2022 Moses Palmér. LGPL version 3 or later."
    if "Xlib" in modules:
        yield "Python X Library — Copyright (C) 2000-2002 Peter Liljenberg. LGPL version 2.1 or later."
    for name in sorted(packages):
        yield from python_notices(name, locked)
    yield text(MATERIALS / "watchfiles-rust.txt")


def generate(binary):
    return ("\n\n".join(collect(binary)) + "\n").encode()
