<h1 align="center">
  <img src="docs/mydrop-banner.png" alt="MyDrop" width="100%">
</h1>

<p align="center">
  <strong>Share files and text between your computer and phone over your local network.</strong>
</p>

<p align="center">
  <a href="https://github.com/wiraj-z/MyDrop/releases/latest"><img src="https://img.shields.io/github/v/release/wiraj-z/MyDrop?color=5845da" alt="Latest release"></a>
  <a href="https://github.com/wiraj-z/MyDrop/actions/workflows/checks.yml"><img src="https://github.com/wiraj-z/MyDrop/actions/workflows/checks.yml/badge.svg?branch=main" alt="MyDrop checks on main"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-087455" alt="MIT license"></a>
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="docs/README.md">Documentation</a> ·
  <a href="CONTRIBUTING.md">Contribute</a>
</p>

Run MyDrop on your computer and scan the QR code with your phone. Your browser opens a shared folder where you can send a photo, pick up a document or copy a link. Transfers go directly between devices. There's no phone app to install or cloud account to create.

<p align="center">
  <img src="docs/assets/mydrop-screenshot.png" width="480" alt="MyDrop in a browser with the file picker, a searchable list of two shared files and a Preview button for an image">
</p>

## What you can do

- **Send files either way.** Drop files onto the page or choose them on your phone. Retry in the same tab and session before partial uploads expire.
- **Find what you need.** Search and sort files, preview photos and videos, or download the whole collection as a ZIP.
- **Share text.** Send a link or a short note and copy it on another device.
- **Choose who can join.** Require a one-time code, allow only uploads or downloads, or enable HTTPS with your own certificate.

## Install

Install MyDrop on your **computer**. The downloads below include Python and point to the [latest published release](https://github.com/wiraj-z/MyDrop/releases/latest). This guide describes the [v0.1.1 candidate](docs/releases/v0.1.1.md).

> [!IMPORTANT]
> On **v0.1.0**, download shared files individually and verify them. **Download all (ZIP)** in the browser can omit files.

| Computer | Download | Instructions |
| --- | --- | --- |
| Windows x64 | [MyDrop-Windows.zip][windows] | [PowerShell](docs/getting-started.md#windows) |
| macOS Apple silicon (arm64) | [MyDrop-macOS.zip][macos] | [Terminal](docs/getting-started.md#macos) |
| Ubuntu 24.04 or Debian 13 | [mydrop.deb][deb] | [APT](docs/getting-started.md#ubuntu-or-debian) |
| Fedora 44 | [mydrop.rpm][rpm] | [DNF](docs/getting-started.md#fedora) |
| Standalone Linux | [MyDrop-Linux.zip][linux] | [Shell installer](docs/getting-started.md#standalone-linux) |

Linux downloads target x86-64. The [installation guide](docs/getting-started.md) also covers verifying a download, running once and installing from source.

## Quick start

Connect both devices to the same trusted local network. Open a new terminal on the computer and start a session with browser approval.

```sh
mydrop --approve
```

### Connect your phone

1. Scan the QR code with your phone and open the link in your browser.
2. Match the request ID on your phone to the one in the terminal. Enter the matching code on your phone. The default time limit is 30 seconds.
3. Tap **Choose files** and select a photo. Look for it in the folder printed in the terminal.
4. To send a file back, put it in that folder and tap its name under **Shared files** on your phone.

Press **Ctrl+C** in the terminal to stop sharing. Completed files stay on your computer.

> [!IMPORTANT]
> Keep the QR code and link private. Both are reusable. With `--approve`, each code works for one attempt and the browser receives a session cookie. With default settings, anyone who can reach the server and has the link can transfer files and share text. HTTP traffic is unencrypted unless you [set up HTTPS](docs/configuration.md#https).

## Documentation

- [Using MyDrop](docs/usage.md) covers folders, text, sharing modes and background sessions.
- [Configuration](docs/configuration.md) lists settings, defaults and command-line options.
- [Troubleshooting](docs/troubleshooting.md) helps with connection problems and failed transfers.
- [Documentation index](docs/README.md) links to all guides, including architecture and development.

## Contributing

Found a bug or have an idea? [Open an issue](https://github.com/wiraj-z/MyDrop/issues/new/choose) or read the [contribution guide](CONTRIBUTING.md). Small fixes to the docs are welcome.

Please [report security issues privately](SECURITY.md).

## License

MyDrop is available under the [MIT License](LICENSE). Bundled dependencies have their own licenses.

[windows]: https://github.com/wiraj-z/MyDrop/releases/latest/download/MyDrop-Windows.zip
[macos]: https://github.com/wiraj-z/MyDrop/releases/latest/download/MyDrop-macOS.zip
[deb]: https://github.com/wiraj-z/MyDrop/releases/latest/download/mydrop.deb
[rpm]: https://github.com/wiraj-z/MyDrop/releases/latest/download/mydrop.rpm
[linux]: https://github.com/wiraj-z/MyDrop/releases/latest/download/MyDrop-Linux.zip
