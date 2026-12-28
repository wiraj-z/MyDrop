"""Build the console application using the repository root as working directory."""

from pathlib import Path

root = Path(SPECPATH).parent
analysis = Analysis(
    [str(root / "mydrop.py")],
    datas=[(str(root / "mydrop/web"), "mydrop/web")],
    hiddenimports=["pystray._info"],
)
# PyInstaller discovers version("mydrop") and collects the entire dist-info
# directory, including checkout URLs and uv cache metadata.
analysis.datas = [
    entry
    for entry in analysis.datas
    if not entry[0].startswith("mydrop-")
    or ".dist-info" not in entry[0]
    or Path(entry[0]).name == "METADATA"
]
exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    [],
    name="MyDrop",
    console=True,
)
