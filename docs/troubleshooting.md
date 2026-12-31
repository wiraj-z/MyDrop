# Troubleshooting

## The terminal can't find MyDrop

Close the terminal, open a new one and try `mydrop --version`. If you see a version number, you're ready to [start sharing](../README.md#quick-start).

If you skipped installation, start MyDrop from the extracted folder using the instructions for [Windows](install/windows.md#run-without-installing), [macOS](install/macos.md#run-without-installing) or [Linux](install/linux.md#standalone-linux).

For an installed ZIP, your terminal needs the installation folder in its list of places to look for commands (`PATH`).

- **Windows** — Check that `%LOCALAPPDATA%\Programs\MyDrop` contains `mydrop.exe`. If it does, try the [full path in PowerShell](install/windows.md#3-start-sharing). If the file is missing, [run the installer](install/windows.md#2-open-powershell-and-install).
- **macOS or Linux** — Run `echo "$SHELL"` to see which shell you use. For the default installation folder, run **one** of the following commands once. If you set `XDG_BIN_HOME`, replace `$HOME/.local/bin` with the folder printed by the installer.

**Bash** (common on Linux)

```sh
printf '\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "$HOME/.bashrc"
```

**Zsh** (the default on recent Macs)

```sh
printf '\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "$HOME/.zshrc"
```

Open a new terminal and try `mydrop --version` again.

If you installed with uv, run this once and restart your shell.

```sh
uv tool update-shell
```

If the ZIP installer says an installation already exists, follow the [update instructions](getting-started.md#update-or-remove-mydrop).

## My phone can't connect

1. Check that both devices are on the same local network. Guest Wi-Fi can prevent devices from reaching each other. Check whether a VPN or firewall is blocking local connections.
2. Open the full address from the terminal, including the final slash. A link from an earlier session won't work.
3. If MyDrop shows `127.0.0.1`, only the computer itself can connect. If it chose the wrong network, stop the session and start again with the computer's Wi-Fi IPv4 address. Replace `192.168.1.20` with that address.

```sh
mydrop --host 192.168.1.20 --approve
```

## The pairing code failed or the session expired

- **Invalid or expired code** — Open the original link again and match the new request ID. Each attempt uses up the code. Allow browser cookies. For a [background session](usage.md#keep-sharing-in-the-background), check the pending codes again.
- **Expired** — Stop the session and start a new one. Scan the new QR code. A live file list alone doesn't keep the session active.

## An upload failed

Keep the tab open so you can choose **Retry** after fixing the cause.

| Message | What to try |
| --- | --- |
| Save unconfirmed | Retry from this tab. A missing final reply can mean the file was saved. Verify the receiver before sending a new copy. |
| Upload no longer matches | Check whether the file was saved. A partial may have expired. Select it again only if needed. |
| Connection interrupted or request refused | Check connectivity, the file size limit, disk reserve and free space. Some browsers lose the specific rejection during a large transfer. |
| Transfer timed out | Reconnect to the network and retry in the same session. |
| Receiver busy | Wait for other uploads to finish and try again. At the [session record limit](usage.md#send-and-find-files), restart after checking saved files. |
| Insufficient space on the receiving device | Free space on the computer and check the configured disk reserve. |
| Exceeds the … limit / File too large | Check the [per-file limit](configuration.md#command-line-options). Changing it requires a new session and a fresh upload. |
| Invalid filename or expired link | Use a simple name without a leading dot, colon or slash. Check that the link is current. |
| Checksum mismatch | Retry the upload. MyDrop discards the chunk that failed verification. |

## A control is missing

Check the [sharing mode](usage.md#choose-what-visitors-can-do). Send mode hides uploads and receive mode hides the file list. Both hide the clipboard. Folder selection also needs [folder sharing](usage.md#share-another-folder) and a browser that supports it.

If **Copy** selects the text, use your device's copy command. Browsers can restrict clipboard access on HTTP pages.

## A background session won't start

Check for an existing background session, including an expired one.

```sh
mydrop status
```

Only one can run at a time. [Stop the matching session](configuration.md#session-state) before starting another. If the tray is enabled in your settings, turn it off for the background session. For startup errors, check the [session log](configuration.md#session-state).

Still stuck? [Report a bug](https://github.com/wiraj-z/MyDrop/issues/new/choose) with the error message. Remove private paths, addresses, session links, codes and QR images first.
