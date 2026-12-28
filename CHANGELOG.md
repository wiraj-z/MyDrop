# Changelog

Notable changes to MyDrop are recorded here using [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Release dates use UTC.

## [Unreleased]

### 0.1.1 candidate

- Validate the requested ZIP contents before sending a download. Report changed files, read failures and low temporary space. Avoid rejecting unchanged files on Windows when timestamps differ between file paths and open handles.
- Drain active requests before reporting shutdown. Reclaim abandoned partial uploads, bound retry records and avoid exposing temporary empty destinations.
- Distinguish an unconfirmed save from a rejected transfer. Stop stale controls after expiry while preserving local text drafts.
- Explain network exposure at startup and handle configuration and control errors consistently.
- Generate third-party notices for standalone builds, including LGPL contributor credits and image library acknowledgments. Check the Python build against the license inventory before packaging.
- Verify the standalone ZIP checksum, installer, architecture and package contents on each platform in CI.
- Provide a matching source ZIP with the tray libraries, [rebuild instructions](REBUILDING.md) and checks for modified library builds.

See the [draft release notes](docs/releases/v0.1.1.md).

## [0.1.0] - 2026-12-27

First public release.

### Added

- Local file sharing through a browser, with a QR code and a private session link.
- File and folder uploads with progress, checksum verification, retry and protection against overwriting existing files.
- Live file lists, search, sorting, media previews and ZIP downloads.
- A shared text clipboard for two-way sessions.
- Upload-only and download-only modes, optional browser approval, idle expiry and HTTPS support.
- Command-line session controls, background sharing, optional desktop tray controls and TOML settings.
- Standalone downloads for Windows, macOS and Linux, x86-64 DEB and RPM packages, and SHA-256 checksums.

[Unreleased]: https://github.com/wiraj-z/MyDrop/compare/v0.1.0...main
[0.1.0]: https://github.com/wiraj-z/MyDrop/releases/tag/v0.1.0
