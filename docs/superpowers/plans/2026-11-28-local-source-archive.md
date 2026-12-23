# Local source archiving and clean reload

User requested source-file archival (local now, possibly ADLS later), asked about importer_settings, and explicitly selected rebuilding SQLite while retaining original CSV files.

- Explain that importer_settings contains only a verification digest for the original key pair, not encryption keys or client data.
- Add exact-byte, fingerprint-named local archives, private permissions, safe publication without overwrites, archive verification on replay, and source_imports.archive_uri provenance. Default to an archive directory beside the database and allow --archive-dir. Use a local file URI; remote ADLS transport is deferred, with no Azure dependencies added.
- Add transactional schema v4 metadata upgrade. Legacy source rows may have NULL archive_uri until their original files are supplied again; do not claim missing originals are recoverable from records. On new/replayed input, copy the exact bytes read for ingestion before committing metadata. Archive failure rolls back database data. Already published files may remain unreferenced after a later batch failure; retained content-addressed copies are safe to reuse on retry.
- Tests must cover exact contents, private permissions, replay reuse, corruption refusal, same-name files with distinct contents, and rollback on archive failure. Run uv-managed pytest and Ruff plus existing schema/sample checks.
- Back up the old local database with SQLite's backup API, build a fresh temporary database using the original keys and both untouched source CSVs, verify 108 records with readable masks and two exact archive copies, then replace the old local database only after verification. Preserve source files and prior backups. Refresh old version history is not carried into the clean sample reload.
- Update README, design notes, and Agentic project/decision/discussion documentation with exact-content mirroring.
