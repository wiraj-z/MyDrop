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

Choose a guide for your **computer**. Each download includes Python. Your phone only needs a browser.

| Computer | Step-by-step guide | Direct download |
| --- | --- | --- |
| Windows (x64) | [Install on Windows](docs/install/windows.md) | [MyDrop-Windows.zip][windows] |
| Mac with Apple silicon | [Install on macOS](docs/install/macos.md) | [MyDrop-macOS.zip][macos] |
| Ubuntu 24.04 or Debian 13 (x86-64) | [Install on Ubuntu or Debian](docs/install/linux.md) | [mydrop.deb][deb] |
| Fedora 44 (x86-64) | [Install on Fedora](docs/install/linux.md) | [mydrop.rpm][rpm] |
| Other Linux (x86-64) | [Use the Linux ZIP](docs/install/linux.md#standalone-linux) | [MyDrop-Linux.zip][linux] |

[Check your download](docs/getting-started.md#verify-a-download) · [Install from source](docs/getting-started.md#from-source) (Intel Mac, ARM Linux or other systems)

> [!IMPORTANT]
> Still using **v0.1.0**? [Update MyDrop](docs/getting-started.md#update-or-remove-mydrop) or download and check each file separately. **Download all (ZIP)** can leave files out in that version.

## Quick start

Already see a QR code? [Connect your phone](#connect-your-phone). Otherwise, open **PowerShell** on Windows or **Terminal** on macOS or Linux after installation. Paste this command and press **Enter**.

```sh
mydrop --approve
```

Leave the window open. You should see a QR code, a link and the folder where MyDrop saves files.

### Connect your phone

Make sure your computer and phone are on the same trusted network, such as your home Wi-Fi.

1. Scan the QR code with your phone's camera and tap the link. You can also type the full link into your phone's browser.
2. On **Pair with MyDrop**, find the six characters after **request**. On your computer, look for the same characters in parentheses on a line starting with `Pair`.
3. Type the eight characters after `with code` into **One-time code** on your phone. Tap **Connect** within 30 seconds. If the code expires or you mistype it, scan again for a new one.
4. Tap **Choose files** and select a photo. On your computer, open the folder shown after **Files are kept in** and check that the photo arrived.
5. To send a file back, put it in that folder and tap its name under **Shared files** on your phone.

Press **Ctrl+C** on your computer to stop sharing. Saved files stay on your computer. [Having trouble connecting?](docs/troubleshooting.md#my-phone-cant-connect)

> [!IMPORTANT]
> Keep the QR code and link private. Both work until the session ends or expires. With `--approve`, each code works once and the browser stays approved for the session. By default, running `mydrop` alone lets anyone on the network with the link join. Transfers are unencrypted unless you [set up HTTPS](docs/configuration.md#https).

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
