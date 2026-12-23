"""Build this host's standalone application and platform-native installer."""

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]


def run(*arguments):
    subprocess.run([str(arg) for arg in arguments], check=True, cwd=ROOT)


def build_linux(distribution, output):
    architecture = {"x86_64": "amd64", "aarch64": "arm64"}[platform.machine()]
    package = ROOT / "build/deb-root"
    if package.exists():
        shutil.rmtree(package)
    application = package / "opt/ethorg"
    application.parent.mkdir(parents=True)
    shutil.copytree(distribution, application, symlinks=True)
    desktop = package / "usr/share/applications/ethorg.desktop"
    desktop.parent.mkdir(parents=True)
    desktop.write_text(
        "[Desktop Entry]\nType=Application\nName=EthORG\nComment=Service revenue imports\nExec=/opt/ethorg/EthORG\nTerminal=false\nCategories=Office;Finance;\n",
        encoding="utf-8",
    )
    control = package / "DEBIAN/control"
    control.parent.mkdir()
    control.write_text(
        f"""Package: ethorg
Version: {VERSION}
Architecture: {architecture}
Maintainer: EthORG maintainers
Section: office
Priority: optional
Depends: libc6 (>= 2.36), libglib2.0-0, libnss3, libnspr4, libdbus-1-3, libfontconfig1, libfreetype6, libx11-6, libx11-xcb1, libxcomposite1, libxdamage1, libxrandr2, libxtst6, libxkbfile1, libpulse0, libxfixes3, libxss1, libgbm1, libdrm2, libxext6, libxrender1, libxcb1, libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-randr0, libxcb-render-util0, libxcb-shape0, libxcb-shm0, libxcb-sync1, libxcb-xfixes0, libxcb-xinerama0, libxcb-xkb1, libxkbcommon0, libxkbcommon-x11-0, libegl1, libgl1, libasound2
Description: EthORG desktop service revenue imports
 Includes its own Python runtime and desktop engine; no uv or Python installation required.
""",
        encoding="utf-8",
    )
    for directory, _, files in os.walk(package):
        Path(directory).chmod(0o755)
        for name in files:
            path = Path(directory) / name
            path.chmod(0o755 if os.access(path, os.X_OK) else 0o644)
    run(
        "dpkg-deb",
        "-Zzstd",
        "-z6",
        "--threads-max=2",
        "--root-owner-group",
        "--build",
        package,
        output / f"ethorg_{VERSION}_{architecture}.deb",
    )
    with tarfile.open(
        output / f"EthORG-{VERSION}-linux-{architecture}.tar.gz", "w:gz"
    ) as archive:
        archive.add(distribution, arcname="EthORG")


def build_macos(output):
    with tempfile.TemporaryDirectory(prefix="ethorg-dmg-") as directory:
        contents = Path(directory)
        shutil.copytree(
            ROOT / "dist/EthORG.app", contents / "EthORG.app", symlinks=True
        )
        (contents / "Applications").symlink_to(
            "/Applications", target_is_directory=True
        )
        run(
            "hdiutil",
            "create",
            "-volname",
            "EthORG",
            "-srcfolder",
            contents,
            "-ov",
            "-format",
            "UDZO",
            output / f"EthORG-{VERSION}-macos-{platform.machine()}.dmg",
        )


def build_windows(distribution, output):
    runtime = ROOT / "build/dependencies/MicrosoftEdgeWebView2RuntimeInstallerX64.exe"
    run(
        "powershell.exe",
        "-NoProfile",
        "-NonInteractive",
        "-File",
        ROOT / "packaging/windows/prepare-webview.ps1",
        "-Destination",
        runtime,
    )
    compiler = shutil.which("ISCC.exe")
    if not compiler:
        for version in ("7", "6"):
            candidate = (
                Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
                / f"Inno Setup {version}/ISCC.exe"
            )
            if candidate.exists():
                compiler = str(candidate)
                break
    if not compiler:
        raise RuntimeError("Install Inno Setup on the Windows build machine")
    run(
        compiler,
        f"/DAppVersion={VERSION}",
        f"/DOutputDirectory={output}",
        f"/DDistributionDirectory={distribution}",
        f"/DRuntimeInstaller={runtime}",
        ROOT / "packaging/windows/EthORG.iss",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle-only", action="store_true")
    parser.add_argument("--gui-smoke", action="store_true")
    args = parser.parse_args()
    output = ROOT / "dist/installers"
    output.mkdir(parents=True, exist_ok=True)
    run(
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--distpath",
        ROOT / "dist",
        "--workpath",
        ROOT / "build/pyinstaller",
        ROOT / "packaging/EthORG.spec",
    )
    distribution = ROOT / "dist/EthORG"
    executable = (
        ROOT / "dist/EthORG.app/Contents/MacOS/EthORG"
        if sys.platform == "darwin"
        else distribution / ("EthORG.exe" if sys.platform == "win32" else "EthORG")
    )
    report = ROOT / "build/bundle-self-test.json"
    report.unlink(missing_ok=True)
    run(executable, "--self-test", report)
    result = json.loads(report.read_text())
    if not result["frozen"] or result["status"] != "ok":
        raise RuntimeError("Standalone runtime probe failed")
    if args.gui_smoke:
        with tempfile.TemporaryDirectory(prefix="ethorg-native-probe-") as directory:
            probe = Path(directory)
            environment = dict(
                os.environ,
                ETHORG_DATABASE=str(probe / "data.sqlite3"),
                ETHORG_KEY_FILE=str(probe / "keys.json"),
                ETHORG_ARCHIVE_DIR=str(probe / "archive"),
            )
            environment.pop("PYTEST_CURRENT_TEST", None)
            subprocess.run(
                [str(executable), "--smoke-desktop", str(probe / "window.json")],
                check=True,
                timeout=90,
                env=environment,
            )
            native_result = json.loads((probe / "window.json").read_text())
            if not native_result["native_window_loaded"]:
                raise RuntimeError("Native desktop probe failed")
            (ROOT / "build/native-window-test.json").write_text(
                json.dumps(native_result), encoding="utf-8"
            )
    if args.bundle_only:
        return
    if sys.platform == "linux":
        build_linux(distribution, output)
    elif sys.platform == "darwin":
        build_macos(output)
    elif sys.platform == "win32":
        build_windows(distribution, output)
    else:
        raise RuntimeError("Unsupported build platform")
    files = [
        path
        for path in output.iterdir()
        if path.is_file() and path.name != "SHA256SUMS"
    ]
    (output / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.file_digest(path.open('rb'), 'sha256').hexdigest()}  {path.name}\n"
            for path in files
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
