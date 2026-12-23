-- Apply to schema version 1 under the caller's transaction.
CREATE TABLE importer_settings (
    singleton INTEGER PRIMARY KEY CHECK (singleton=1),
    key_check TEXT NOT NULL
) STRICT;
CREATE TABLE source_imports (
    source_digest TEXT PRIMARY KEY,
    source_name TEXT NOT NULL,
    row_count INTEGER NOT NULL CHECK (row_count>=0),
    imported_on TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
) STRICT;
CREATE TABLE record_sources (
    source_digest TEXT NOT NULL REFERENCES source_imports(source_digest) ON DELETE RESTRICT,
    source_line INTEGER NOT NULL CHECK (source_line>=2),
    record_id INTEGER NOT NULL UNIQUE REFERENCES records(record_id) ON DELETE RESTRICT,
    PRIMARY KEY(source_digest,source_line)
) STRICT;
PRAGMA user_version=2;
