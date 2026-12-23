import sqlite3
from pathlib import Path

import pytest

from ethorg.config import AppConfig
from ethorg.importing import ImportFailure, Keyring
from ethorg.uploads import MAX_FILE_BYTES, UploadBatch

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = sorted((ROOT / "tests/data").glob("*.csv"))


@pytest.fixture
def config(tmp_path):
    key_file = tmp_path / "keys.json"
    Keyring.generate(key_file)
    return AppConfig(
        database=tmp_path / "records.db",
        key_file=key_file,
        archive_dir=tmp_path / "archive",
    )


def test_upload_submit_uses_shared_importer_and_archive(config):
    batch = UploadBatch()
    for source in SAMPLES:
        batch.add(source.name, source.read_bytes())
    assert not config.database.exists()
    result = batch.submit(config)
    assert result.inserted_records == 108
    assert len(list(config.archive_dir.glob("*.csv"))) == 2
    with sqlite3.connect(config.database) as connection:
        assert connection.execute("SELECT count(*) FROM records").fetchone() == (108,)
        assert connection.execute(
            "SELECT count(*) FROM source_imports WHERE archive_uri IS NOT NULL"
        ).fetchone() == (2,)
    assert batch.submit(config).skipped_files == 2
    batch.clear()
    assert not batch.files


def test_failed_upload_batch_retained_and_database_rolled_back(config):
    batch = UploadBatch()
    batch.add(SAMPLES[0].name, SAMPLES[0].read_bytes())
    batch.add("invalid.csv", b"Wrong,Headers\n1,2\n")
    with pytest.raises(ImportFailure, match="headers"):
        batch.submit(config)
    assert len(batch.files) == 2
    with sqlite3.connect(config.database) as connection:
        assert connection.execute("SELECT count(*) FROM records").fetchone() == (0,)
    batch.remove("invalid.csv")
    assert batch.submit(config).inserted_records == 18


@pytest.mark.parametrize(
    "name", ["../escape.csv", "/tmp/file.csv", "..\\file.csv", "keys.json", "file.txt"]
)
def test_reject_unsafe_upload_names(name):
    with pytest.raises(ImportFailure):
        UploadBatch().add(name, b"sample")


def test_upload_limits_and_empty_submit(config):
    batch = UploadBatch()
    with pytest.raises(ImportFailure, match="Select"):
        batch.submit(config)
    with pytest.raises(ImportFailure, match="empty"):
        batch.add("empty.csv", b"")
    with pytest.raises(ImportFailure, match="10 MB"):
        batch.add("large.csv", b"x" * (MAX_FILE_BYTES + 1))
    batch.add("same.csv", b"data")
    with pytest.raises(ImportFailure, match="already"):
        batch.add("same.csv", b"other data")
    batch.remove("same.csv")
    assert not batch.files
