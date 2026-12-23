# Record deduplication implementation plan

- Add failing tests for appended/reordered exports, in-place rate updates and duplicate profile history. Use explicit user choice to update existing billing records rather than reject conflicts.
- Add stable service fingerprints and a v5 migration: unique service keys, required identity checks, many-source provenance, legacy duplicate consolidation and unchanged entity snapshots.
- Route every parsed row through matching/updating before counting inserted rows. Preserve source row counts and archives. Report inserted/updated/duplicate counts in CLI and the native desktop result.
- Update prior tests that explicitly retained duplicate rows; keep legitimate different periods/LOCs distinct. Add database uniqueness, failed-update rollback and migration provenance checks.
- Run `uv run ruff check --fix main.py importer.py ethorg tests`, `uv run ruff check main.py importer.py ethorg tests`, `uv run python -m pytest -q`, and SQL/sample checks.
- Migrate the existing manual-test database without importing any files or creating new development backups; preserve its current unique records. Restart the native desktop app on the new code.
- Update README, current design notes and Agentic documentation/mirrors, appending the superseding record-dedup decision rather than erasing prior discussion history.
