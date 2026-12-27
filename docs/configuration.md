# Configuring MyDrop

[MyDrop](../README.md) · [Command-line options](#command-line-options) · [HTTPS](#https) · [Session state](#session-state)

Run `mydrop config --init` once to create a starter file. Use `mydrop config` to see its location and your current settings. On Linux the file usually lives at `~/.config/mydrop/config.toml`. Restart the session after editing it.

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

## Command-line options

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

## HTTPS

Use a PEM certificate chain trusted by your devices and its private key. Store both outside the shared folder. The certificate must cover the address in the session URL.

```sh
mydrop --approve --cert ./cert.pem --key ./key.pem
```

## Session state

`mydrop config` shows the state directory. It contains private information used to control running sessions. On Linux it defaults to `~/.local/state/mydrop/`. Check `logs/mydrop.log` inside it for background startup errors.

One background session can run alongside foreground sessions. Use `mydrop status` to find a process ID, then select a session with `mydrop qr --pid 1234` or `mydrop stop --pid 1234`. Tray controls require a foreground session. If you enabled the tray in your configuration, add `--no-tray` to a background launch.
