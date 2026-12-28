"""Freeze MyDrop with the editable LGPL sources from the release ZIP."""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def libraries():
    yield "pystray", Path("third-party/pystray/lib/pystray")
    if sys.platform.startswith("linux"):
        yield "Xlib", Path("third-party/python-xlib/Xlib")


def rebuild():
    # Install locked metadata and dependencies in private copies, never in the user's venv.
    with tempfile.TemporaryDirectory() as tmp:
        env = Path(tmp) / "venv"
        subprocess.run(
            [
                "uv",
                "sync",
                "--locked",
                "--managed-python",
                "--python",
                "3.14.7",
                "--group",
                "bundle",
                "--extra",
                "desktop",
                "--link-mode",
                "copy",
            ],
            cwd=ROOT,
            env=dict(os.environ, UV_PROJECT_ENVIRONMENT=str(env)),
            check=True,
        )
        python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        site = Path(
            subprocess.check_output(
                [python, "-I", "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
                text=True,
            ).strip()
        )
        if not site.resolve().is_relative_to(env.resolve()):
            raise ValueError("Expected a disposable virtual environment")
        for module, source in libraries():
            if not (ROOT / source / "__init__.py").is_file():
                raise ValueError(f"Missing {source}. Extract the full MyDrop source ZIP.")
            # Replace the entire module so files deleted by the recipient stay deleted.
            shutil.rmtree(site / module)
            shutil.copytree(
                ROOT / source, site / module, ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
            )
        subprocess.run([python, "scripts/bundle.py"], cwd=ROOT, check=True)


if __name__ == "__main__":
    rebuild()
