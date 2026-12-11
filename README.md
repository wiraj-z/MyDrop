# MyDrop

Transfer files between a computer and a phone on the same trusted Wi-Fi network. The Python server prints a QR code and a fresh link each time it starts.

## Start

Use Python 3.14 or later with uv, plus Node.js and npm for the TypeScript build. From the repository root, run the following once per checkout.

```sh
npm ci
npm run build
```

Start a session with the following command.

```sh
uv run mydrop.py
```

Scan the QR code on the other device. Choose or drop files to upload. Tap a shared file to download it. A failed upload stays in the queue for retry or dismissal while other transfers continue. Existing filenames get a numbered suffix. Press Ctrl+C in the terminal to end the session.

**Use only on a trusted network.** The link grants read and upload access over plain HTTP. Anyone who obtains it can see shared files and add new ones. Use a dedicated folder. Hidden regular files in that folder are also shared, apart from reserved upload names.

## Configuration

Run `uv run mydrop.py --help` to see all defaults. By default the server listens on all IPv4 interfaces, chooses a free port, and shares the project's ignored `shared/` directory.

| Option | Effect |
| --- | --- |
| `--host` | Bind to a specific address. Use your Wi-Fi address if the QR code points to another interface. |
| `--port` | Request a specific TCP port. Zero selects an available port. |
| `--folder` | Share a dedicated directory. Paths relative to the working directory are supported. |
| `--timeout` | Close idle sockets after this many seconds. |
| `--max-bytes` | Limit each file. Without this option, the available disk space determines the limit. |
| `--reserve-bytes` | Leave this many bytes free when accepting uploads. Defaults to zero. |
| `--refresh` | Set the file list polling interval in seconds. Zero disables periodic updates. |

For example, this session limits individual files to 100 MB and reserves 1 GB of disk space.

```sh
uv run mydrop.py --max-bytes 100000000 --reserve-bytes 1000000000
```

Each server accounts for its own concurrent uploads. Other processes can still consume disk space. Failed and interrupted requests clean up their own temporary files. A forced process exit may leave hidden `.upload-*.tmp` files. After stopping all servers using that folder, inspect and remove any abandoned partial transfers. Startup never deletes files belonging to another instance.

## Development

Edit `static/app.ts` and rebuild after changes. The generated browser script in `dist/` is ignored by Git. HTML and CSS are served directly from `static/`.

```sh
npm run check
npm run build
uv run python -m unittest -v
```

The integration tests use temporary folders and loopback sockets.
