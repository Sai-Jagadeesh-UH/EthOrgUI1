import csv
import hashlib
import json
import os
import sqlite3
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from cryptography.fernet import InvalidToken

from importer import HEADERS, ImportFailure, Keyring, import_files

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = sorted((ROOT / "tests/data").glob("*.csv"))


def sample_rows():
    with SAMPLES[0].open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def write_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


@pytest.fixture
def keys(tmp_path):
    path = tmp_path / "keys.json"
    Keyring.generate(path)
    return Keyring.load(path)


def fetch(database, sql):
    with sqlite3.connect(database) as connection:
        return connection.execute(sql).fetchall()


def test_private_keys_and_authenticated_encryption(tmp_path):
    path = tmp_path / "keys.json"
    Keyring.generate(path)
    if os.name != "nt":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    with pytest.raises(FileExistsError):
        Keyring.generate(path)
    keys = Keyring.load(path)
    ciphertext = keys.encrypt_pid("001234567")
    assert ciphertext != keys.encrypt_pid("001234567")
    assert b"001234567" not in ciphertext
    assert keys.decrypt_pid(ciphertext) == "001234567"
    with pytest.raises(InvalidToken):
        keys.decrypt_pid(ciphertext[:-4] + b"xxxx")
    assert keys.identifier("client", "  A,  B ", "001") == keys.identifier(
        "client", "a, b", "001"
    )
    assert keys.identifier("client", "A, B", "001") != keys.identifier(
        "client", "A, B", "1"
    )
    assert keys.mask("  A, B ") == keys.mask("a, b")
    assert "A, B" not in keys.mask("A, B")
    if os.name != "nt":
        path.chmod(0o644)
        with pytest.raises(ImportFailure, match="permissions"):
            Keyring.load(path)


def test_all_samples_and_replay(tmp_path, keys):
    database = tmp_path / "records.db"
    first = import_files(database, SAMPLES, keys)
    assert first.inserted_records == 108
    assert first.imported_files == 2
    assert first.skipped_files == 0
    assert fetch(database, "PRAGMA user_version") == [(5,)]
    assert fetch(database, "SELECT count(*) FROM records") == [(108,)]
    assert fetch(database, "SELECT count(*) FROM record_sources") == [(108,)]
    expected_pids = set()
    for path in SAMPLES:
        with path.open(encoding="utf-8-sig", newline="") as source:
            expected_pids.update(row["PID"] for row in csv.DictReader(source))
    stored = fetch(database, "SELECT pid_encrypted FROM clients")
    assert {keys.decrypt_pid(row[0]) for row in stored} == expected_pids
    assert all(pid.encode() not in database.read_bytes() for pid in expected_pids)
    assert fetch(database, "PRAGMA foreign_key_check") == []
    assert fetch(database, "PRAGMA integrity_check") == [("ok",)]
    before = fetch(database, "SELECT * FROM home_versions")
    second = import_files(database, list(reversed(SAMPLES)), keys)
    assert second.inserted_records == 0
    assert second.skipped_files == 2
    assert fetch(database, "SELECT * FROM home_versions") == before
    renamed = tmp_path / "renamed.csv"
    renamed.write_bytes(SAMPLES[0].read_bytes())
    assert import_files(database, [renamed], keys).skipped_files == 1


def test_changed_details_create_versions_and_preserve_old_records(tmp_path, keys):
    database = tmp_path / "records.db"
    row = sample_rows()[0]
    original = write_csv(tmp_path / "original.csv", [row])
    import_files(database, [original], keys)
    changed = dict(row, Address="New address", County="New county", Region="25")
    changed["Operation"] = "00042"
    changed["From"], changed["To"] = "02/08/2027", "02/15/2027"
    import_files(database, [write_csv(tmp_path / "changed.csv", [changed])], keys)
    assert fetch(database, "SELECT count(*) FROM homes") == [(1,)]
    assert fetch(database, "SELECT count(*) FROM clients") == [(1,)]
    assert fetch(
        database, "SELECT address,is_active FROM home_versions ORDER BY home_version_id"
    ) == [(row["Address"], 0), ("New address", 1)]
    assert fetch(
        database,
        "SELECT county,is_active FROM client_versions ORDER BY client_version_id",
    ) == [(row["County"], 0), ("New county", 1)]
    assert fetch(
        database,
        "SELECT address,county FROM records JOIN home_versions USING(home_version_id) JOIN client_versions USING(client_version_id) ORDER BY record_id",
    ) == [(row["Address"], row["County"]), ("New address", "New county")]
    assert fetch(
        database, "SELECT home_operation FROM home_versions WHERE is_active=1"
    ) == [("00042",)]
    import_files(database, [original], keys)
    assert fetch(database, "SELECT count(*) FROM home_versions") == [(2,)]


def test_batch_failure_rolls_back_records_versions_and_provenance(tmp_path, keys):
    database = tmp_path / "records.db"
    row = sample_rows()[0]
    import_files(database, [write_csv(tmp_path / "base.csv", [row])], keys)
    changed = dict(row, Address="New address")
    bad = dict(row, PID="999999999", Days="999")
    paths = [
        write_csv(tmp_path / "good.csv", [changed]),
        write_csv(tmp_path / "bad.csv", [bad]),
    ]
    with pytest.raises(ImportFailure, match="Days") as error:
        import_files(database, paths, keys)
    assert "999999999" not in str(error.value)
    assert fetch(database, "SELECT count(*) FROM records") == [(1,)]
    assert fetch(database, "SELECT count(*) FROM source_imports") == [(1,)]
    assert fetch(database, "SELECT count(*) FROM home_versions") == [(1,)]
    assert fetch(database, "SELECT is_active FROM home_versions") == [(1,)]


@pytest.mark.parametrize("key_field", ["fernet_key", "identity_key"])
def test_wrong_key_refused_even_for_replay(tmp_path, keys, key_field):
    database = tmp_path / "records.db"
    import_files(database, SAMPLES[:1], keys)
    first_path, other_path = tmp_path / "first.json", tmp_path / "other.json"
    Keyring.generate(first_path)
    Keyring.generate(other_path)
    first = json.loads(first_path.read_text())
    other = json.loads(other_path.read_text())
    first[key_field] = other[key_field]
    # Mix the real key pair with one changed component.
    real = json.loads((tmp_path / "keys.json").read_text())
    real[key_field] = first[key_field]
    first_path.write_text(json.dumps(real))
    wrong = Keyring.load(first_path)
    with pytest.raises(ImportFailure, match="key"):
        import_files(database, SAMPLES[:1], wrong)
    assert fetch(database, "SELECT count(*) FROM records") == [(18,)]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("PID", ""),
        ("Region", "2x"),
        ("Respite", "Maybe"),
        ("Age", "12.5"),
        ("Home Rate", "NaN"),
        ("Home Rate", "1.001"),
        ("Home Rate", "-1"),
        ("Home Rate", "1E1000000"),
        ("From", "02/30/2027"),
        ("To", "01/01/2020"),
        ("ASFC Authorization", "unsupported"),
    ],
)
def test_invalid_fields_reject_batch(tmp_path, keys, field, value):
    row = dict(sample_rows()[0])
    row[field] = value
    path = write_csv(tmp_path / "bad.csv", [row])
    with pytest.raises(ImportFailure):
        import_files(tmp_path / "records.db", [path], keys)
    assert fetch(tmp_path / "records.db", "SELECT count(*) FROM records") == [(0,)]


def test_missing_header_rejected(tmp_path, keys):
    row = dict(sample_rows()[0])
    del row["PID"]
    path = write_csv(tmp_path / "missing.csv", [row])
    with pytest.raises(ImportFailure, match="headers"):
        import_files(tmp_path / "records.db", [path], keys)


def test_leading_zero_pid_and_duplicate_provenance_retained(tmp_path, keys):
    row = dict(sample_rows()[0], PID="000001234")
    database = tmp_path / "records.db"
    source = write_csv(tmp_path / "duplicate.csv", [row, row])
    result = import_files(database, [source], keys)
    assert result.inserted_records == 1
    assert result.duplicate_records == 1
    assert fetch(database, "SELECT count(*) FROM records") == [(1,)]
    assert fetch(database, "SELECT count(*) FROM record_sources") == [(2,)]
    assert fetch(database, "SELECT count(*) FROM home_versions") == [(1,)]
    assert fetch(database, "SELECT count(*) FROM client_versions") == [(1,)]
    assert (
        keys.decrypt_pid(fetch(database, "SELECT pid_encrypted FROM clients")[0][0])
        == "000001234"
    )


def test_existing_v1_database_migrates(tmp_path, keys):
    database = tmp_path / "records.db"
    with sqlite3.connect(database) as connection:
        connection.executescript((ROOT / "db/schema.sql").read_text())
    assert import_files(database, SAMPLES[:1], keys).inserted_records == 18
    assert fetch(database, "PRAGMA user_version") == [(5,)]


def test_cli_import_and_clean_error(tmp_path):
    path, database = tmp_path / "cli-keys.json", tmp_path / "cli.db"

    def run(*args):
        return subprocess.run(
            [sys.executable, str(ROOT / "importer.py"), *map(str, args)],
            check=False,
            capture_output=True,
            text=True,
        )

    assert run("init-key", "--key-file", path).returncode == 0
    result = run("import", "--key-file", path, "--database", database, *SAMPLES)
    assert result.returncode == 0, result.stderr
    assert "108" in result.stdout
    missing = run(
        "import", "--key-file", tmp_path / "absent", "--database", database, *SAMPLES
    )
    assert missing.returncode != 0
    assert "Traceback" not in missing.stderr


def test_unmanaged_populated_database_refused(tmp_path, keys):
    database = tmp_path / "unmanaged.db"
    with sqlite3.connect(database) as connection:
        connection.executescript((ROOT / "db/schema.sql").read_text())
        connection.execute("INSERT INTO homes VALUES ('manual-id','Manual home')")
    with pytest.raises(ImportFailure, match="no importer key binding"):
        import_files(database, SAMPLES, keys)
    assert fetch(database, "SELECT home_id FROM homes") == [("manual-id",)]
    assert fetch(database, "SELECT count(*) FROM records") == [(0,)]


def test_key_file_cannot_be_created_in_repository():
    with pytest.raises(ImportFailure, match="outside the repository"):
        Keyring.generate(ROOT / "must-not-create-keys.json")
    assert not (ROOT / "must-not-create-keys.json").exists()


def test_corrupted_stored_ciphertext_aborts_new_import(tmp_path, keys):
    database = tmp_path / "records.db"
    row = sample_rows()[0]
    import_files(database, [write_csv(tmp_path / "first.csv", [row])], keys)
    with sqlite3.connect(database) as connection:
        connection.execute("UPDATE clients SET pid_encrypted=?", (b"invalid-token",))
    changed = dict(row, Address="Changed address")
    with pytest.raises(ImportFailure, match="ciphertext/identity"):
        import_files(database, [write_csv(tmp_path / "changed.csv", [changed])], keys)
    assert fetch(database, "SELECT count(*) FROM home_versions") == [(1,)]
    assert fetch(database, "SELECT count(*) FROM records") == [(1,)]


@pytest.mark.parametrize(
    "contents",
    [
        "",
        "Home,PID\nname,123\n",
        ",".join(HEADERS) + '\n"unterminated',
    ],
)
def test_malformed_csv_fails_without_provenance(tmp_path, keys, contents):
    path = tmp_path / "invalid.csv"
    path.write_text(contents)
    database = tmp_path / "records.db"
    with pytest.raises(ImportFailure):
        import_files(database, [path], keys)
    assert fetch(database, "SELECT count(*) FROM source_imports") == [(0,)]


def make_legacy_v2(database, keys, rows):
    """Build actual old-format identities without relying on current ID generation."""
    with sqlite3.connect(database) as connection:
        connection.executescript((ROOT / "db/schema.sql").read_text())
        connection.executescript((ROOT / "db/migrations/002_importer.sql").read_text())
        connection.execute(
            "INSERT INTO importer_settings VALUES (1,?)", (keys.check(),)
        )
        connection.execute("INSERT INTO homes VALUES ('legacy-home','Legacy home')")
        connection.execute(
            "INSERT INTO home_versions(home_id,address) VALUES ('legacy-home','Legacy address')"
        )
        connection.execute(
            "INSERT INTO referral_sources VALUES ('legacy-ref','Legacy referral')"
        )
        connection.execute(
            "INSERT INTO programs VALUES ('legacy-program','Legacy program')"
        )
        connection.execute(
            "INSERT INTO levels_of_care VALUES ('legacy-loc','Legacy LOC')"
        )
        connection.execute(
            "INSERT INTO case_managers VALUES ('legacy-cm','Legacy manager')"
        )
        connection.execute(
            "INSERT INTO offices VALUES ('legacy-office','Legacy office')"
        )
        for number, (name, pid) in enumerate(rows, 1):
            identity = keys.identifier("client", name, pid)
            connection.execute(
                "INSERT INTO clients VALUES (?,?)", (identity, keys.encrypt_pid(pid))
            )
            connection.execute(
                "INSERT INTO client_versions(client_version_id,client_id,client_name,client_mask,region,county,referral_source_id,updated_on) VALUES (?,?,?,?,?,?,?,?)",
                (
                    number,
                    identity,
                    name,
                    keys.mask(name),
                    "20",
                    "Original county",
                    "legacy-ref",
                    f"2026-01-{number:02}T00:00:00.000Z",
                ),
            )
            connection.execute(
                "INSERT INTO records(home_version_id,client_version_id,program_id,loc_id,case_manager_id,office_id,reported_age,is_respite,start_date,end_date,home_rate_cents,agency_rate_cents) VALUES (1,?,'legacy-program','legacy-loc','legacy-cm','legacy-office',12,0,'2027-01-15',?,13121,12858)",
                (number, f"2027-02-{number:02}"),
            )
            digest = f"legacy-source-{number}"
            connection.execute(
                "INSERT INTO source_imports(source_digest,source_name,row_count) VALUES (?,?,1)",
                (digest, f"legacy-{number}.csv"),
            )
            connection.execute(
                "INSERT INTO record_sources VALUES (?,2,?)", (digest, number)
            )


def test_name_correction_creates_version_for_same_pid(tmp_path, keys):
    database = tmp_path / "correction.db"
    row = sample_rows()[0]
    original = write_csv(tmp_path / "typo.csv", [dict(row, Client="Roy, Katrnia")])
    corrected = write_csv(tmp_path / "corrected.csv", [row])
    import_files(database, [original], keys)
    old_id = fetch(database, "SELECT client_id FROM clients")[0][0]
    old_version = fetch(database, "SELECT client_version_id FROM client_versions")[0][0]
    import_files(database, [corrected], keys)
    assert fetch(database, "SELECT client_id FROM clients") == [(old_id,)]
    assert old_id == keys.identifier("client", row["PID"])
    assert fetch(
        database,
        "SELECT client_name,is_active FROM client_versions ORDER BY client_version_id",
    ) == [
        ("Roy, Katrnia", 0),
        (row["Client"], 1),
    ]
    assert fetch(
        database, "SELECT client_mask FROM client_versions ORDER BY client_version_id"
    ) == [
        (keys.mask("Roy, Katrnia"),),
        (keys.mask(row["Client"]),),
    ]
    assert fetch(database, "SELECT client_version_id FROM records ORDER BY record_id")[
        0
    ] == (old_version,)
    assert fetch(
        database,
        "SELECT client_name FROM records JOIN client_versions USING(client_version_id) ORDER BY record_id",
    ) == [
        ("Roy, Katrnia",),
    ]
    assert import_files(database, [original, corrected], keys).inserted_records == 0
    assert fetch(database, "SELECT count(*) FROM client_versions") == [(2,)]


def test_same_name_different_pids_are_distinct(tmp_path, keys):
    row = sample_rows()[0]
    rows = [dict(row, PID="000001234"), dict(row, PID="1234")]
    database = tmp_path / "different.db"
    import_files(database, [write_csv(tmp_path / "different.csv", rows)], keys)
    assert {r[0] for r in fetch(database, "SELECT client_id FROM clients")} == {
        keys.identifier("client", "000001234"),
        keys.identifier("client", "1234"),
    }


def test_legacy_pid_migration_merges_aliases_without_losing_history(tmp_path, keys):
    database = tmp_path / "legacy.db"
    row = sample_rows()[0]
    make_legacy_v2(
        database,
        keys,
        [
            ("Roy, Katrnia", row["PID"]),
            (row["Client"], row["PID"]),
            ("Other client", "000001234"),
        ],
    )
    records_before = fetch(database, "SELECT * FROM records ORDER BY record_id")
    sources_before = fetch(database, "SELECT * FROM record_sources ORDER BY record_id")
    files_before = fetch(
        database,
        "SELECT source_digest,source_name,row_count,imported_on FROM source_imports ORDER BY source_digest",
    )
    payloads_before = fetch(
        database,
        "SELECT client_version_id,client_name,client_mask,region,county,referral_source_id,updated_on FROM client_versions ORDER BY client_version_id",
    )
    path = write_csv(tmp_path / "corrected.csv", [row])
    assert import_files(database, [path], keys).inserted_records == 1
    assert fetch(database, "PRAGMA user_version") == [(5,)]
    assert [
        r[:-1]
        for r in fetch(
            database, "SELECT * FROM records WHERE record_id<=3 ORDER BY record_id"
        )
    ] == records_before
    assert (
        fetch(
            database,
            "SELECT * FROM record_sources WHERE record_id<=3 ORDER BY record_id",
        )
        == sources_before
    )
    assert (
        fetch(
            database,
            "SELECT source_digest,source_name,row_count,imported_on FROM source_imports WHERE source_digest LIKE 'legacy-%' ORDER BY source_digest",
        )
        == files_before
    )
    assert (
        fetch(
            database,
            "SELECT client_version_id,client_name,client_mask,region,county,referral_source_id,updated_on FROM client_versions WHERE client_version_id<=3 ORDER BY client_version_id",
        )
        == payloads_before
    )
    assert fetch(database, "SELECT count(*) FROM clients") == [(2,)]
    assert fetch(
        database,
        "SELECT client_id FROM client_versions WHERE client_version_id IN (1,2)",
    ) == [
        (keys.identifier("client", row["PID"]),),
        (keys.identifier("client", row["PID"]),),
    ]
    assert fetch(
        database, "SELECT is_active FROM client_versions WHERE client_version_id=1"
    ) == [(0,)]
    assert fetch(database, "PRAGMA foreign_key_check") == []
    assert fetch(database, "PRAGMA integrity_check") == [("ok",)]
    with (
        sqlite3.connect(database) as connection,
        pytest.raises(sqlite3.IntegrityError, match="immutable"),
    ):
        connection.execute(
            "UPDATE client_versions SET client_name='Overwritten' WHERE client_version_id=1"
        )
    assert import_files(database, [path], keys).skipped_files == 1


@pytest.mark.parametrize("failure", ["wrong-key", "corrupt-pid", "bad-file"])
def test_legacy_migration_failure_is_atomic(tmp_path, keys, failure):
    database = tmp_path / "legacy.db"
    row = sample_rows()[0]
    make_legacy_v2(database, keys, [(row["Client"], row["PID"])])
    source = write_csv(
        tmp_path / "input.csv",
        [dict(row, Days="999") if failure == "bad-file" else row],
    )
    selected_keys = keys
    if failure == "wrong-key":
        other = tmp_path / "other.json"
        Keyring.generate(other)
        selected_keys = Keyring.load(other)
    if failure == "corrupt-pid":
        with sqlite3.connect(database) as connection:
            connection.execute(
                "UPDATE clients SET pid_encrypted=?", (b"invalid-token",)
            )
    before_clients = fetch(database, "SELECT * FROM clients")
    before_versions = fetch(database, "SELECT * FROM client_versions")
    with pytest.raises(ImportFailure):
        import_files(database, [source], selected_keys)
    assert fetch(database, "PRAGMA user_version") == [(2,)]
    assert fetch(database, "SELECT * FROM clients") == before_clients
    assert fetch(database, "SELECT * FROM client_versions") == before_versions
    assert fetch(database, "SELECT count(*) FROM records") == [(1,)]
    with (
        sqlite3.connect(database) as connection,
        pytest.raises(sqlite3.IntegrityError, match="immutable"),
    ):
        connection.execute("UPDATE client_versions SET client_name='Overwritten'")


def test_legacy_migration_on_replay_keeps_latest_active_alias(tmp_path, keys):
    database = tmp_path / "legacy.db"
    row = sample_rows()[0]
    make_legacy_v2(
        database, keys, [("Roy, Katrnia", row["PID"]), (row["Client"], row["PID"])]
    )
    path = write_csv(tmp_path / "already-imported.csv", [row])
    digest = keys.identifier(
        "source-file", hashlib.sha256(path.read_bytes()).hexdigest()
    )
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO source_imports(source_digest,source_name,row_count) VALUES (?,?,1)",
            (digest, path.name),
        )
    records_before = fetch(database, "SELECT * FROM records ORDER BY record_id")
    result = import_files(database, [path], keys)
    assert result.skipped_files == 1
    assert result.inserted_records == 0
    assert fetch(database, "SELECT count(*) FROM clients") == [(1,)]
    assert [
        r[:-1] for r in fetch(database, "SELECT * FROM records ORDER BY record_id")
    ] == records_before
    assert fetch(
        database,
        "SELECT client_version_id,client_name,is_active,retired_on FROM client_versions ORDER BY client_version_id",
    ) == [
        (1, "Roy, Katrnia", 0, "2026-01-02T00:00:00.000Z"),
        (2, row["Client"], 1, None),
    ]
    assert fetch(database, "PRAGMA user_version") == [(5,)]
    assert import_files(database, [path], keys).skipped_files == 1
    assert fetch(database, "SELECT count(*) FROM client_versions") == [(2,)]


def test_mid_migration_sql_failure_restores_ids_and_integrity_trigger(tmp_path, keys):
    database = tmp_path / "legacy.db"
    row = sample_rows()[0]
    make_legacy_v2(database, keys, [(row["Client"], row["PID"])])
    with sqlite3.connect(database) as connection:
        connection.execute(
            "CREATE TRIGGER block_migration BEFORE UPDATE OF client_id ON client_versions BEGIN SELECT RAISE(ABORT,'blocked migration'); END"
        )
    before = fetch(database, "SELECT * FROM clients")
    with pytest.raises(sqlite3.IntegrityError, match="blocked migration"):
        import_files(database, [write_csv(tmp_path / "input.csv", [row])], keys)
    assert fetch(database, "SELECT * FROM clients") == before
    assert fetch(database, "PRAGMA user_version") == [(2,)]
    assert fetch(
        database,
        "SELECT count(*) FROM sqlite_schema WHERE name='client_version_immutable'",
    ) == [(1,)]
    assert fetch(database, "PRAGMA foreign_key_check") == []


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Smith, Joseph", "S****, J****h"),
        ("Montgomery, Kara", "M*********, K**a"),
        ("  smith,   JOSEPH  ", "S****, J****h"),
        ("Li, Jo", "L*, J*"),
        ("A, B", "*, *"),
        ("Prince", "P*****"),
        ("Smith-Jones, Mary Jane", "S****-J****, M**y J**e"),
        ("O'Neil, Jean-Luc", "*'N***, J**n-L*c"),
        ("García, José", "G*****, J**é"),
    ],
)
def test_readable_name_mask(keys, name, expected):
    assert keys.mask(name) == expected


def test_existing_masks_refresh_without_rewriting_historical_records(
    tmp_path, keys, monkeypatch
):
    database = tmp_path / "masks.db"
    row = sample_rows()[0]
    source = write_csv(tmp_path / "original.csv", [row])
    old_mask = "Client-" + keys.identifier("mask", row["Client"]).split("_", 1)[1][:20]
    with monkeypatch.context() as patch:
        patch.setattr(Keyring, "mask", lambda self, name: old_mask)
        import_files(database, [source], keys)
    records_before = fetch(database, "SELECT * FROM records")
    client_before = fetch(database, "SELECT * FROM clients")
    provenance_before = fetch(database, "SELECT * FROM record_sources")
    original_version = fetch(database, "SELECT client_version_id FROM client_versions")[
        0
    ][0]
    invalid = write_csv(tmp_path / "invalid.csv", [dict(row, Days="999")])
    with pytest.raises(ImportFailure):
        import_files(database, [invalid], keys)
    assert fetch(database, "SELECT client_mask,is_active FROM client_versions") == [
        (old_mask, 1),
    ]
    result = import_files(database, [source], keys)
    assert result.inserted_records == 0
    assert result.skipped_files == 1
    assert fetch(database, "SELECT * FROM clients") == client_before
    assert fetch(database, "SELECT * FROM records") == records_before
    assert fetch(database, "SELECT * FROM record_sources") == provenance_before
    assert fetch(
        database,
        "SELECT client_mask,is_active FROM client_versions ORDER BY client_version_id",
    ) == [
        (old_mask, 0),
        ("S********0, C****t", 1),
    ]
    assert fetch(database, "SELECT client_version_id FROM records") == [
        (original_version,)
    ]
    assert fetch(database, "SELECT client_name FROM client_versions") == [
        (row["Client"],),
        (row["Client"],),
    ]
    import_files(database, [source], keys)
    assert fetch(database, "SELECT count(*) FROM client_versions") == [(2,)]
    assert fetch(database, "PRAGMA foreign_key_check") == []


def test_sources_archived_exactly_with_provenance(tmp_path, keys):
    database = tmp_path / "records.db"
    archive = tmp_path / "archive"
    result = import_files(database, SAMPLES, keys, archive_dir=archive)
    assert result.inserted_records == 108
    assert fetch(database, "PRAGMA user_version") == [(5,)]
    for source in SAMPLES:
        contents = source.read_bytes()
        digest = keys.identifier("source-file", hashlib.sha256(contents).hexdigest())
        archived = archive / f"{digest}.csv"
        assert archived.read_bytes() == contents
        if os.name != "nt":
            assert stat.S_IMODE(archived.stat().st_mode) == 0o600
        with sqlite3.connect(database) as connection:
            assert connection.execute(
                "SELECT archive_uri FROM source_imports WHERE source_digest=?",
                (digest,),
            ).fetchone() == (archived.resolve().as_uri(),)
    files_before = sorted(archive.iterdir())
    assert import_files(database, SAMPLES, keys, archive_dir=archive).skipped_files == 2
    assert sorted(archive.iterdir()) == files_before


def test_archive_failure_rolls_back_import(tmp_path, keys):
    archive = tmp_path / "not-a-directory"
    archive.write_text("occupied")
    database = tmp_path / "records.db"
    with pytest.raises(ImportFailure, match="archive"):
        import_files(database, SAMPLES[:1], keys, archive_dir=archive)
    assert fetch(database, "SELECT count(*) FROM records") == [(0,)]
    assert fetch(database, "SELECT count(*) FROM source_imports") == [(0,)]


def test_corrupt_archive_is_not_overwritten(tmp_path, keys):
    database = tmp_path / "records.db"
    archive = tmp_path / "archive"
    import_files(database, SAMPLES[:1], keys, archive_dir=archive)
    target = next(archive.glob("*.csv"))
    target.write_bytes(b"corrupted copy")
    with pytest.raises(ImportFailure, match="archive"):
        import_files(database, SAMPLES[:1], keys, archive_dir=archive)
    assert target.read_bytes() == b"corrupted copy"
    assert fetch(database, "SELECT count(*) FROM records") == [(18,)]


def test_same_filename_different_contents_have_separate_archives(tmp_path, keys):
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    row = sample_rows()[0]
    paths = [
        write_csv(first / "export.csv", [row]),
        write_csv(second / "export.csv", [dict(row, Client="Corrected name")]),
    ]
    archive = tmp_path / "archive"
    assert (
        import_files(
            tmp_path / "records.db", paths, keys, archive_dir=archive
        ).inserted_records
        == 1
    )
    assert len(list(archive.glob("*.csv"))) == 2
    assert {path.read_bytes() for path in archive.glob("*.csv")} == {
        path.read_bytes() for path in paths
    }


def test_legacy_archive_uri_backfilled_on_replay(tmp_path, keys):
    database = tmp_path / "legacy.db"
    archive = tmp_path / "archive"
    import_files(database, SAMPLES[:1], keys, archive_dir=archive)
    versions = fetch(
        database, "SELECT * FROM client_versions ORDER BY client_version_id"
    )
    with sqlite3.connect(database) as connection:
        connection.execute("DROP TRIGGER record_key_required_insert")
        connection.execute("DROP TRIGGER record_key_required_update")
        connection.execute("DROP INDEX records_service_identity")
        connection.execute("ALTER TABLE records DROP COLUMN record_key")
        connection.execute("ALTER TABLE source_imports DROP COLUMN archive_uri")
        connection.execute("PRAGMA user_version=3")
    for path in archive.glob("*.csv"):
        path.unlink()
    result = import_files(database, SAMPLES[:1], keys, archive_dir=archive)
    assert result.skipped_files == 1
    assert result.inserted_records == 0
    assert fetch(database, "PRAGMA user_version") == [(5,)]
    assert (
        fetch(database, "SELECT * FROM client_versions ORDER BY client_version_id")
        == versions
    )
    assert len(list(archive.glob("*.csv"))) == 1
    assert fetch(database, "SELECT archive_uri IS NOT NULL FROM source_imports") == [
        (1,)
    ]


def test_appended_export_only_inserts_new_service_rows(tmp_path, keys):
    database = tmp_path / "records.db"
    row = sample_rows()[0]
    original = write_csv(tmp_path / "original.csv", [row])
    import_files(database, [original], keys)
    previous = fetch(database, "SELECT * FROM records")
    new = dict(row, PID="000123456", Client="New, Client")
    updated = write_csv(tmp_path / "updated.csv", [row, new, row])
    result = import_files(database, [updated], keys)
    assert result.inserted_records == 1
    assert result.duplicate_records == 2
    assert fetch(database, "SELECT count(*) FROM records") == [(2,)]
    assert fetch(database, "SELECT * FROM records WHERE record_id=1") == previous
    assert fetch(database, "SELECT count(*) FROM record_sources") == [(4,)]
    assert fetch(
        database, "SELECT row_count FROM source_imports ORDER BY source_name"
    ) == [(1,), (3,)]
    assert import_files(database, [updated], keys).inserted_records == 0


def test_reordered_and_reformatted_export_is_not_new_records(tmp_path, keys):
    database = tmp_path / "records.db"
    rows = sample_rows()[:2]
    import_files(database, [write_csv(tmp_path / "first.csv", rows)], keys)
    reformatted = [dict(row) for row in reversed(rows)]
    for row in reformatted:
        row["Home Rate"] = str(float(row["Home Rate"]))
        row["Case Manager"] = " ".join(row["Case Manager"].split()).upper()
    result = import_files(
        database, [write_csv(tmp_path / "reordered.csv", reformatted)], keys
    )
    assert result.inserted_records == 0
    assert result.duplicate_records == 2
    assert fetch(database, "SELECT count(*) FROM records") == [(2,)]


def test_changed_rate_updates_existing_record_instead_of_inserting(tmp_path, keys):
    database = tmp_path / "records.db"
    row = sample_rows()[0]
    import_files(database, [write_csv(tmp_path / "first.csv", [row])], keys)
    original_key = fetch(
        database, "SELECT record_id,client_version_id,home_version_id FROM records"
    )
    changed = dict(
        row, **{"Home Rate": "100.00", "Home Amount": str(int(row["Days"]) * 100)}
    )
    result = import_files(
        database, [write_csv(tmp_path / "updated.csv", [changed])], keys
    )
    assert result.inserted_records == 0
    assert result.updated_records == 1
    assert (
        fetch(
            database, "SELECT record_id,client_version_id,home_version_id FROM records"
        )
        == original_key
    )
    assert fetch(database, "SELECT home_rate_cents,home_amount_cents FROM records") == [
        (10000, int(row["Days"]) * 10000)
    ]
    assert fetch(database, "SELECT count(*) FROM record_sources") == [(2,)]


def test_repeated_old_rows_do_not_restore_retired_client_details(tmp_path, keys):
    database = tmp_path / "records.db"
    row = sample_rows()[0]
    first = write_csv(tmp_path / "first.csv", [row])
    import_files(database, [first], keys)
    changed = dict(row, Client="Corrected, Name", County="Corrected county")
    import_files(database, [write_csv(tmp_path / "correction.csv", [changed])], keys)
    versions = fetch(
        database, "SELECT * FROM client_versions ORDER BY client_version_id"
    )
    # New bytes/file name, but the old service row and its original profile repeat.
    replay = write_csv(tmp_path / "old-copy.csv", [row, row])
    assert import_files(database, [replay], keys).inserted_records == 0
    assert (
        fetch(database, "SELECT * FROM client_versions ORDER BY client_version_id")
        == versions
    )
    assert fetch(database, "SELECT count(*) FROM records") == [(1,)]


def test_duplicate_service_index_and_required_identity(tmp_path, keys):
    database = tmp_path / "unique.db"
    import_files(
        database, [write_csv(tmp_path / "first.csv", [sample_rows()[0]])], keys
    )
    columns = "home_version_id,client_version_id,program_id,loc_id,case_manager_id,office_id,reported_age,is_respite,start_date,end_date,home_rate_cents,agency_rate_cents,record_key"
    with sqlite3.connect(database) as connection:
        with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
            connection.execute(
                f"INSERT INTO records({columns}) SELECT {columns} FROM records"
            )
        with pytest.raises(sqlite3.IntegrityError, match="identity is required"):
            connection.execute("UPDATE records SET record_key=NULL")


def test_billing_update_rolls_back_if_later_file_is_invalid(tmp_path, keys):
    database = tmp_path / "rollback.db"
    row = sample_rows()[0]
    import_files(database, [write_csv(tmp_path / "first.csv", [row])], keys)
    before = fetch(database, "SELECT * FROM records")
    changed = dict(
        row, **{"Home Rate": "100.00", "Home Amount": str(int(row["Days"]) * 100)}
    )
    paths = [
        write_csv(tmp_path / "changed.csv", [changed]),
        write_csv(tmp_path / "invalid.csv", [dict(row, Days="999")]),
    ]
    with pytest.raises(ImportFailure):
        import_files(database, paths, keys)
    assert fetch(database, "SELECT * FROM records") == before
    assert fetch(database, "SELECT count(*) FROM record_sources") == [(1,)]


def test_distinct_periods_and_levels_are_not_deduplicated(tmp_path, keys):
    row = sample_rows()[0]
    rows = [
        row,
        dict(row, LOC="Different LOC"),
        dict(row, From="02/08/2027", To="02/15/2027"),
    ]
    database = tmp_path / "periods.db"
    assert (
        import_files(
            database, [write_csv(tmp_path / "periods.csv", rows)], keys
        ).inserted_records
        == 3
    )


def test_legacy_duplicate_records_merge_and_keep_all_source_links(tmp_path, keys):
    database = tmp_path / "legacy.db"
    row = sample_rows()[0]
    make_legacy_v2(database, keys, [(row["Client"], row["PID"])])
    # Same service repeated by an old importer, with a later rate correction.
    with sqlite3.connect(database) as connection:
        columns = "home_version_id,client_version_id,program_id,loc_id,case_manager_id,office_id,reported_age,is_respite,start_date,end_date,home_rate_cents,agency_rate_cents"
        connection.execute(
            f"INSERT INTO records({columns}) SELECT {columns} FROM records"
        )
        connection.execute("UPDATE records SET home_rate_cents=10000 WHERE record_id=2")
        connection.execute(
            "INSERT INTO source_imports(source_digest,source_name,row_count) VALUES ('legacy-duplicate','copy.csv',1)"
        )
        connection.execute("INSERT INTO record_sources VALUES ('legacy-duplicate',2,2)")
    source = write_csv(tmp_path / "source.csv", [row])
    digest = keys.identifier(
        "source-file", hashlib.sha256(source.read_bytes()).hexdigest()
    )
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO source_imports(source_digest,source_name,row_count) VALUES (?,?,1)",
            (digest, source.name),
        )
    assert import_files(database, [source], keys).skipped_files == 1
    assert fetch(database, "SELECT record_id,home_rate_cents FROM records") == [
        (1, 10000)
    ]
    assert fetch(
        database, "SELECT record_id FROM record_sources ORDER BY source_digest"
    ) == [(1,), (1,)]
    assert fetch(database, "PRAGMA foreign_key_check") == []
    assert fetch(database, "PRAGMA integrity_check") == [("ok",)]
