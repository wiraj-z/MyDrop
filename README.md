# MyDrop

Share files directly between a computer and a browser on the same trusted network. Scan a QR code to share clipboard text, upload photos, preview media or download a folder as a ZIP. No phone app or cloud account is required.

**Keep the link private.** By default anyone with it can upload and download files, and HTTP is unencrypted. Use a dedicated folder. Add `--approve` to require a one-time code for each browser. Use a trusted certificate and key for HTTPS.

[Quick start](#quick-start) · [Session commands](#session-commands) · [Shared clipboard](#shared-clipboard) · [Transfers](#transfers) · [Access controls](#access-controls) · [Configuration](#configuration) · [Troubleshooting](#troubleshooting) · [Development](#development)

## Quick start

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and use Python 3.13 or 3.14. From the repository root, install the command once for your account.

```sh
uv tool install .
```

For tray support, use `uv tool install '.[desktop]'` instead. The package includes the compiled browser client. Node.js is needed only for frontend development and rebuilding the client.

Now start MyDrop **from any directory**.

```sh
mydrop
```

1. Connect both devices to the same trusted network.
2. Scan the terminal QR code or open the full URL, including the trailing slash.
3. Files go into **`~/MyDrop/shared`** by default. Launching from a different directory does not change the shared folder.
4. Press **Ctrl+C** to stop accepting requests. Completed files stay on disk.

Use `mydrop --approve` for browser pairing. Match the request ID in the browser to the terminal output and enter the corresponding one-time code. The default code lifetime is 30 seconds.

**Existing files stay in place when upgrading.** To continue sharing your old folder, set `sharing.folder` in the [configuration file](#configuration) or pass its absolute path with `--folder`.

### Session commands

To keep sharing after closing your terminal, start a background session.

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

### Updating or uninstalling

To update a regular install after pulling changes, run `uv tool install --reinstall .` from the checkout. For tray support, use `uv tool install --reinstall '.[desktop]'`. Stop active sessions before replacing or removing the command. Run `uv tool uninstall mydrop` from any directory to remove a uv installation. This leaves the shared files and user settings in place.

### Standalone installation

Download the ZIP for your operating system from GitHub Releases and extract both files into the same directory. To verify a download, compare its SHA-256 hash with the matching entry in `checksums.txt`.

If you have a native [standalone build](#development), keep the installer beside its executable and choose one installation method per machine.

- **Linux or macOS** — Run `sh install.sh` from the release directory. The command goes in `~/.local/bin` unless `XDG_BIN_HOME` is set. Ensure the directory is on your PATH.
- **Windows** — Run `.\install.ps1` in PowerShell from the release directory. It installs into `%LOCALAPPDATA%\Programs\MyDrop` and adds that directory to the user PATH. Open a new terminal.

Both installers refuse to replace an existing destination. To remove a standalone installation, stop sharing and remove the installed executable. On Windows also remove its directory from your user PATH. You can run the executable directly without installing it.

## Shared clipboard

Open the same session link in a browser on each device, including the computer running MyDrop. In the default two-way mode, each browser shows a **Shared clipboard**.

1. Type or paste text into the draft box and choose **Send text**. MyDrop never reads your system clipboard automatically.
2. On the other device, choose **Copy**. If the browser blocks clipboard access, MyDrop selects the text so you can use the device’s Copy command. With automatic updates disabled, choose **Refresh** first.
3. Choose **Clear for everyone** to remove the shared text from the server. This cannot erase copies already saved on a device.

**All browsers with session access can read, replace or clear the latest text.** Use browser approval and HTTPS for private sessions. The text lives in server memory until it is replaced, cleared, the session expires or the server stops. It is excluded from file downloads and ZIP archives. Drafts stay in the current page. If another device sends text while you are editing, review the new shared value before replacing it.

The default limit is 64 KiB of UTF-8 text. Use `--text-bytes 0` to disable sharing. The clipboard is also disabled in one-way modes (`send` and `receive`).

## Transfers

| Task | How to do it |
| --- | --- |
| Send to the computer | Tap **Choose files** or drop files onto the page. Use **Choose folder** with `--folders` in supported browsers. |
| Send to the phone | Place files in the shared folder. Tap a filename on the phone to download it. |
| Find a file | Search by filename or path, sort by date, name or size, and use **Show more** for the next 50 results. |
| Preview media | Choose **Preview** for JPEG, PNG, WebP, GIF, MP4 and WebM files. Playback depends on browser codec support. |
| Download everything | **Download all (ZIP)** streams the whole visible share, including files outside the current search results. |
| Manage uploads | **Cancel** stops a queued or active transfer. **Retry** continues from the last verified chunk. **Dismiss** discards a failed transfer. **Completed uploads** shows history for this page. |

The file list uses server-sent events while the page is visible. A timed refresh takes over if the stream is unavailable. Press the refresh button to update manually. The theme follows the device until you toggle it on the page.

### Reliability and limits

- The browser uploads several files in parallel. It calculates a SHA-256 digest for each chunk. The server verifies the chunk before advancing the offset. Resending an acknowledged chunk in the same job does not create a duplicate.
- Keep the tab and server session open for retries. Reloading the page loses the browser queue. Restarting the server invalidates previous upload IDs. Direct HTTP clients using plain PUT do not get browser chunk verification or resume support.
- Downloads support single HTTP byte ranges for clients that can resume. Generated ZIP downloads must restart from the beginning.
- Uploading another file with the same name preserves both files. For example, a second `photo.jpg` becomes `photo (1).jpg`.
- Space checks account for concurrent requests within the server. Local instances sharing the same folder and system temporary directory coordinate writes. Another instance may return a busy response. Other applications can still consume disk space.
- Normal shutdown clears partial files. On startup, writable sessions check for abandoned MyDrop transfer files with matching session locks. Stop all instances before manually removing older temporary files.

## Access controls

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

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Command not found | For a uv install, check `uv tool dir --bin`, run `uv tool update-shell` if needed and restart your shell. |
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

The Python 3.14 jobs upload the tested executable and installer for each platform. Once all six jobs pass, GitHub Actions creates a release with generated notes, `MyDrop-Linux.zip`, `MyDrop-Windows.zip`, `MyDrop-macOS.zip` and `checksums.txt`. Branch pushes and pull requests run checks only.
