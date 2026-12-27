<h1 align="center">
  <img src="docs/mydrop-banner.png" alt="MyDrop" width="100%">
</h1>

<p align="center">
  <strong>Share files and text over your local network.</strong><br>
  Scan a QR code to connect your phone’s browser to your computer.<br>
  Transfers go directly between devices, without a phone app or cloud account.
</p>

<p align="center">
  <a href="#installation">Installation</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#file-transfers">File transfers</a> ·
  <a href="#shared-clipboard">Shared clipboard</a> ·
  <a href="#sessions">Sessions</a>
  <br>
  <a href="#access-controls">Access controls</a> ·
  <a href="#updates-and-removal">Updates and removal</a> ·
  <a href="#troubleshooting">Troubleshooting</a> ·
  <a href="docs/configuration.md">Configuration</a> ·
  <a href="docs/development.md">Development</a> ·
  <a href="#license">License</a>
</p>

## Installation

Install MyDrop on your **computer**. Choose a file from the project’s **GitHub Releases** and open a terminal in the download folder. For a ZIP, extract it first and run the command inside the extracted folder.

| System | Download | Install |
| --- | --- | --- |
| Ubuntu 24.04 · Debian 13 | `mydrop.deb` | `sudo apt install ./mydrop.deb` |
| Fedora 44 | `mydrop.rpm` | `sudo dnf install ./mydrop.rpm` |
| Windows · PowerShell | `MyDrop-Windows.zip` | `.\install.ps1` |
| macOS | `MyDrop-macOS.zip` | `sh install.sh` |
| Linux · standalone | `MyDrop-Linux.zip` | `sh install.sh` |

All downloads include Python. The Linux builds target x86-64. After installing, open a new terminal and run `mydrop --version` to check your installation.

<details>
<summary><strong>Run once, verify a download or install from source</strong></summary>

- **Run once** — Extract the ZIP and run `.\MyDrop.exe` in PowerShell or `chmod +x MyDrop && ./MyDrop` on Linux or macOS.
- **Verify a download** — Compare the file’s SHA-256 hash with its entry in the release’s `checksums.txt`.
- **Install from source** — With [uv](https://docs.astral.sh/uv/getting-started/installation/) and Python 3.13 or 3.14, run `uv tool install .` from the folder containing `pyproject.toml`. For tray controls, use `uv tool install '.[desktop]'`.

</details>

## Quick start

Connect both devices to the same trusted network. In a terminal on your computer, start MyDrop as your regular user.

```sh
mydrop
```

1. **Scan the QR code** with your phone’s camera and open the link in your browser.
2. **Send a photo** by tapping **Choose files**. When the upload finishes, it appears under **Shared files**.
3. **Find the photo** in the folder printed in the terminal. The default is `~/MyDrop/shared` on Linux and macOS or `%USERPROFILE%\MyDrop\shared` on Windows.
4. **Stop sharing** with **Ctrl+C**. Completed files stay on your computer.

> [!IMPORTANT]
> Keep the link private. Anyone with it can upload and download files by default. Start with `mydrop --approve` to [approve each browser](#access-controls). The default HTTP connection is unencrypted.

## File transfers

| Task | What to do |
| --- | --- |
| Send files to your phone | Put them in the computer’s shared folder, then tap a filename on your phone. |
| Upload from a browser | Choose files or drag them onto the page. If a name is taken, MyDrop saves both copies. |
| Share a different folder | Run `mydrop --folder "./Photos"` from the folder that contains `Photos`. |
| Include subfolders | Run `mydrop --folders`. This exposes existing subfolders and enables **Choose folder** in supported browsers. |
| Find a photo or video | Search by name or path, then tap **Preview**. |
| Download all files | Choose **Download all (ZIP)**. This includes files outside the current search results. |
| Resume an upload | Keep the tab and session open. Tap **Retry** to continue from the last verified chunk. |

## Shared clipboard

Open the session on both devices. On the computer, run `mydrop open` in a second terminal to open the page.

1. Paste a link or type a message under **Shared clipboard** and choose **Send text**.
2. Choose **Copy** on the other device. If the browser blocks clipboard access, use the device’s copy command on the selected text.

Everyone in the session can read or replace the latest text. **Clear for everyone** removes it from the server. The clipboard is available in two-way sessions and holds up to 64 KiB by default.

## Sessions

To keep sharing after closing the terminal, start a background session with browser approval.

```sh
mydrop start --background --approve
```

| Command | What it does |
| --- | --- |
| `mydrop qr` | Show the QR code and link again. |
| `mydrop devices` | List connected browsers with live updates and pending approval codes. |
| `mydrop status` | Show active sessions and shared folders. |
| `mydrop stop` | Stop sharing and let active requests finish. |
| `mydrop --tray` | Start with desktop controls for opening the folder or stopping sharing. |
| `mydrop config --init` | Create a [settings file](docs/configuration.md) for future sessions. |

Links expire after 30 minutes of inactivity by default. Stop and restart MyDrop to get a fresh link.

## Access controls

Use a dedicated folder and choose what visitors can do.

| Start command | Browser access |
| --- | --- |
| `mydrop --approve` | Upload and download after entering a one-time code. |
| `mydrop --approve --mode send` | Download files only. |
| `mydrop --approve --mode receive` | Upload files without seeing the folder contents. |

Match the request ID in the browser to the one in the terminal. Enter the corresponding code in the browser within 30 seconds. For a background session, find the code with `mydrop devices`.

Browser approval controls who can join. To encrypt transfers, [configure HTTPS](docs/configuration.md#https).

## Updates and removal

Stop active sessions first. Your files and settings stay in place.

| Method | Update | Remove |
| --- | --- | --- |
| APT or DNF | Download the new package and repeat the [install command](#installation). | `sudo apt remove mydrop` or `sudo dnf remove mydrop` |
| ZIP | Remove the installed executable, then run the new installer. | Delete `~/.local/bin/mydrop` or `%LOCALAPPDATA%\Programs\MyDrop\mydrop.exe`. On Windows, remove its folder from your user `PATH`. |
| uv | Pull the latest source and run `uv tool install --reinstall .`. Use `'.[desktop]'` in place of `.` for tray support. | `uv tool uninstall mydrop` |

## Troubleshooting

- **Command not found?** Open a new terminal. For a ZIP install, check that the directory printed by the installer is on your `PATH`. For uv, run `uv tool update-shell` and restart your shell.
- **Phone can’t connect?** Try the full terminal URL, including the final slash. Check guest Wi-Fi isolation, VPN and firewall settings. If MyDrop picked the wrong interface, restart with `--host` followed by the computer’s Wi-Fi IPv4 address.
- **Code expired?** Reopen the session link to request a fresh code and allow browser cookies.
- **Upload stalled?** Check disk space and connectivity. Keep the tab open and choose **Retry**.
- **Background session failed?** Check `mydrop status` and the [session log](docs/configuration.md#session-state).

## License

MyDrop is available under the [MIT License](LICENSE). Bundled dependencies are covered by their own licenses.

---

[Back to installation ↑](#installation) · [Configuration and CLI options](docs/configuration.md) · [Building and testing MyDrop](docs/development.md)
