# Installer implementation plan

- Add `platformdirs` with uv, `pyinstaller` as a uv development dependency, and Linux-only PySide6/qtpy extras through `uv add` without specifying versions.
- Test installed app paths, first-launch key creation/reuse and missing-key failure. Adapt Windows key access without reducing POSIX protections. Add a bundled synthetic runtime probe.
- Add a PyInstaller spec with explicit SQL and UI assets and platform-specific native engine imports. Preserve multiprocessing freeze_support in the native launcher.
- Add Linux .deb/portable packaging, macOS DMG packaging, Windows per-user Setup with verified offline WebView2 dependency, native-runner CI and Linux container build support. Exclude all user data from build context/bundles.
- Run uv sync, Ruff fixes/checks on every changed Python file, all tests, then real native macOS and Linux container builds where available. Validate frozen-runtime probes and checksums; validate a Linux install in a clean image without uv/Python. Windows binaries require a Windows runner and must not be claimed as tested on macOS.
- Update documentation with supported platforms, installer/build commands, user data/keys and release-signing limitations. Synchronize Agentic current state, decision history, discussion summary and exact Markdown mirrors.
