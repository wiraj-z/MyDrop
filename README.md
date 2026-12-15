# MyDrop

Share files directly between a computer and a browser on the same trusted network. Scan a QR code to share clipboard text, upload photos, preview media or download a folder as a ZIP. No phone app or cloud account is required.

**Keep the link private.** By default anyone with it can upload and download files, and HTTP is unencrypted. Use a dedicated folder. Add `--approve` to require a one-time code for each browser. Use a trusted certificate and key for HTTPS.

[Quick start](#quick-start) · [Shared clipboard](#shared-clipboard) · [Transfers](#transfers) · [Access controls](#access-controls) · [Configuration](#configuration) · [Troubleshooting](#troubleshooting) · [Development](#development)

## Quick start

### Using a standalone build

Run `MyDrop` from a terminal on the computer that holds your files. On Windows use `MyDrop.exe`. The executable includes the browser client, creates a `MyDrop` folder in your home directory and accepts the same options as the source version. See [Development](#development) to build one for your platform.

### Running from source

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Node.js with npm](https://nodejs.org/en/download). Use Python 3.13 or 3.14 and Node.js 24.15 or newer in the 24.x series. If necessary, install Python with `uv python install 3.14`.

From the repository root, run the setup command once per checkout. It installs locked dependencies and builds the TypeScript client.

```sh
npm run setup
```

Start a session with browser approval enabled.

```sh
uv run mydrop.py --approve
```

1. Connect your phone and computer to the same trusted network.
2. Scan the terminal QR code or open the full URL, including the trailing slash.
3. Match the request ID on the phone with the ID printed in the terminal. Enter the corresponding one-time code on the phone. With default settings it expires after 30 seconds.
4. Keep the terminal open. It prints the folder where files are stored. From source, this defaults to `shared/` beside `mydrop.py`.
5. Press **Ctrl+C** to stop accepting requests. MyDrop waits for active requests to finish and removes unfinished uploads. Completed files stay on disk.

To launch without pairing, run `uv run mydrop.py`. Each launch creates a fresh link and may select a different port.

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

Only regular files in the shared folder are listed by default. Dot-prefixed names, Windows hidden files, symbolic links and junctions are excluded. **Enabling `--folders` also shares existing subfolders** and permits nested uploads. The top-level `_app/` directory is reserved for application routes. Git ignores the default `shared/` folder. Add any custom folder inside the repository to `.gitignore` yourself.

For an upload-only inbox, combine approval with receive mode. Visitors cannot list or download the folder contents.

```sh
uv run mydrop.py --approve --mode receive --folder "./Inbox"
```

For HTTPS, supply a PEM certificate chain trusted by your devices and its private key. Store both outside the shared folder. The certificate must cover the address in the URL. Pairing controls access but does not encrypt HTTP.

```sh
uv run mydrop.py --approve --cert ./cert.pem --key ./key.pem
```

### Desktop controls

From source, run the optional tray integration with the desktop dependencies.

```sh
uv run --extra desktop mydrop.py --tray --approve
```

The tray menu opens MyDrop or the shared folder, lists IP addresses of browsers with active event streams, and stops sharing. Upload notifications depend on native tray support. Background tabs and browsers using fallback polling may be absent from the list. Keep the terminal accessible for QR codes and approval requests.

## Configuration

Run `uv run mydrop.py --help` for the current options.

| Option | Default | Purpose |
| --- | --- | --- |
| `--folder PATH` | `shared/` from source | Create or share a directory. Relative paths start at the current working directory. |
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
uv run mydrop.py --max-bytes 100000000 --reserve-bytes 1000000000
```

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Phone cannot connect | Check the Wi-Fi network, guest isolation, VPN, local firewall and address. Restart with `--host` followed by the computer’s Wi-Fi IPv4 address. |
| QR code is unreadable | Type the full terminal URL into the browser. Use the latest link after every restart. |
| Approval fails | Reopen the original link to request a fresh code. Check the matching ID and allow cookies. |
| Server is busy | Wait for other transfers to finish, then retry. Check whether another instance is writing to this folder. |
| Client is missing or stale | Run `npm run setup` from the repository root, restart and reload the page. |
| Low disk space | Check free space, the per-file cap and the reserve setting. Retry after freeing space. |
| Transfer times out | Check connectivity. Increase `--timeout` if the network regularly pauses. |
| Tray unavailable | Use the desktop extra in a graphical session or omit `--tray` for terminal operation. |

## Development

The Python HTTP server serves a TypeScript client bundled with esbuild. Edit the source files under `static/`. Generated files under `dist/` are ignored by Git.

| Path | Purpose |
| --- | --- |
| [mydrop.py](mydrop.py) | Session lifecycle, HTTP endpoints, approval and live events |
| [dropconfig.py](dropconfig.py) | CLI options and validation |
| [storage.py](storage.py) | File paths, upload state, locking, checksum verification and byte ranges |
| [desktop.py](desktop.py) | Optional tray integration |
| [static/app.ts](static/app.ts) and [static/transfer.ts](static/transfer.ts) | Browser interface, queue and transfer protocol |
| [test_mydrop.py](test_mydrop.py), [tests/](tests/) and [e2e/](e2e/) | Server, client and browser tests |
| [checks.yml](.github/workflows/checks.yml) | CI for Linux, Windows and macOS |

Use `npm start` to rebuild and launch the server. Pass options after `--`, for example `npm start -- --approve`. Use `npm run bundle` to build the standalone executable under `release/` on the target operating system.

### Verification

After setup, run `npm test` to check TypeScript, build the client and run both coverage suites. The tests use synthetic files, temporary folders and local sockets.

- `npm run test:client` runs Vitest with jsdom. Statements, branches, functions and lines must each reach 90%. Open `coverage/index.html` for details.
- `npm run test:server` runs Python unittest with coverage.py. The combined statement and branch score must reach 90%. Build the client first when running this alone.
- `npx playwright install --with-deps chromium webkit` prepares supported hosts for `npm run test:browser`. The tests simulate a lost acknowledgement, retry, verify bytes, check live updates and run axe accessibility checks in desktop Chromium, Android emulation and iPhone-sized WebKit.
- `uv run benchmark.py --workers 4 --mib 16` measures parallel plain HTTP transfers on loopback. It does not measure Wi-Fi speed or browser hashing overhead.
