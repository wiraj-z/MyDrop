# MyDrop

Move files between your computer and phone over the same Wi-Fi network. Start MyDrop on your computer, scan the QR code, and use your phone’s browser to upload or download files. Transfers go directly to your computer. No phone app or cloud account is required.

**Use MyDrop only on a trusted network.** The session link grants access to every shared file and allows uploads. MyDrop uses unencrypted HTTP. Keep the link and QR code private.

[Quick start](#quick-start) · [Transfer files](#transfer-files) · [Configuration](#configuration) · [Troubleshooting](#troubleshooting) · [Development](#development)

## Quick start

On the computer that will hold the files, install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Node.js with npm](https://nodejs.org/en/download). MyDrop requires Python 3.14 or later, which uv can install. Node.js 24.15 or later in the 24.x series is recommended for the build and tests.

From the repository root, install the frontend dependencies and build the TypeScript client.

```sh
npm ci
npm run build
```

Start MyDrop. The first run uses uv to set up the Python environment and install the locked dependencies.

```sh
uv run mydrop.py
```

1. Connect your phone and computer to the same trusted network.
2. Scan the QR code printed in the terminal, or enter the **full URL** on your phone, including the session key and trailing slash.
3. Keep the terminal open while transferring files. It shows the folder where uploads are saved.
4. Press **Ctrl+C** to stop sharing. Saved files stay on disk.

For later sessions, run just `uv run mydrop.py`. Each start creates a new link and may select a different port. Scan the new code after restarting.

## Transfer files

| Direction | What to do |
| --- | --- |
| Phone → computer | Tap **Choose files** and select one or more files. Find the completed uploads in `shared/` beside `mydrop.py` by default. |
| Computer → phone | Copy files into the shared folder. On your phone, tap a filename under **Shared files** to download it. |
| Browser → computer | Open the session link on another computer and drag files onto **Drop files here**. |

The list shows the newest modified files first, along with sizes and timestamps. It refreshes every five seconds while the page is visible. Use the refresh button for an immediate update.

Uploads run one at a time in each browser tab. The page shows progress, estimated speed and time remaining when available. If one file fails, the queue continues. Choose **Retry** to send that file again from the beginning or **Dismiss** to remove the failed entry.

### What gets shared

- MyDrop creates the shared folder if it is missing. Use a dedicated folder. All regular files directly inside it are shared, including hidden files. Subfolders, symbolic links and names beginning with `.upload-` are excluded.
- Existing files are preserved. A second `photo.jpg` becomes `photo (1).jpg`. Move a file out of the folder to stop sharing it.
- Stopping the server ends access through that session. The next session shares the same folder contents unless you choose a different folder.
- Git ignores the default `shared/` folder. If you select a custom folder inside the repository, add it to `.gitignore` before committing.

## Configuration

Run `uv run mydrop.py --help` to see the available options. You can combine them on the command line.

| Option | Default | Behavior |
| --- | --- | --- |
| `--folder PATH` | `shared/` beside the script | Select a folder to share. Relative paths start from the current working directory. |
| `--host ADDRESS` | `0.0.0.0` | Listen on all IPv4 interfaces by default. Specify your Wi-Fi address to bind only to that interface. |
| `--port PORT` | `0` | Let the OS choose an available port, or request a port from 1 to 65535. |
| `--timeout SECONDS` | `30` | Set a positive idle timeout for socket operations. Long transfers can continue while data is moving. |
| `--refresh SECONDS` | `5` | Set the file list polling interval. Use `0` to disable periodic refreshes. |
| `--max-bytes BYTES` | No fixed limit | Set a maximum size per uploaded file. Available disk space still applies. |
| `--reserve-bytes BYTES` | `0` | Leave this much space free when deciding whether to accept an upload. |

To share a different folder on a fixed port, substitute your folder path and preferred port.

```sh
uv run mydrop.py --folder "./Phone transfers" --port 8080
```

To limit each upload to 100 MB and leave 1 GB of free space, use decimal byte counts.

```sh
uv run mydrop.py --max-bytes 100000000 --reserve-bytes 1000000000
```

To test on the computer alone, bind to loopback. Phones cannot reach this address.

```sh
uv run mydrop.py --host 127.0.0.1
```

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| The phone cannot open the page | Verify that the server is running and both devices can communicate on the same network. Guest Wi-Fi may isolate devices. Check whether the computer’s firewall allows the selected port on the trusted network. |
| The QR code shows the wrong address | Restart with `--host` followed by your computer’s Wi-Fi IPv4 address. Use the new link. |
| The terminal cannot display the QR code | Type the complete URL printed below the code into the browser. |
| The link returns 404 after a restart | Open the latest session URL. Old keys expire when the server stops. |
| The requested port is in use | Omit `--port` to select a free port automatically. |
| The client is missing or outdated | Run `npm ci` and `npm run build` from the repository root, then restart MyDrop and reload the page. |
| An upload is too large or storage is low | Check `--max-bytes`, `--reserve-bytes` and free space on the receiving computer. Retry after making space. |
| A transfer times out | Check Wi-Fi connectivity. Increase `--timeout` if transfers frequently pause for longer than the configured interval. |

Each server accounts for its own concurrent uploads when checking free space. Other applications and server instances can still consume disk space.

Interrupted requests normally clean up their temporary files. A forced shutdown can leave hidden `.upload-*.tmp` files. Stop all MyDrop instances using the folder before inspecting and removing abandoned temporary files.

## Development

The Python standard library handles HTTP requests and file transfers. The `qrcode` package renders the terminal code. The browser client is written in TypeScript and uses standard browser APIs.

| Path | Purpose |
| --- | --- |
| [mydrop.py](mydrop.py) | Command-line options, session URLs, file listing, uploads and downloads |
| [static/](static/) | HTML, CSS and TypeScript sources |
| `dist/app.js` | Generated browser script, ignored by Git |
| [test_mydrop.py](test_mydrop.py) | Python startup and HTTP integration tests |
| [tests/app.test.ts](tests/app.test.ts) | Browser client tests with Vitest and jsdom |
| [pyproject.toml](pyproject.toml) and [uv.lock](uv.lock) | Python dependencies and coverage settings |
| [package.json](package.json) and [package-lock.json](package-lock.json) | npm scripts and locked dependencies |

After editing [static/app.ts](static/app.ts), run `npm run build` and reload the page. HTML and CSS are served directly from `static/`. Restart the server after Python changes.

### Tests and coverage

After `npm ci`, run the full check from the repository root.

```sh
npm test
```

This type-checks the client and tests, builds the browser script, then runs both test suites. The command fails if a test fails or either suite misses its **90% coverage minimum**.

| Command | Scope |
| --- | --- |
| `npm run check` | Type-check the application and tests without emitting files. |
| `npm run test:client` | Run Vitest against the page markup with simulated network responses. Statements, branches, functions and lines must each reach 90%. Open `coverage/index.html` for the detailed report. |
| `npm run test:server` | Run Python unittest with coverage.py. The combined statement and branch score must reach 90%. Build the client first when running this suite alone. |

Server integration tests use temporary folders and local loopback sockets. They do not use the files in your shared folder.
