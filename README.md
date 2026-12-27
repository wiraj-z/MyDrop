# ![MyDrop](docs/mydrop-banner.png)

**MyDrop shares files and text directly between devices on your local network.** Run it on your computer, scan a QR code, and use your phone’s browser to send photos, download files or copy a link. You don’t need a phone app or a cloud account.

[Installation](#installation) · [Quick start](#quick-start) · [User guide](#user-guide) · [Troubleshooting](#troubleshooting) · [Development](#development)

## Installation

Install MyDrop on the **computer**. Open **Releases** on the project’s GitHub page and choose the download for your system. If a release is unavailable, [install from source](#install-from-source).

The packages and ZIPs include Python. To verify a download, compare its SHA-256 hash with the matching entry in the release’s `checksums.txt`.

### Linux packages

For an x86-64 computer, open a terminal in the download folder and run the command for your distribution.

| Tested on | Download | Install or update |
| --- | --- | --- |
| Ubuntu 24.04 and Debian 13 | `mydrop.deb` | `sudo apt install ./mydrop.deb` |
| Fedora 44 | `mydrop.rpm` | `sudo dnf install ./mydrop.rpm` |

The package installs `/usr/bin/mydrop`. Run MyDrop as your regular user.

### Standalone installation

Extract the ZIP and keep both files together. Open a terminal in the extracted folder. Choose **Install** to make the `mydrop` command available from any folder, or **Run once** to try it straight away.

| Platform | Download | Install | Run once |
| --- | --- | --- | --- |
| Windows (PowerShell) | `MyDrop-Windows.zip` | `.\install.ps1` | `.\MyDrop.exe` |
| macOS | `MyDrop-macOS.zip` | `sh install.sh` | `chmod +x MyDrop && ./MyDrop` |
| Linux | `MyDrop-Linux.zip` | `sh install.sh` | `chmod +x MyDrop && ./MyDrop` |

After installing, open a new terminal. On Linux and macOS, make sure the directory printed by the installer is on your `PATH`. It defaults to `~/.local/bin` unless you set `XDG_BIN_HOME`.

### Install from source

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and use Python 3.13 or 3.14. From the folder containing `pyproject.toml`, run the following command.

```sh
uv tool install .
```

For desktop tray controls, use `uv tool install '.[desktop]'` instead. The browser client is already built.

## Quick start

Connect the computer and phone to the same trusted network. Start MyDrop in a terminal on the computer. If you already see a QR code, skip to step 1.

```sh
mydrop
```

**Keep the session link private.** By default, anyone with the link can upload and download files. To approve each browser with a one-time code, start with `mydrop --approve`. The default HTTP connection is unencrypted. See [Access controls](#access-controls) for HTTPS setup.

1. **Connect your phone.** Scan the QR code in the terminal with your camera. Open the link in your browser. You can also type the full URL, including the final slash.
2. **Send a photo.** Tap **Choose files** on your phone and select a photo. Wait for it to appear under **Shared files**.
3. **Find it on the computer.** Open the folder printed in the terminal. By default it’s `MyDrop/shared` inside your home folder, or `%USERPROFILE%\MyDrop\shared` on Windows.
4. **Stop sharing.** Press **Ctrl+C** in the terminal. Completed files stay in the folder.

## User guide

### Transfers

| Task | How to do it |
| --- | --- |
| Send files to the computer | Tap **Choose files** or drag files onto the page. MyDrop keeps both copies if a filename already exists. |
| Send files to a phone | Put them in `~/MyDrop/shared` on the computer. On the phone, tap a filename under **Shared files**. |
| Share a different folder | Start with `mydrop --folder "./Photos"` from the directory containing `Photos`. |
| Transfer folders | Start with `mydrop --folders`. This shares existing subfolders and enables **Choose folder** in supported browsers. |
| Find or preview a file | Search by name or path, sort by date, name or size, and use **Show more** for the next 50 files. Choose **Preview** for supported images and videos. |
| Download everything | Choose **Download all (ZIP)**. The archive includes files outside the current search results. |
| Resume a failed upload | Keep the tab and session open. Choose **Retry** to continue from the last verified chunk, or **Dismiss** to discard the failed transfer. |

<details>
<summary>Transfer behavior and limits</summary>

Choose **Cancel** to stop an active or queued transfer. **Completed uploads** shows the history for this page. The file list updates automatically. Use the refresh button to check manually. Preview supports JPEG, PNG, WebP, GIF, MP4 and WebM, subject to browser codec support.

- The browser uploads several files in parallel. It calculates a SHA-256 digest for each chunk. The server verifies the chunk before advancing the offset. Resending an acknowledged chunk in the same job does not create a duplicate.
- Keep the tab and server session open for retries. Reloading the page loses the browser queue. Restarting the server invalidates previous upload IDs. Direct HTTP clients using plain PUT do not get browser chunk verification or resume support.
- Downloads support single HTTP byte ranges for clients that can resume. Generated ZIP downloads must restart from the beginning.
- Uploading another file with the same name preserves both files. For example, a second `photo.jpg` becomes `photo (1).jpg`.
- Space checks account for concurrent requests within the server. Local instances sharing the same folder and system temporary directory coordinate writes. Another instance may return a busy response. Other applications can still consume disk space.
- Normal shutdown clears partial files. On startup, writable sessions check for abandoned MyDrop transfer files with matching session locks. Stop all instances before manually removing older temporary files.

</details>

### Shared clipboard

1. Open the session link in a browser on both devices. On the computer you can also run `mydrop open` in a second terminal.
2. Under **Shared clipboard**, paste a link or type a message and choose **Send text**. MyDrop only shares text you submit.
3. Choose **Copy** on the other device. If the browser blocks clipboard access, use the device’s copy command on the selected text.

Everyone in the session can read, replace or clear the latest text. **Clear for everyone** removes it from the server. Copies already saved on devices stay there. The server keeps the text in memory until it’s replaced, cleared or the session ends.

The clipboard accepts up to 64 KiB of UTF-8 text by default. One-way sessions and `--text-bytes 0` disable it.

### Session commands

To keep sharing after closing your terminal, start a background session. When a browser asks for a pairing code, run `mydrop devices` to find it.

```sh
mydrop start --background --approve
```

| Command | Purpose |
| --- | --- |
| `mydrop` or `mydrop start` | Start in the foreground. Each launch creates a new session link. |
| `mydrop status` | Show running sessions, process IDs, sharing modes and folders. |
| `mydrop devices` | List browsers with live event streams and pending pairing codes. |
| `mydrop qr` | Print the QR code and link again. |
| `mydrop open` | Open the session page in the computer’s browser. |
| `mydrop stop` | Stop accepting requests and allow in-flight requests to finish. |
| `mydrop config` | Show effective settings and the paths for configuration and state. |
| `mydrop config --init` | Create the settings file without replacing an existing one. |
| `mydrop --help` or `mydrop --version` | Show options or the installed version. |

One background session can run alongside foreground sessions. When several are active, select one by its process ID, for example `mydrop qr --pid 1234` or `mydrop stop --pid 1234`. For an expired session, stop and start again to generate a new link. Use the tray in a foreground session. If your config enables it, add `--no-tray` to a background launch.

The commands use a separate, authenticated loopback connection on the host. Treat the state directory as private. On Linux the default location is `~/.local/state/mydrop/`. Background errors and optional verbose request logs go to `logs/mydrop.log` inside it. Pairing codes are available through `mydrop devices`.

## Updating or uninstalling

Stop active sessions first. Your shared files and settings stay in place.

| Installation | Update | Uninstall |
| --- | --- | --- |
| APT or DNF | Download the new package and repeat the [install command](#linux-packages). | Run `sudo apt remove mydrop` or `sudo dnf remove mydrop`. |
| ZIP installer | Remove the installed executable before running the new installer. | Delete the installed command, normally `~/.local/bin/mydrop` or `%LOCALAPPDATA%\Programs\MyDrop\mydrop.exe`. On Windows also remove its directory from your user `PATH`. |
| uv | Pull the latest source and run `uv tool install --reinstall .` or `uv tool install --reinstall '.[desktop]'`. | Run `uv tool uninstall mydrop`. |

To keep sharing an older folder, pass its absolute path with `--folder` or set `sharing.folder` in the [configuration file](#configuration).

## Access controls

With `mydrop --approve`, match the request ID on your phone to the one in the terminal. Enter the matching code on the phone within 30 seconds. For a background session, run `mydrop devices` to see pending codes.

By default, the server selects a local IPv4 address, generates a new secret link and expires it after 30 minutes of inactivity. Background listing and event requests do not extend the session. Restart to get a fresh link. Use `--host` to select a particular interface when a VPN or multiple connections affect detection.

Only regular files in the shared folder are listed by default. Dot-prefixed names, Windows hidden files, symbolic links and junctions are excluded. **Enabling `--folders` also shares existing subfolders** and permits nested uploads. The top-level `_app/` directory is reserved for application routes. Add any custom folder inside the repository to `.gitignore` yourself.

For an upload-only inbox, combine approval with receive mode. Visitors cannot list or download the folder contents.

```sh
mydrop --approve --mode receive --folder "./Inbox"
```

For HTTPS, supply a PEM certificate chain trusted by your devices and its private key. Store both outside the shared folder. The certificate must cover the address in the URL. Pairing controls access but does not encrypt HTTP.

```sh
mydrop --approve --cert ./cert.pem --key ./key.pem
```

### Desktop controls

With the desktop extra or standalone build, start a tray session using the following command.

```sh
mydrop --tray --approve
```

The tray menu opens MyDrop or the shared folder, lists IP addresses of browsers with active event streams, and stops sharing. Upload notifications depend on native tray support. Background tabs and browsers using fallback polling may be absent from the list. Keep the terminal accessible for QR codes and approval requests.

## Configuration

<details>
<summary>Persistent settings, example configuration and command-line options</summary>

Run `mydrop config --init` once to create a starter file. Edit the file printed by `mydrop config`, then restart the session. MyDrop uses the platform’s user configuration directory, normally `~/.config/mydrop/config.toml` on Linux. No file is required for default settings.

Command-line options override the TOML file, which overrides built-in defaults. Relative paths in TOML start at the configuration directory. Relative paths on the command line start in your current working directory. For example, this configuration requires browser approval and changes the shared folder.

```toml
[server]
host = "auto"
port = 0
timeout = 30

[sharing]
folder = "~/MyDrop/inbox"
mode = "both"
approval = true

[clipboard]
enabled = true
max_bytes = 65536

[desktop]
tray = false
```

Use `--no-approve`, `--no-folders`, `--no-verbose` or `--no-tray` to override a saved switch for one launch. Run `mydrop --help` for all startup options.

| Option | Default | Purpose |
| --- | --- | --- |
| `--folder PATH` | `~/MyDrop/shared` | Create or share a directory. Relative paths start at the current working directory. |
| `--host ADDRESS` | `auto` | Select the LAN address. Use `127.0.0.1` for local testing or explicitly select `0.0.0.0` for all IPv4 interfaces. |
| `--port PORT` | `0` | Pick an available port or request a specific port from 1 to 65535. |
| `--mode MODE` | `both` | From the host’s perspective, `send` allows downloads only and `receive` allows uploads only. |
| `--approve` | Off | Require a one-time code and issue a browser session cookie. |
| `--cert PATH`, `--key PATH` | Unset | Enable HTTPS. Both files are required. |
| `--expire SECONDS` | `1800` | Idle session lifetime. Zero disables expiry. |
| `--timeout SECONDS` | `30` | Idle socket timeout and pairing-code lifetime. |
| `--refresh SECONDS` | `5` | Event heartbeat and fallback refresh interval. Zero disables automatic file list updates. |
| `--connections N` | `32` | Limit simultaneous connections, including live update streams. |
| `--uploads N` | `4` | Limit simultaneous upload requests. Browser parallelism also respects the connection budget. |
| `--text-bytes N` | `65536` | Maximum UTF-8 text size for the shared clipboard. Zero disables it. |
| `--chunk-bytes N` | `4194304` | Set the browser upload chunk size, in bytes. |
| `--max-bytes N` | No fixed cap | Limit each upload. Available storage still applies. |
| `--reserve-bytes N` | `0` | Leave this many bytes free when admitting uploads. |
| `--folders` | Off | Enable recursive sharing and folder selection. |
| `--tray` | Off | Show native desktop controls and supported notifications. |
| `--verbose` | Off | Print peer addresses, request methods and status codes without logging request URLs. |

For example, limit each upload to 100 MB and leave 1 GB free.

```sh
mydrop --max-bytes 100000000 --reserve-bytes 1000000000
```

</details>

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Command not found | Open a new terminal. For a ZIP install, check the installer directory is on your `PATH`. For a uv install, check `uv tool dir --bin`, run `uv tool update-shell` if needed and restart your shell. |
| Background startup failed | Check `mydrop status` and the log under the state path shown by `mydrop config`. |
| Phone cannot connect | Check the Wi-Fi network, guest isolation, VPN, local firewall and address. Restart with `--host` followed by the computer’s Wi-Fi IPv4 address. |
| QR code is unreadable | Type the full terminal URL into the browser. Use the latest link after every restart. |
| Approval fails | Reopen the original link to request a fresh code. Check the matching ID and allow cookies. |
| Server is busy | Wait for other transfers to finish, then retry. Check whether another instance is writing to this folder. |
| Client is missing or stale | Reinstall the tool after updating the checkout. In an editable install, run `npm run build` after changing TypeScript. |
| Low disk space | Check free space, the per-file cap and the reserve setting. Retry after freeing space. |
| Transfer times out | Check connectivity. Increase `--timeout` if the network regularly pauses. |
| Tray unavailable | Use the desktop extra in a graphical session or omit `--tray` for terminal operation. |

## Development

Use Node.js 24.15 or newer in the 24.x series with npm and uv. Run `npm run setup` from the repository root to install dependencies and build the browser client. For an editable command that follows Python changes in this checkout, use `uv tool install --editable .`. Add `--reinstall` when switching from a regular installation.

<details>
<summary>Project layout, builds, tests and releases</summary>

### Project layout

| Path | Purpose |
| --- | --- |
| [mydrop/cli.py](mydrop/cli.py) and [mydrop/session.py](mydrop/session.py) | Commands, local controls and background sessions |
| [mydrop/config.py](mydrop/config.py) | TOML settings, CLI flags, validation and sharing permissions |
| [mydrop/server.py](mydrop/server.py) | Server lifecycle, resource limits, folder watching and live events |
| [mydrop/http/](mydrop/http/) | Routing and common headers in [handler.py](mydrop/http/handler.py), with separate handlers for pairing, downloads, uploads and clipboard updates |
| [mydrop/storage.py](mydrop/storage.py) | File visibility, naming, locking, partial uploads and checksum verification |
| [mydrop/desktop.py](mydrop/desktop.py) | Optional tray integration |
| [frontend/](frontend/) | TypeScript client. [main.ts](frontend/main.ts) starts the app, [app.ts](frontend/app.ts) connects the feature modules and manages live updates |
| [mydrop/web/](mydrop/web/) | HTML, CSS, generated browser bundle and third-party license shipped with the Python package |
| [tests/server/](tests/server/), [tests/client/](tests/client/) and [tests/e2e/](tests/e2e/) | Python, TypeScript and Playwright tests grouped by feature |
| [scripts/](scripts/) | Installers, installation checks and the loopback benchmark |
| [checks.yml](.github/workflows/checks.yml) | CI for Linux, Windows and macOS |

For a change to shared text, start with [the Python clipboard handler](mydrop/http/clipboard.py) and [the TypeScript clipboard module](frontend/clipboard.ts). If the file listing response changes, update [the listing endpoint](mydrop/http/downloads.py) and [its TypeScript types](frontend/types.ts) together.

Edit TypeScript in `frontend/` and HTML and CSS in `mydrop/web/`. Run `npm run build` after TypeScript edits and commit the generated `mydrop/web/app.js` with the source changes. CI checks that the bundle is current. Run `uv build --wheel` to package the Python code and browser assets.

Use `npm start` to rebuild and launch the server. Pass options after `--`, for example `npm start -- --approve`. Use `npm run bundle` to build the standalone executable and installer under `release/` on the target operating system. The old `uv run mydrop.py` entry point remains available.

On x86-64 Linux, `npm run package:linux` builds the standalone executable with uv-managed Python 3.14 and produces `release/mydrop.deb` and `release/mydrop.rpm`. The first build uses curl to download nFPM and verifies its SHA-256 digest before extraction. Run `bash scripts/check_linux_packages.sh` with Docker or `CONTAINER_ENGINE=podman bash scripts/check_linux_packages.sh` with Podman to test installation and removal in disposable containers.

### Verification

Run `npm run lint` for the same Ruff and Prettier checks as CI. Use `npm run format` to apply automatic fixes and formatting.

Run `npm test` to check TypeScript, build the client and run both coverage suites. The tests use synthetic files, temporary folders and local sockets.

- `npm run test:client` runs Vitest with jsdom. Statements, branches, functions and lines must each reach 90%. Open `coverage/index.html` for details.
- `npm run test:server` runs Python unittest with coverage.py. The combined statement and branch score must reach 90%. Build the client first when running this alone.
- `npx playwright install --with-deps chromium webkit` prepares supported hosts for `npm run test:browser`. The tests simulate a lost acknowledgement, retry, verify bytes, check live updates and run axe accessibility checks in desktop Chromium, Android emulation and iPhone-sized WebKit.
- `python3 scripts/check_install.py` exercises the installed command in a temporary directory using loopback, pairing, a file upload and clipboard sharing. Stop any existing background instance before running it.
- `uv run --locked python scripts/benchmark.py --workers 4 --mib 16` measures parallel plain HTTP transfers on loopback. It does not measure Wi-Fi speed or browser hashing overhead.

### Publishing a release

Push a version tag such as `v0.2.0` on the commit you want to release. Use the version in `pyproject.toml`. The workflow accepts tags of the form `vMAJOR.MINOR.PATCH` with numeric components.

The Python 3.14 jobs upload the tested executable and installer for each platform. The Linux job also verifies the tag against the project version and tests the packages on Ubuntu, Debian and Fedora. Once all six jobs pass, GitHub Actions publishes `MyDrop-Linux.zip`, `MyDrop-Windows.zip`, `MyDrop-macOS.zip`, `mydrop.deb`, `mydrop.rpm` and `checksums.txt` with generated release notes. Branch pushes and pull requests run checks only.

</details>
