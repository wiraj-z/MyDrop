"""Freeze MyDrop with only the distribution metadata needed by --version."""

import os
import subprocess
import sys

from notices import ROOT
from stage_installer import stage


def bundle():
    # Stabilize module ordering in PyInstaller only.
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--clean",
            "--distpath",
            "release",
            "packaging/MyDrop.spec",
        ],
        cwd=ROOT,
        env=dict(os.environ, PYTHONHASHSEED="1"),
        check=True,
    )
    stage()


if __name__ == "__main__":
    bundle()
