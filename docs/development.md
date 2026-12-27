# Developing MyDrop

[MyDrop](../README.md) · [Project layout](#project-layout) · [Builds](#building-mydrop) · [Verification](#verification) · [Releases](#publishing-a-release)

Use Node.js 24.15 or newer in the 24.x series with npm and uv. Run `npm run setup` from the repository root to install dependencies and build the browser client. For an editable command that follows Python changes in this checkout, use `uv tool install --editable .`. Add `--reinstall` when switching from a regular installation.

## Project layout

| Path | Purpose |
| --- | --- |
| [mydrop/cli.py](../mydrop/cli.py) and [mydrop/session.py](../mydrop/session.py) | Commands, local controls and background sessions |
| [mydrop/config.py](../mydrop/config.py) | TOML settings, CLI flags, validation and sharing permissions |
| [mydrop/server.py](../mydrop/server.py) | Server lifecycle, resource limits, folder watching and live events |
| [mydrop/http/](../mydrop/http/) | Routing and common headers in [handler.py](../mydrop/http/handler.py), with separate handlers for pairing, downloads, uploads and clipboard updates |
| [mydrop/storage.py](../mydrop/storage.py) | File visibility, naming, locking, partial uploads and checksum verification |
| [mydrop/desktop.py](../mydrop/desktop.py) | Optional tray integration |
| [frontend/](../frontend/) | TypeScript client. [main.ts](../frontend/main.ts) starts the app, [app.ts](../frontend/app.ts) connects the feature modules and manages live updates |
| [mydrop/web/](../mydrop/web/) | HTML, CSS, generated browser bundle and third-party license shipped with the Python package |
| [tests/server/](../tests/server/), [tests/client/](../tests/client/) and [tests/e2e/](../tests/e2e/) | Python, TypeScript and Playwright tests grouped by feature |
| [scripts/](../scripts/) | Installers, installation checks and the loopback benchmark |
| [packaging/nfpm.yaml](../packaging/nfpm.yaml) | Linux package contents and dependencies |
| [checks.yml](../.github/workflows/checks.yml) | CI for Linux, Windows and macOS |

For a change to shared text, start with [the Python clipboard handler](../mydrop/http/clipboard.py) and [the TypeScript clipboard module](../frontend/clipboard.ts). If the file listing response changes, update [the listing endpoint](../mydrop/http/downloads.py) and [its TypeScript types](../frontend/types.ts) together.

## Building MyDrop

Edit TypeScript in `frontend/` and HTML and CSS in `mydrop/web/`. Run `npm run build` after TypeScript edits and commit the generated `mydrop/web/app.js` with the source changes. CI checks that the bundle is current. Run `uv build --wheel` to package the Python code and browser assets.

Use `npm start` to rebuild and launch the server. Pass options after `--`, for example `npm start -- --approve`. Use `npm run bundle` to build the standalone executable and installer under `release/` on the target operating system. The old `uv run mydrop.py` entry point remains available.

On x86-64 Linux, `npm run package:linux` builds the standalone executable with uv-managed Python 3.14 and produces `release/mydrop.deb` and `release/mydrop.rpm`. The first build uses curl to download nFPM and verifies its SHA-256 digest before extraction. Run `bash scripts/check_linux_packages.sh` with Docker or `CONTAINER_ENGINE=podman bash scripts/check_linux_packages.sh` with Podman to test installation and removal in disposable containers.

## Verification

Run `npm run lint` for the same Ruff and Prettier checks as CI. Use `npm run format` to apply automatic fixes and formatting.

Run `npm test` to check TypeScript, build the client and run both coverage suites. The tests use synthetic files, temporary folders and local sockets.

- `npm run test:client` runs Vitest with jsdom. Statements, branches, functions and lines must each reach 90%. Open `coverage/index.html` for details.
- `npm run test:server` runs Python unittest with coverage.py. The combined statement and branch score must reach 90%. Build the client first when running this alone.
- `npx playwright install --with-deps chromium webkit` prepares supported hosts for `npm run test:browser`. The tests simulate a lost acknowledgement, retry, verify bytes, check live updates and run axe accessibility checks in desktop Chromium, Android emulation and iPhone-sized WebKit.
- `python3 scripts/check_install.py` exercises the installed command in a temporary directory using loopback, pairing, a file upload and clipboard sharing. Stop any existing background instance before running it.
- `uv run --locked python scripts/benchmark.py --workers 4 --mib 16` measures parallel plain HTTP transfers on loopback. Use it to compare server throughput on the same machine.

## Publishing a release

Push a version tag such as `v0.2.0` on the commit you want to release. Use the version in `pyproject.toml`. The workflow accepts tags of the form `vMAJOR.MINOR.PATCH` with numeric components.

The Python 3.14 jobs upload the tested executable and installer for each platform. The Linux job also verifies the tag against the project version and tests the packages on Ubuntu, Debian and Fedora. Once all six jobs pass, GitHub Actions publishes `MyDrop-Linux.zip`, `MyDrop-Windows.zip`, `MyDrop-macOS.zip`, `mydrop.deb`, `mydrop.rpm` and `checksums.txt` with generated release notes. Branch pushes and pull requests run checks only.
