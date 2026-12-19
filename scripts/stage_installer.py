"""Place the native installer next to the PyInstaller output."""

import os
import shutil
from pathlib import Path

scripts = Path(__file__).resolve().parent
installer = "install.ps1" if os.name == "nt" else "install.sh"
shutil.copyfile(scripts / installer, scripts.parent / "release" / installer)
