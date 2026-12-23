# Build with uv run python -m PyInstaller packaging/EthORG.spec
# ruff: noqa: F821 -- PyInstaller injects its build classes and SPECPATH.
import sys
import tomllib
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, copy_metadata

root = Path(SPECPATH).parent
version = tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"]
resources = collect_data_files("nicegui") + collect_data_files("webview")
resources += copy_metadata("nicegui", recursive=True) + copy_metadata(
    "pywebview", recursive=True
)
resources += copy_metadata("cryptography", recursive=True) + copy_metadata(
    "platformdirs"
)
resources += [
    (str(root / "db/schema.sql"), "db"),
    (str(root / "db/migrations/002_importer.sql"), "db/migrations"),
]
hidden = []
if sys.platform == "linux":
    resources += copy_metadata("PySide6", recursive=True) + copy_metadata("qtpy")
    hidden = [
        "webview.platforms.qt",
        "qtpy",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebChannel",
    ]
elif sys.platform == "win32":
    hidden = [
        "webview.platforms.winforms",
        "webview.platforms.edgechromium",
        "clr",
        "pythonnet",
    ]
else:
    hidden = ["webview.platforms.cocoa"]
analysis = Analysis(
    [str(root / "main.py")],
    pathex=[str(root)],
    binaries=[],
    datas=resources,
    hiddenimports=hidden,
    hookspath=[],
    runtime_hooks=[str(root / "packaging/runtime_hook.py")],
    excludes=["pytest", "ruff", "PyInstaller", "tkinter"],
    noarchive=False,
)
archive = PYZ(analysis.pure)
exe = EXE(
    archive,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="EthORG",
    debug=False,
    strip=False,
    upx=False,
    console=sys.platform == "linux",
)
application = COLLECT(
    exe, analysis.binaries, analysis.datas, strip=False, upx=False, name="EthORG"
)
if sys.platform == "darwin":
    application = BUNDLE(
        application,
        name="EthORG.app",
        bundle_identifier="org.ethorg.revenue",
        info_plist={
            "CFBundleDisplayName": "EthORG",
            "CFBundleShortVersionString": version,
            "CFBundleVersion": version,
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "13.0",
        },
    )
