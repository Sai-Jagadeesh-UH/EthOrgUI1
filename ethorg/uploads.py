"""Per-client upload queues; all ingestion uses the shared importer."""

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from tempfile import TemporaryDirectory

from .config import AppConfig
from .importing import ImportFailure, ImportResult, Keyring, import_files

MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_TOTAL_BYTES = 50 * 1024 * 1024
MAX_FILES = 10


class BatchState(Enum):
    READY = "ready"
    IMPORTING = "importing"


@dataclass(frozen=True, repr=False)
class QueuedFile:
    name: str
    content: bytes


class UploadBatch:
    def __init__(self):
        self._files: list[QueuedFile] = []
        self.state = BatchState.READY

    @property
    def files(self):
        return tuple(self._files)

    def ensure_ready(self):
        if self.state is not BatchState.READY:
            raise ImportFailure("Wait for the current import to finish")

    def add(self, name: str, content: bytes):
        self.ensure_ready()
        if (
            Path(name).name != name
            or "\\" in name
            or not name.lower().endswith(".csv")
            or len(name.encode("utf-8")) > 240
        ):
            raise ImportFailure(
                "Choose a CSV filename without folders (maximum 240 bytes)"
            )
        if not content:
            raise ImportFailure("The selected CSV is empty")
        if len(content) > MAX_FILE_BYTES:
            raise ImportFailure("Each CSV must be 10 MB or smaller")
        if any(item.name == name for item in self._files):
            raise ImportFailure(
                "A file with this name is already selected; remove it first"
            )
        if (
            len(self._files) >= MAX_FILES
            or sum(len(item.content) for item in self._files) + len(content)
            > MAX_TOTAL_BYTES
        ):
            raise ImportFailure("Select up to 10 files, with a combined size of 50 MB")
        self._files.append(QueuedFile(name, content))

    def remove(self, name):
        self.ensure_ready()
        self._files = [item for item in self._files if item.name != name]

    def clear(self):
        self.ensure_ready()
        self._files.clear()

    def submit(self, config: AppConfig) -> ImportResult:
        self.ensure_ready()
        if not self._files:
            raise ImportFailure("Select at least one CSV file")
        self.state = BatchState.IMPORTING
        try:
            keys = Keyring.load(config.key_file)
            with TemporaryDirectory(prefix="ethorg-upload-") as directory:
                paths = []
                for item in self._files:
                    path = Path(directory) / item.name
                    path.write_bytes(item.content)
                    path.chmod(0o600)
                    paths.append(path)
                return import_files(
                    config.database, paths, keys, archive_dir=config.archive_dir
                )
        finally:
            self.state = BatchState.READY
