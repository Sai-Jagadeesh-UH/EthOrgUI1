# Install EthORG

Installers contain Python and the app's Python dependencies. End users do **not** install Python, uv or development tools.

## Supported installer targets

- Windows 10 22H2/Windows 11, x64: `EthORG-0.1.0-windows-x64-setup.exe`. Per-user installation and Start menu shortcut. Includes Microsoft's offline WebView2 runtime installer, verified as Microsoft-signed during the build; installs the runtime only if missing. Windows' built-in PowerShell protects key-file ACLs.
- macOS 13+, Apple Silicon or Intel: architecture-specific `.dmg`. Open the image, drag EthORG into Applications, then open EthORG. Build on the matching architecture; the local Mac produces ARM64. Uses macOS WebKit.
- Debian 12+/Ubuntu 24.04+, x64: `ethorg_0.1.0_amd64.deb`. Install through the package manager (`sudo apt install ./ethorg_0.1.0_amd64.deb`) to resolve native desktop-library dependencies, then open EthORG from the application menu. Python and QtWebEngine are included. A `.tar.gz` portable application directory is also produced; it still needs the declared OS desktop libraries and glibc 2.36+. This does not claim every Linux distribution/architecture is supported.

Current local builds are development builds: macOS uses PyInstaller's ad-hoc signature, not Developer ID notarization; Windows Setup is unsigned until an organization signing certificate is configured. Production distribution should add the publisher's own Windows signing and Apple Developer ID/notarization. Do not distribute an untested artifact as a signed/trusted release.

## Data and first launch

Installed copies create their own writable per-user directory, independent of the install folder:

- Windows: `%LOCALAPPDATA%\EthORG`
- macOS: `~/Library/Application Support/EthORG`
- Linux: `$XDG_DATA_HOME/EthORG`, normally `~/.local/share/EthORG`

This directory contains `ethorg.sqlite3`, `archive/`, and `keys.json`. On first launch, keys are generated locally once. They are never bundled into installers. Existing databases with missing keys are not assigned replacement keys: restore the original keys. The app displays a startup error rather than making existing PIDs inaccessible. Keys use owner-private modes on POSIX and a current-user-only Windows ACL. Back up the database, archives and original keys together; the JSON key format is portable between platforms.

Upgrading/reinstalling replaces the program, not this directory. Uninstallers leave user data intact. Environment overrides `ETHORG_DATABASE`, `ETHORG_KEY_FILE`, and `ETHORG_ARCHIVE_DIR` remain available. Source/development runs keep the prior repository database and external key paths, so installing a build does not move or preload the development dataset.

## Build installers

Build machines use uv; destination machines do not. PyInstaller builds on the target OS and architecture, not as a general cross-compiler. The build spec explicitly includes SQL/NiceGUI/native assets and excludes development databases, CSVs, archives, keys and tests.

On a macOS or Windows build machine:

```sh
uv sync --frozen
uv run python scripts/build_distribution.py --gui-smoke
```

Windows also needs Inno Setup installed on the **build** machine. The build downloads the official offline WebView2 runtime and verifies its Authenticode signature before embedding it in Setup.

For a Linux x64 build from this Mac or Linux with Docker:

```sh
docker buildx build --platform linux/amd64 \
  --file packaging/linux.Dockerfile \
  --output type=local,dest=dist/linux-installers .
```

On a prepared Linux build host, install the OS libraries listed in `packaging/linux.Dockerfile`, then use `uv sync --frozen --extra linux-desktop` and `uv run python scripts/build_distribution.py`. Building on a newer Linux can increase the required glibc version; prefer the provided Debian 12 container baseline.

Outputs go to `dist/installers/`, or `dist/linux-installers/` for the container export. `SHA256SUMS` accompanies each build. Do not commit generated bundles or installers. Linux Qt is an optional build extra and is not installed into macOS/Windows environments. Runtime libraries are dynamically bundled; retain their upstream license/notices in distributions.

## Automated platform builds

`.github/workflows/installers.yml` builds Windows x64, Linux x64, macOS ARM64 and macOS Intel on native runners. Run it manually or push a `v*` tag in [the project repository](https://github.com/Sai-Jagadeesh-UH/EAG-Munge-EthOrg). The workflow uploads installer artifacts; it does not publish a public release, modify a repository or supply signing credentials automatically.

Every frozen bundle runs `--self-test REPORT.json`, which checks bundled SQL, encryption/decryption, temporary synthetic imports, archive bytes, file replay and database integrity. Linux additionally loads the bundled QtWebEngine library to check its runtime dependencies. `--gui-smoke` opens a native window with isolated temporary app data, checks the loaded event, then closes it. A headless backend check alone is not proof of native GUI behavior.

Validate Linux without uv/system Python:

```sh
docker build --platform linux/amd64 \
  --file packaging/linux-smoke.Dockerfile \
  --tag ethorg-linux-smoke dist/linux-installers
docker run --rm --platform linux/amd64 ethorg-linux-smoke
```

The smoke image installs the actual `.deb` in plain Debian, asserts no `python`, `python3` or `uv` command exists, then runs the frozen executable's functional probe. It does not render a native Linux window; a final GUI acceptance test should also run on each supported target desktop.

## Developer checks

```sh
uv sync
uv run ruff check --fix main.py importer.py ethorg scripts packaging/runtime_hook.py tests
uv run ruff check main.py importer.py ethorg scripts packaging/runtime_hook.py tests
uv run python -m pytest -q
```

Packaging uses PyInstaller via `uv add --dev pyinstaller`; platform directories use `uv add platformdirs`. Linux engine dependencies were added with `uv add --optional linux-desktop 'PySide6; sys_platform == "linux"' 'qtpy; sys_platform == "linux"'`. Add future dependencies through uv without specifying versions; do not edit dependency entries or use global pip.

References: [PyInstaller platform builds](https://pyinstaller.org/en/stable/), [NiceGUI native packaging](https://nicegui.io/documentation/section_configuration_deployment), [Microsoft WebView2 distribution](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution).

## Verified builds

On 2026-11-29, native GitHub runners built Windows x64, macOS Apple Silicon and macOS Intel installers. Both Mac bundles passed their frozen import/archive probes and native-window loaded-event checks. The Windows Setup installer passed silent installation, the frozen encryption/import/archive probe, and the native-window test with Python and uv removed from PATH. Linux x64 passed its actual `.deb` installation and frozen functional/Qt-library probe in plain Debian without Python or uv. Linux native desktop rendering remains an acceptance check for a real Linux desktop.

Build results and downloads: [installer workflow run](https://github.com/Sai-Jagadeesh-UH/EAG-Munge-EthOrg/actions/runs/46281916549). Download the artifact named for the target platform; extract the artifact ZIP to get the installer and `SHA256SUMS`. These are CI artifacts, not a published or signed release; GitHub artifact retention applies.

The source is on [`build/installers`](https://github.com/Sai-Jagadeesh-UH/EAG-Munge-EthOrg/tree/build/installers); `main` retains the initial repository content. The source upload and installers exclude original CSVs, development databases, archive copies and keys. CI uses fully synthetic CSV fixtures under `tests/data/` (18 + 90 rows); original `SampleFiles/` is ignored by Git.

CI uses uv-managed Python (`UV_PYTHON_PREFERENCE=only-managed`) to avoid a runner system-Python/OpenSSL mismatch. See [uv Python preferences](https://docs.astral.sh/uv/concepts/python-versions/#adjusting-python-version-preferences). Windows key ACL enforcement uses the .NET file-security API through built-in Windows PowerShell; its regression test verifies one explicit current-user FullControl rule. The build-time WebView signature check explicitly loads Windows PowerShell’s matching security module, avoiding inherited PowerShell 7 modules. Microsoft signature validation remains required.

Source checks: `uv run python -m pytest -q` passes 71 tests with the Windows ACL integration test skipped on macOS; that test runs successfully on Windows. Ruff passes. No organization signing credentials, notarization, public release, or merge to `main` was performed.
