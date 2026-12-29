# Getting started

Install MyDrop on the computer that will hold the shared files. The other device only needs a browser. Connect both devices to the same trusted local network.

Choose **one** method below. Download the matching file from [the latest published release](https://github.com/wiraj-z/MyDrop/releases/latest). The packages and ZIPs include Python.

[Windows](#windows) · [macOS](#macos) · [Ubuntu or Debian](#ubuntu-or-debian) · [Fedora](#fedora) · [Standalone Linux](#standalone-linux) · [From source](#from-source)

Binary targets are Windows x64, Apple silicon macOS and x86-64 Linux. For other architectures, try the source installation with a supported Python.

For **v0.1.1**, extract the entire ZIP and keep `MyDrop-NOTICES.txt` beside the executable. The installer copies both files. DEB and RPM packages install the notices under `/usr/share/licenses/mydrop/`.

## Verify a download

Before installing, open a terminal in the download folder. Use `checksums.txt` from the **same release** as your download. For the latest version, [download its checksums](https://github.com/wiraj-z/MyDrop/releases/latest/download/checksums.txt). Compare the SHA-256 value with the line for your filename. Letter case doesn't matter. If the values differ, discard the file and download it again.

On **Windows**, use PowerShell.

```powershell
Get-FileHash .\MyDrop-Windows.zip -Algorithm SHA256
```

On **macOS**, use Terminal.

```sh
shasum -a 256 MyDrop-macOS.zip
```

On **Linux**, save `checksums.txt` beside the downloaded package or ZIP. This checks all listed files present in that folder. Look for your filename followed by `OK`.

```sh
sha256sum --check --ignore-missing checksums.txt
```

## Windows

Extract `MyDrop-Windows.zip` and open PowerShell in the extracted folder.

```powershell
.\install.ps1
```

To run once without installing, use this instead.

```powershell
.\MyDrop.exe --approve
```

## macOS

Extract `MyDrop-macOS.zip` and open Terminal in the extracted folder.

```sh
sh install.sh
```

To run once without installing, use this instead.

```sh
chmod +x MyDrop
./MyDrop --approve
```

## Ubuntu or Debian

The package checks use Ubuntu 24.04 and Debian 13 containers on x86-64. Run this in the download folder.

```sh
sudo apt install ./mydrop.deb
```

## Fedora

The package checks use a Fedora 44 container on x86-64. Run this in the download folder.

```sh
sudo dnf install ./mydrop.rpm
```

## Standalone Linux

Extract `MyDrop-Linux.zip` on an x86-64 computer and open a terminal in the extracted folder.

```sh
sh install.sh
```

To run once without installing, use this instead.

```sh
chmod +x MyDrop
./MyDrop --approve
```

## From source

Download and extract the source archive from the same release, or use an existing checkout to test this candidate. Open a terminal in the folder containing `pyproject.toml`. Use [uv](https://docs.astral.sh/uv/getting-started/installation/) and Python 3.13 or 3.14. The browser client is already built.

To modify the bundled tray libraries, use `MyDrop-0.1.1-source.zip` from the v0.1.1 release and follow [REBUILDING.md](../REBUILDING.md). The commands below install MyDrop with dependencies from the package registry.

```sh
uv tool install .
```

Want tray controls? Add the desktop extra from the same folder.

```sh
uv tool install --reinstall '.[desktop]'
```

## Make your first transfer

Already see a QR code? [Connect your phone](../README.md#connect-your-phone). Otherwise, open a new terminal as your regular user and check the installed version. If the installer printed a directory to add to your `PATH`, add it first.

```sh
mydrop --version
```

Follow the [quick start](../README.md#quick-start) to start sharing and send a photo.

The terminal prints the exact folder. By default it's `~/MyDrop/shared` on Linux and macOS or `%USERPROFILE%\MyDrop\shared` on Windows. To change it, see [sharing another folder](usage.md#share-another-folder).

If the command or the QR code doesn't work, try [troubleshooting](troubleshooting.md).

## Update or remove MyDrop

Stop sharing first. Your shared folder and settings stay in place.

To update a DEB or RPM installation, repeat the install step with the new package. To uninstall, choose the command for your system.

On **Ubuntu or Debian**, use APT.

```sh
sudo apt remove mydrop
```

On **Fedora**, use DNF.

```sh
sudo dnf remove mydrop
```

### ZIP installations

The installer won't overwrite an existing copy. Delete the installed executable and its adjacent `MyDrop-NOTICES.txt` file if present. For an update, run the new installer next.

- Windows installs to `%LOCALAPPDATA%\Programs\MyDrop\mydrop.exe`. If uninstalling, remove the MyDrop folder from your user `Path` too.
- macOS and Linux use `~/.local/bin/mydrop` unless you set `XDG_BIN_HOME`. Keep shared directories such as `~/.local/bin` on your `PATH`.

### uv installations

To update, open a checkout of the desired version and reinstall. To keep tray support, use the desktop command under [From source](#from-source) instead.

```sh
uv tool install --reinstall .
```

To uninstall, remove the tool from uv.

```sh
uv tool uninstall mydrop
```
