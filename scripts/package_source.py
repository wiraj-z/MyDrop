"""Assemble the release sources from Git and two reviewed upstream archives."""

import hashlib
import io
import os
import subprocess
import tarfile
import tomllib
import zipfile
from pathlib import Path, PurePosixPath
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
# PyPI only publishes a wheel for this pystray release. Pin its upstream tag commit.
PYSTRAY = "1907f8681d6d421517c63d94f425f9cdd74d0034"
PYSTRAY_SHA256 = "2df980e432f349815c8b1e88f910c085c161a17ce7294f73a0e8d7651c5d9bac"
INPUTS = [
    "LICENSE",
    "README.md",
    "REBUILDING.md",
    "CHANGELOG.md",
    "SECURITY.md",
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
    "docs",
    "mydrop",
    "mydrop.py",
    "frontend",
    "tests",
    "scripts",
    "packaging",
    "pyproject.toml",
    "uv.lock",
    "package.json",
    "package-lock.json",
    "tsconfig.json",
    "tsconfig.test.json",
    "vitest.config.ts",
    "playwright.config.ts",
    ".prettierignore",
    ".prettierrc.json",
    ".github/workflows/checks.yml",
]


def library_files(name, data, digest):
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Source checksum mismatch for {name}")
    files = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for member in archive:
            if member.isdir():
                continue
            path = PurePosixPath(member.name)
            if (
                not member.isfile()
                or path.is_absolute()
                or ".." in path.parts
                or len(path.parts) < 2
                or "\\" in member.name
                or ":" in member.name
            ):
                raise ValueError(f"Unexpected source entry: {member.name}")
            key = "/".join((name, *path.parts[1:]))
            if key in files:
                raise ValueError(f"Duplicate source entry: {key}")
            files[key] = archive.extractfile(member).read()
    return files


def package():
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip()
    snapshot = subprocess.check_output(
        ["git", "archive", "--format=zip", revision, "--", *INPUTS], cwd=ROOT
    )
    with zipfile.ZipFile(io.BytesIO(snapshot)) as archive:
        files = {n: archive.read(n) for n in archive.namelist() if not n.endswith("/")}
    version = tomllib.loads(files["pyproject.toml"].decode())["project"]["version"]
    lock = {p["name"]: p for p in tomllib.loads(files["uv.lock"].decode())["package"]}
    if (
        lock["mydrop"]["version"] != version
        or lock["pystray"]["version"] != "0.19.5"
        or lock["python-xlib"]["version"] != "0.33"
    ):
        raise ValueError("Review source versions against the lockfile")
    if os.getenv("GITHUB_REF_TYPE") == "tag" and os.getenv("GITHUB_REF_NAME") != f"v{version}":
        raise ValueError("Tag and source version differ")

    xlib = lock["python-xlib"]["sdist"]
    origins = [f"MyDrop {version} commit {revision}"]
    for name, url, digest in [
        (
            "pystray",
            f"https://codeload.github.com/moses-palmer/pystray/tar.gz/{PYSTRAY}",
            PYSTRAY_SHA256,
        ),
        ("python-xlib", xlib["url"], xlib["hash"].removeprefix("sha256:")),
    ]:
        with urlopen(url, timeout=60) as response:
            sources = library_files(name, response.read(8 * 1024 * 1024), digest)
        files.update({f"third-party/{path}": content for path, content in sources.items()})
        origins.append(f"{name} {lock[name]['version']}\n{url}\nArchive SHA-256 {digest}")
    files["third-party/SOURCES.txt"] = ("\n\n".join(origins) + "\n").encode()
    for path in ("pystray/COPYING", "pystray/COPYING.LGPL", "python-xlib/LICENSE"):
        if not files.get("third-party/" + path):
            raise ValueError(f"Missing license: {path}")

    stem = f"MyDrop-{version}-source"
    output = ROOT / "dist" / (stem + ".zip")
    output.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(output, "w") as archive:
        for name, content in sorted(files.items()):
            # Fixed member metadata keeps a rebuild of the same revision stable.
            archive.writestr(zipfile.ZipInfo(f"{stem}/{name}"), content, zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(output) as archive:
        if len(archive.namelist()) != len(files) or any(
            archive.read(f"{stem}/{name}") != content for name, content in files.items()
        ):
            raise ValueError("Source archive mismatch")
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    print(f"Verified {output.name} from {revision} SHA-256 {digest}")
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as step:
            print(f"filename={output.name}\nsha256={digest}", file=step)


if __name__ == "__main__":
    package()
