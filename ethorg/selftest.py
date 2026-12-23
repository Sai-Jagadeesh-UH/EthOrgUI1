"""A bundled-runtime probe which uses synthetic data in a temporary directory."""

import csv
import ctypes
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from .config import AppConfig, ensure_key_file
from .importing import HEADERS, Keyring, import_files


def run_self_test(report: Path):
    if sys.platform.startswith("linux") and getattr(sys, "frozen", False):
        engine = Path(sys._MEIPASS) / "PySide6/Qt/lib/libQt6WebEngineCore.so.6"
        ctypes.CDLL(str(engine))
    with TemporaryDirectory(prefix="ethorg-selftest-") as directory:
        root = Path(directory)
        config = AppConfig(root / "probe.sqlite3", root / "keys.json", root / "archive")
        ensure_key_file(config)
        row = dict.fromkeys(HEADERS, "")
        row.update(
            {
                "Home": "Synthetic home",
                "Address": "Synthetic address",
                "Client": "Test, Client",
                "Programs": "Test program",
                "Age": "12",
                "Office": "Test office",
                "County": "Test county",
                "Referral Source": "Test referral",
                "PID": "000000001",
                "Region": "20",
                "Respite": "No",
                "Case Manager": "Test manager",
                "LOC": "Test LOC",
                "From": "01/01/2027",
                "To": "01/02/2027",
                "Days": "1",
                "Home Rate": "1.00",
                "Home Amount": "1.00",
                "Agency Rate": "2.00",
                "Agency Amount": "2.00",
            }
        )
        source = root / "probe.csv"
        with source.open("w", encoding="utf-8-sig", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=HEADERS)
            writer.writeheader()
            writer.writerow(row)
        keys = Keyring.load(config.key_file)
        assert (
            import_files(
                config.database, [source], keys, archive_dir=config.archive_dir
            ).inserted_records
            == 1
        )
        assert (
            import_files(
                config.database, [source], keys, archive_dir=config.archive_dir
            ).skipped_files
            == 1
        )
        assert (
            next(config.archive_dir.glob("*.csv")).read_bytes() == source.read_bytes()
        )
        with closing(sqlite3.connect(config.database)) as connection:
            assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
            assert (
                keys.decrypt_pid(
                    connection.execute("SELECT pid_encrypted FROM clients").fetchone()[
                        0
                    ]
                )
                == row["PID"]
            )
            version = connection.execute("PRAGMA user_version").fetchone()[0]
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(
        json.dumps(
            {
                "status": "ok",
                "frozen": bool(getattr(sys, "frozen", False)),
                "schema_version": version,
                "records": 1,
                "archive_verified": True,
            }
        ),
        encoding="utf-8",
    )
