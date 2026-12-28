"""Collect redistribution notices from the actual frozen build and locked inputs."""

import hashlib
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


def library_credits(dist):
    """Retain the contributor notices stripped when freezing Python source."""
    credits = set()
    for entry in dist.files or ():
        if entry.suffix == ".py":
            for line in Path(dist.locate_file(entry)).read_text(encoding="utf-8").splitlines():
                if line.startswith("#") and "Copyright (C)" in line:
                    credits.add(line[1:].strip())
    if not credits:
        raise ValueError(f"Missing source credits for {dist.name}")
    return "\n".join(sorted(credits))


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
    if not files and (key, dist.version) == ("pyobjc-core", "13.1"):
        # The universal2 wheel lacks License.txt. Use the matching locked sdist.
        license_path = MATERIALS / "pyobjc-core-13.1.txt"
        digest = hashlib.sha256(license_path.read_bytes()).hexdigest()
        if digest != "0ca04b07928d4872b9d9bb22187ca0426dd8bfab08f26eada0999a71dc81aaff":
            raise ValueError("Unexpected PyObjC source license")
        files = [license_path]
    if not files or (
        key == "pystray" and not {"COPYING", "COPYING.LGPL"} <= {f.name for f in files}
    ):
        raise ValueError(f"Missing license materials for {name}")
    yield f"{key} {dist.version} — https://pypi.org/project/{key}/{dist.version}/"
    if key in ("pystray", "python-xlib"):
        yield library_credits(dist)
    for file in files:
        path = file if file.is_absolute() else Path(dist.locate_file(file))
        yield f"{file.name}\n{text(path)}"


def standalone_version():
    version = platform.python_version()
    marker = Path(sys.base_prefix) / "BUILD"
    build = text(marker) if marker.is_file() else "unknown"
    if (version, build) != ("3.14.7", "20260901"):
        raise ValueError(
            f"Found CPython {version} build {build}. The license inventory requires "
            "managed CPython 3.14.7 build 20260901 (uv 0.12.15)."
        )
    return version


def collect(binary):
    from PyInstaller.archive.readers import CArchiveReader

    archive = CArchiveReader(str(binary))
    frozen = archive.open_embedded_archive("PYZ.pyz").toc
    modules = {n.split(".")[0] for n in frozen}
    if any("imagemath" in n.lower() or "imagingmath" in n.lower() for n in (*frozen, *archive.toc)):
        raise ValueError("Reassess Pillow GHSA-rr9w-vmjp-9cg9 before bundling ImageMath")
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
    if locked["pystray"] != "0.19.5" or locked["python-xlib"] != "0.33":
        raise ValueError("Review LGPL sources and attributions for this version")
    if locked["watchfiles"] != "1.3.0":
        raise ValueError("Refresh the watchfiles Rust notices")
    metadata = {
        Path(n).as_posix() for n in archive.toc if n.startswith("mydrop-") and ".dist-info" in n
    }
    if metadata != {f"mydrop-{locked['mydrop']}.dist-info/METADATA"}:
        raise ValueError("Unexpected local build metadata in executable")
    version = standalone_version()
    js = ROOT / "mydrop/web/noble-hashes.LICENSE"
    if js.read_bytes() != (ROOT / "node_modules/@noble/hashes/LICENSE").read_bytes():
        raise ValueError("Browser license differs from the installed dependency")
    noble = json.loads(text(ROOT / "package-lock.json"))["packages"]["node_modules/@noble/hashes"]
    native = sorted(Path(k).as_posix() for k, v in archive.toc.items() if v[-1] == "b")
    yield f"MyDrop {locked['mydrop']} for {sys.platform} {platform.machine()}"
    yield (
        "Application and LGPL library sources, licenses and rebuild instructions:\n"
        f"https://github.com/wiraj-z/MyDrop/releases/download/v{locked['mydrop']}/"
        f"MyDrop-{locked['mydrop']}-source.zip\n"
        "See REBUILDING.md in the extracted archive."
    )
    yield (
        "This application includes pystray under the GNU LGPL version 3 or later. "
        "The license covers the library and its use. See COPYING and COPYING.LGPL below.\n"
        "Source: https://github.com/moses-palmer/pystray/tree/v0.19.5"
    )
    if "Xlib" in modules:
        yield (
            "This application includes python-xlib under the GNU LGPL version 2.1 or later. "
            "The license covers the library and its use. See the python-xlib LICENSE below.\n"
            f"Source: {next(p for p in lock['package'] if p['name'] == 'python-xlib')['sdist']['url']}"
        )
    yield (
        "You may modify these libraries, rebuild MyDrop with compatible replacements "
        "and reverse engineer it to debug such changes.\n"
        "This software is based in part on the work of the Independent JPEG Group.\n"
        "This software is based in part on the work of the FreeType Team."
    )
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
    for name in sorted(packages):
        yield from python_notices(name, locked)
    yield text(MATERIALS / "watchfiles-rust.txt")


def generate(binary):
    return ("\n\n".join(collect(binary)) + "\n").encode()
