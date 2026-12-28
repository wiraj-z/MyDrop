# Developing MyDrop

[How it works](architecture.md) · [Contributing](../CONTRIBUTING.md) · [Tests](#run-the-checks) · [Packaging](#build-packages)

## Set up a checkout

Use Git, [uv](https://docs.astral.sh/uv/getting-started/installation/), Python 3.13 or 3.14, and Node.js 24.15 or newer in the 24.x series with npm. CI tests both Python versions on Linux, Windows and macOS.

If you don't have a checkout yet, clone the repository. For a pull request, use your fork's clone URL instead.

```sh
git clone https://github.com/wiraj-z/MyDrop.git
cd MyDrop
```

Run the remaining commands from the repository root. Setup installs JavaScript dependencies, builds the browser client and creates a Python environment using the lockfile.

```sh
npm run setup
```

To try a change locally, start a session that only this computer can reach.

```sh
npm start -- --host 127.0.0.1 --folder ./shared
```

Open the printed link in a browser. Use sample files in `shared/`, which Git ignores. Press **Ctrl+C** to stop. If only Python changed, skip the browser build and start the server directly.

```sh
uv run --locked mydrop.py --host 127.0.0.1 --folder ./shared
```

An editable installation lets you run the command from anywhere and still pick up Python changes in this checkout. If you already installed MyDrop with uv, add `--reinstall` to replace that installation.

```sh
uv tool install --editable .
```

## Where to make changes

| Area | Files |
| --- | --- |
| Commands, settings and desktop controls | [cli.py](../mydrop/cli.py), [config.py](../mydrop/config.py), [session.py](../mydrop/session.py), [desktop.py](../mydrop/desktop.py) |
| Server, requests and file handling | [server.py](../mydrop/server.py), [http/](../mydrop/http/), [storage.py](../mydrop/storage.py) |
| Browser behavior | [TypeScript source](../frontend/) and [response types](../frontend/types.ts) |
| Page layout and styles | [index.html](../mydrop/web/index.html) and [style.css](../mydrop/web/style.css) |
| Tests | [Server](../tests/server/), [client](../tests/client/) and [browser](../tests/e2e/) |
| Installers and packages | [scripts/](../scripts/) and [nfpm.yaml](../packaging/nfpm.yaml) |

For example, a change to shared text might involve both the [Python handler](../mydrop/http/clipboard.py) and the [browser controls](../frontend/clipboard.ts).

After editing TypeScript, rebuild and commit the generated `mydrop/web/app.js` with your changes. CI checks that this file matches the source.

```sh
npm run build
```

## Run the checks

Run lint, formatting checks, TypeScript checks, the browser client build and both unit test suites.

```sh
npm run lint
npm test
```

To apply Ruff and Prettier fixes, run the formatter and review its changes.

```sh
npm run format
```

For a quicker check while editing, choose one suite.

**Client** — Vitest uses jsdom and requires 90% coverage for statements, branches, functions and lines. Open `coverage/index.html` for details.

```sh
npm run test:client
```

**Server** — Python unittest uses temporary folders and local sockets. The combined statement and branch coverage threshold is 90%.

```sh
npm run build
npm run test:server
```

### Browser tests

On a supported Linux host, the first command installs Playwright browsers and system dependencies. It may ask for administrator privileges. CI runs these tests on Ubuntu with Python 3.14.

```sh
npx playwright install --with-deps chromium webkit
npm run test:browser
```

The tests cover upload retries after a lost response, file contents, live updates, text sharing and accessibility. They use desktop Chromium, Android emulation and an iPhone-sized WebKit browser.

### Installation check

With the installed MyDrop command on your `PATH`, stop any background session first. This check runs outside the checkout and exercises pairing, file transfers, clipboard sharing and shutdown.

```sh
uv run --locked python scripts/check_install.py
```

### Optional transfer benchmark

This measures plain HTTP transfers on the same computer. Use it to compare changes locally. This test bypasses Wi-Fi.

```sh
uv run --locked python scripts/benchmark.py --workers 4 --mib 16
```

## Build packages

**Python wheel** — Rebuild the browser client before packaging.

```sh
npm run build
uv build --wheel
```

**Standalone executable** — Run on the target operating system. PyInstaller builds the executable with managed CPython 3.14.7 build 20260901. The staging script adds the installer and generated notices to `release/`. Review the [license inventory](../packaging/licenses/README.md) before distributing a build.

```sh
npm run bundle
```

**Linux packages** — On x86-64 Linux, this builds the standalone executable using uv-managed Python 3.14, then produces `release/mydrop.deb` and `release/mydrop.rpm`. The packaging script downloads nFPM with curl and checks its SHA-256 digest before use.

```sh
npm run package:linux
```

Test the packages in disposable containers with **Docker**.

```sh
bash scripts/check_linux_packages.sh
```

Or use **Podman**.

```sh
CONTAINER_ENGINE=podman bash scripts/check_linux_packages.sh
```

### Verify a native installer

Use a disposable native runner. Build the wheel and run `uv run --locked python scripts/check_wheel.py`. After bundling, run the same ZIP packaging step as CI.

```sh
uv run --locked --managed-python --python 3.14.7 --group bundle --extra desktop python scripts/package_zip.py
```

The command compares the executable inventory and notices, checks the architecture and ZIP entries, and prints a SHA-256 digest. Pass the archive filename and the build step's digest as the two arguments to `uv run --locked python scripts/check_standalone.py`. The check uses a temporary install directory. The Windows installer also edits the user Path, which the test restores in a finally block. Use only a disposable Windows runner for this test.

The test exercises a new approved loopback session, symlink or junction filtering, content hashes and manual removal. It cannot validate OS trust dialogs or physical devices. Save the runner logs for the [release checklist](../audit/v0.1.1-release-gates.md).

## How releases work

The [GitHub Actions workflow](../.github/workflows/checks.yml) runs checks on branch pushes and pull requests. Pushing a numeric version tag in the form `vMAJOR.MINOR.PATCH` also triggers publication. The Linux packaging step checks that the tag matches [the project version](../pyproject.toml).

After all six jobs pass, the workflow publishes the three platform ZIPs, the DEB and RPM packages, and `checksums.txt` using the matching `docs/releases/vMAJOR.MINOR.PATCH.md` file. Review the [candidate notes](releases/v0.1.1.md) and clear every release gate before creating a tag. A missing or empty notes file stops publication.
