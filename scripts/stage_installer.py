"""Place the native installer next to the PyInstaller output."""

import os
import shutil
from pathlib import Path

from notices import NOTICE, generate


def stage():
    scripts = Path(__file__).resolve().parent
    release = scripts.parent / "release"
    binary = release / ("MyDrop.exe" if os.name == "nt" else "MyDrop")
    (release / NOTICE).write_bytes(generate(binary))
    installer = "install.ps1" if os.name == "nt" else "install.sh"
    shutil.copyfile(scripts / installer, release / installer)


if __name__ == "__main__":
    stage()
