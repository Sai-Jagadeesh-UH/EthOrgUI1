"""Server-side paths shared by the upload page and controller."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from platformdirs import user_data_path

from .importing import ROOT, ImportFailure, Keyring


@dataclass(frozen=True)
class AppConfig:
    database: Path = ROOT / "db/ethorg.sqlite3"
    key_file: Path = Path.home() / ".config/ethorg/keys.json"
    archive_dir: Path = ROOT / "db/archive"

    @classmethod
    def from_env(cls):
        installed = bool(getattr(sys, "frozen", False))
        data_dir = (
            user_data_path("EthORG", appauthor=False) if installed else ROOT / "db"
        )
        default_key = (
            data_dir / "keys.json"
            if installed
            else Path.home() / ".config/ethorg/keys.json"
        )
        database = Path(
            os.getenv("ETHORG_DATABASE", str(data_dir / "ethorg.sqlite3"))
        ).expanduser()
        return cls(
            database=database,
            key_file=Path(os.getenv("ETHORG_KEY_FILE", str(default_key))).expanduser(),
            archive_dir=Path(
                os.getenv("ETHORG_ARCHIVE_DIR", str(database.parent / "archive"))
            ).expanduser(),
        )


def ensure_key_file(config: AppConfig):
    if config.key_file.exists():
        Keyring.load(config.key_file)
        return
    if config.database.exists():
        raise ImportFailure(
            "Restore the original key file before opening this existing database"
        )
    Keyring.generate(config.key_file)
