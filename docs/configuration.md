# Configuring MyDrop

[MyDrop](../README.md) · [Command-line options](#command-line-options) · [HTTPS](#https) · [Session state](#session-state)

## Save your settings

Create a starter file once. MyDrop prints its location and leaves any existing file untouched.

```sh
mydrop config --init
```

You can check the file location, state directory and current settings at any time.

```sh
mydrop config
```

On Linux the file usually lives at `~/.config/mydrop/config.toml`. Restart the session after editing it.

Command-line options take precedence over the TOML file. Missing values use the built-in defaults. Relative paths in the file start at the configuration directory. Paths on the command line start in your current directory.

For example, replace the file contents with this configuration to require browser approval and use an inbox folder.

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

The starter file lists most settings under their section names. To set an upload limit or a free space reserve, add `max_bytes` or `reserve_bytes` under `[sharing]`. The separate `max_bytes` under `[clipboard]` limits text only. For HTTPS, add `cert` and `key` under `[server]`.

## Command-line options

The flags `--no-approve`, `--no-folders`, `--no-verbose` and `--no-tray` turn off saved options for one launch. The built-in help lists all startup options.

```sh
mydrop --help
```

| Option | Default | Purpose |
| --- | --- | --- |
| `--folder PATH` | `~/MyDrop/shared` | Create or share a directory. Relative paths start at the current working directory. |
| `--host ADDRESS` | `auto` | Select the LAN address. Use `127.0.0.1` for local testing or explicitly select `0.0.0.0` for all IPv4 interfaces. |
| `--port PORT` | `0` | Pick an available port or request a specific port from 1 to 65535. |
| `--mode MODE` | `both` | From the host’s perspective, `send` allows downloads only and `receive` allows uploads only. |
| `--approve` | Off | Require a one-time code and issue a browser session cookie. |
| `--cert PATH`, `--key PATH` | Unset | Enable HTTPS. Both files are required. |
| `--expire SECONDS` | `1800` | Idle session lifetime. Zero disables expiry. |
| `--timeout SECONDS` | `30` | Idle connection timeout and pairing code lifetime. |
| `--refresh SECONDS` | `5` | Interval between checks when live updates are unavailable. Zero disables live updates and periodic checks. |
| `--connections N` | `32` | Limit simultaneous connections, including live update streams. |
| `--uploads N` | `4` | Limit simultaneous uploads. The connection limit can lower this further. |
| `--text-bytes N` | `65536` | Maximum UTF-8 text size for the shared clipboard. Zero disables it. |
| `--chunk-bytes N` | `4194304` | Set the browser upload chunk size, in bytes. |
| `--max-bytes N` | No fixed cap | Limit each upload. Available storage still applies. |
| `--reserve-bytes N` | `0` | Leave this many bytes free on the destination volume for uploads and on the temporary volume when preparing ZIPs. |
| `--folders` | Off | Enable recursive sharing and folder selection. |
| `--tray` | Off | Show native desktop controls and supported notifications. |
| `--verbose` | Off | Print peer addresses, request methods and status codes without logging request URLs. |

To limit each upload to 100 MB and leave 1 GB free, set both limits in bytes.

```sh
mydrop --max-bytes 100000000 --reserve-bytes 1000000000
```

## HTTPS

Use a PEM certificate chain trusted by your devices and its private key. Store both outside the shared folder. The certificate must cover the address in the session URL. The example assumes the files are named `cert.pem` and `key.pem` in your current directory. Replace those paths with your own if needed.

```sh
mydrop --approve --cert ./cert.pem --key ./key.pem
```

## Session state

The [configuration command](#save-your-settings) prints the state directory. This directory contains private credentials for local session controls. On Linux it defaults to `~/.local/state/mydrop/`. Look in `logs/mydrop.log` there for background startup errors. Keep this directory private.

One background session can run alongside foreground sessions. With multiple sessions, use `--pid` with `qr`, `open`, `devices` or `stop`. Find the process ID (PID) first.

```sh
mydrop status
```

To display the QR code for one session, replace `1234` with its PID.

```sh
mydrop qr --pid 1234
```

To stop that session, use the same PID.

```sh
mydrop stop --pid 1234
```

See [background sharing](usage.md#keep-sharing-in-the-background) for startup and approval commands.

## Session access

Automatic selection uses one IPv4 address chosen by the operating system. Verify it before sharing, especially with VPNs. Use `--host 127.0.0.1` for local tests. Binding to `0.0.0.0` listens on every IPv4 interface even though the QR code advertises one address.

The link remains reusable until expiry or shutdown. With `--approve`, each code is tied to one browser request and one attempt. The cookie is scoped to the session path, HttpOnly and SameSite Strict. HTTPS adds Secure. Approval alone leaves HTTP traffic readable on the network.
