# Rebuild MyDrop with modified tray libraries

Download `MyDrop-0.1.1-source.zip` and `checksums.txt` from the same [MyDrop release](https://github.com/wiraj-z/MyDrop/releases) as the executable. Use the **versioned source ZIP**. GitHub's automatic source archives omit the unpacked library sources.

Compare the archive's SHA-256 with its line in `checksums.txt` before extracting it. Use the command for your system.

| Platform | Command |
| --- | --- |
| Windows PowerShell | `Get-FileHash .\MyDrop-0.1.1-source.zip -Algorithm SHA256` |
| macOS | `shasum -a 256 MyDrop-0.1.1-source.zip` |
| Linux | `sha256sum MyDrop-0.1.1-source.zip` |

## Choose what to change

Extract into a fresh directory. Open a terminal in the folder containing this file and `pyproject.toml`. The archive includes MyDrop's source, frontend, lockfiles, build scripts, tests and the following upstream trees.

| Library | Editable modules | Terms |
| --- | --- | --- |
| pystray 0.19.5, all targets | `third-party/pystray/lib/pystray/` | LGPL 3 or later. See `third-party/pystray/COPYING.LGPL` and `COPYING`. |
| python-xlib 0.33, Linux only | `third-party/python-xlib/Xlib/` | LGPL 2.1 or later. See `third-party/python-xlib/LICENSE`. |

`third-party/SOURCES.txt` records the MyDrop commit, upstream URLs and SHA-256 hashes of the downloaded source archives. You may modify the libraries, rebuild MyDrop and reverse engineer it to debug those changes. The standalone executable embeds its own copies. Installing a library into a separate Python environment will not change an existing executable.

Edit the modules above or replace their contents with compatible code. Preserve the package directory names. The build uses the original dependency versions and metadata. If your changes need other dependencies, data files, attribution or new dynamic imports, update the lockfiles, [notices](scripts/notices.py) and [PyInstaller specification](packaging/MyDrop.spec) as appropriate before redistributing.

## Build and run

Build on the target OS and architecture (Windows x64, macOS Apple silicon or Linux x86-64). Use Node.js 24.15 or newer in the 24.x series, npm and [uv](https://docs.astral.sh/uv/getting-started/installation/) 0.12.15. The commands need network access for build tools and remaining dependencies unless cached. The Python runtime is managed CPython 3.14.7 build 20260901.

```sh
npm ci
npm run build
uv run --no-project --python 3.14.7 python scripts/rebuild.py
```

The script installs locked dependencies into a disposable environment, replaces the library packages with your editable copies and freezes that environment directly. It writes the executable, notices and installer to `release/`. Run it again after editing Python. For frontend edits, repeat `npm run build` first.

**Use this script for library changes.** The normal `npm run bundle` and `npm run package:linux` commands start from the locked wheels and will overwrite the rebuilt executable.

Run the installation check in a temporary session on the loopback interface. The script adds the Windows executable suffix automatically.

```sh
uv run --no-project --python 3.14.7 python scripts/check_install.py ./release/MyDrop
```

To try the tray locally, run `./release/MyDrop --host 127.0.0.1 --tray` on macOS or Linux, or `.\release\MyDrop.exe --host 127.0.0.1 --tray` in PowerShell. Use the tray menu to stop sharing. Desktop support and local OS trust settings apply. A local build has no upstream code signature.

To install, follow the [ZIP installation and removal instructions](docs/getting-started.md) using the contents of `release/`. Keep `MyDrop-NOTICES.txt` beside the executable. On x86-64 Linux, `bash scripts/package_linux.sh` packages the existing executable into DEB and RPM files without freezing it again.
