# Getting started with MyDrop

Set up MyDrop on the computer where you want to keep your files. Your phone or tablet only needs a browser on the same trusted network.

## Choose your computer

The Windows, macOS and Linux guides also show how to try MyDrop without installing it.

| Computer | Guide |
| --- | --- |
| Windows with an x64 processor | [Windows](install/windows.md) |
| Mac with Apple silicon | [macOS](install/macos.md) |
| Ubuntu, Debian, Fedora or another x86-64 Linux distribution | [Linux](install/linux.md) |
| Intel Mac, ARM Linux or another computer without a matching download | [From source](#from-source) |

Already installed? [Make your first transfer](#make-your-first-transfer) or [update or remove MyDrop](#update-or-remove-mydrop).

## Make your first transfer

Open PowerShell on Windows or Terminal on macOS or Linux and run `mydrop --approve`. If you already see a QR code, leave that window open.

[Connect your phone and send a photo](../README.md#connect-your-phone) · [Troubleshoot a connection](troubleshooting.md#my-phone-cant-connect)

## Verify a download

You can check that the file you received matches the one published on GitHub. Keep the original filename and check ZIP files **before** extracting them.

1. Download [checksums.txt](https://github.com/wiraj-z/MyDrop/releases/latest/download/checksums.txt) into the same folder as your download. If you're using an older version, get both files from the [same release](https://github.com/wiraj-z/MyDrop/releases).
2. Open a terminal in that folder using the steps below for your computer.
3. Check the result for your exact filename. If it doesn't match, stop and download the file again.

**Windows** — Open the download folder in File Explorer. Type `powershell` in the address bar and press **Enter**.

```powershell
Get-FileHash .\MyDrop-Windows.zip -Algorithm SHA256
```

**macOS** — Open Terminal, type `cd` followed by a space, drag the download folder into Terminal and press **Return**.

```sh
shasum -a 256 MyDrop-macOS.zip
```

On Windows and macOS, compare the long string of letters and numbers with the line for your file in `checksums.txt`. Uppercase and lowercase letters count as the same. For a source ZIP, replace the ZIP name in the command with the one you downloaded.

**Linux** — Right-click an empty space in the download folder and choose **Open in Terminal**.

```sh
sha256sum --check --ignore-missing checksums.txt
```

Look for your filename followed by `OK`. This command skips files it can't find, so make sure your download appears in the results.

## From source

Use this option if there's no ready-made download for your computer. You'll need an internet connection. MyDrop requires Python 3.13 or newer and is tested with 3.13 and 3.14.

1. [Install uv](https://docs.astral.sh/uv/getting-started/installation/), the tool that sets up Python and MyDrop. Reopen PowerShell or Terminal and run `uv --version` to check it works.
2. Under **Assets** on the [latest release](https://github.com/wiraj-z/MyDrop/releases/latest), download the file ending in `-source.zip`, for example `MyDrop-0.1.1-source.zip`. [Check the download](#verify-a-download) and extract it. If you already have the project files, use that folder.
3. Open the folder that contains `pyproject.toml`. Open PowerShell or Terminal there using the [same steps as for checking a download](#verify-a-download).
4. Run the command below. The final dot tells uv to use the project in this folder. If needed, uv downloads Python 3.14 for you.

```sh
uv tool install --python 3.14 .
```

If uv warns that the command folder isn't on your `PATH`, run `uv tool update-shell` and reopen your terminal. Run `mydrop --version`, then [make your first transfer](#make-your-first-transfer).

<details>
<summary>Optional desktop tray controls</summary>

From the same project folder, install the extra libraries for the [desktop tray](usage.md#use-the-desktop-tray).

```sh
uv tool install --python 3.14 --reinstall '.[desktop]'
```

To modify or replace the bundled tray libraries, see [Rebuilding MyDrop](../REBUILDING.md).

</details>

## Update or remove MyDrop

Stop sharing with **Ctrl+C** first. For a background session, run `mydrop stop`. These steps leave your shared files and settings in place.

### ZIP installations

The installer won't replace an existing copy. Open the **installation folder** below and remove only the two files listed. Older versions may have no notices file.

| System | Open this folder | Files to remove |
| --- | --- | --- |
| Windows | Paste `%LOCALAPPDATA%\Programs\MyDrop` into the File Explorer address bar | `mydrop.exe` and `MyDrop-NOTICES.txt` |
| macOS | In Finder, press **Command + Shift + G** and enter `~/.local/bin` | `mydrop` and `MyDrop-NOTICES.txt` |
| Linux | In your file manager, press **Ctrl + L** and enter `~/.local/bin` | `mydrop` and `MyDrop-NOTICES.txt` |

If you set `XDG_BIN_HOME` on macOS or Linux, use that folder instead. Keep `~/.local/bin` itself because other programs may use it.

- **To update**, [install the new ZIP](#choose-your-computer) and run `mydrop --version`.
- **To uninstall on Windows**, also search Start for **Edit environment variables for your account**. Under **User variables**, edit **Path** and remove only the entry for the MyDrop installation folder.
- **If you ran directly from a ZIP**, just remove the extracted program folder when you're done. Keep your shared folder.

### Linux packages

To update, [repeat the Linux installation](install/linux.md) with the newer package. To uninstall, run the command for your system.

| System | Uninstall command |
| --- | --- |
| Ubuntu or Debian | `sudo apt remove mydrop` |
| Fedora | `sudo dnf remove mydrop` |

### uv installations

To update, open a terminal in the new source folder and run `uv tool install --python 3.14 --reinstall .`. To keep the tray controls, use the desktop command under [From source](#from-source) instead.

To uninstall, run `uv tool uninstall mydrop`.
