"""Compatibility entry point; application code lives in the ethorg package."""

from ethorg.cli import main
from ethorg.importing import HEADERS, ImportFailure, ImportResult, Keyring, import_files

__all__ = [
    "HEADERS",
    "ImportFailure",
    "ImportResult",
    "Keyring",
    "import_files",
    "main",
]

if __name__ == "__main__":
    raise SystemExit(main())
