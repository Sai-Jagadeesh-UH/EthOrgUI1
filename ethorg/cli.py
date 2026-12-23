"""Command-line access to the shared CSV importer."""

import argparse
import sqlite3
import sys
from pathlib import Path

from .importing import ROOT, ImportFailure, Keyring, import_files


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    generate = commands.add_parser(
        "init-key", help="Create a private external key file; never overwrite"
    )
    generate.add_argument("--key-file", required=True, type=Path)
    ingest = commands.add_parser("import", help="Import ordered CSV files atomically")
    ingest.add_argument("--key-file", required=True, type=Path)
    ingest.add_argument("--database", type=Path, default=ROOT / "db/ethorg.sqlite3")
    ingest.add_argument(
        "--archive-dir",
        type=Path,
        help="Local source archive directory (default: archive beside the database)",
    )
    ingest.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "init-key":
            Keyring.generate(args.key_file)
            print(
                "Created private key file. Back it up securely; reuse it for this database."
            )
        else:
            result = import_files(
                args.database,
                args.files,
                Keyring.load(args.key_file),
                archive_dir=args.archive_dir,
            )
            print(
                f"Imported {result.inserted_records} records from {result.imported_files} files; "
                f"updated {result.updated_records} records; skipped {result.duplicate_records} duplicate rows "
                f"and {result.skipped_files} already imported files."
            )
        return 0
    except ImportFailure as error:
        print(f"Import failed: {error}", file=sys.stderr)
    except FileExistsError:
        print("Key file already exists; refusing to overwrite.", file=sys.stderr)
    except (OSError, sqlite3.Error):
        print(
            "Import failed: filesystem/database error; batch was not committed.",
            file=sys.stderr,
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
