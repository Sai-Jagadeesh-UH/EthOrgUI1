# PID-only client identity implementation plan

The user selected PID alone as the stable client identity and authorized migration of existing data. Client names and name-based masks remain versioned snapshots; a corrected name creates a new version under the same client ID. Preserve PID strings, including leading zeros, and continue using the existing identity key and namespace.

1. Add regression tests for same-PID name corrections, distinct-PID clients sharing a name, legacy schema-v2 migration (including aliases), wrong keys, corrupt ciphertext and migration rollback. Require historical version IDs, billing records and file provenance to survive unchanged. Confirm tests fail before implementation.
2. Centralize PID-only client ID generation. Under the existing import transaction, after key verification, decrypt/validate legacy PIDs, insert new identities, redirect version ownership and remove old identities. Merge aliases sharing the PID; keep the latest observed active version (timestamp then version ID), retire other active aliases at that observation timestamp. Temporarily drop/recreate only the version-immutability trigger inside the transaction. Keep foreign keys enabled and check them before completing schema v3.
3. Run `uv run ruff check --fix importer.py tests/test_importer.py`, `uv run ruff check importer.py tests/test_importer.py`, `uv run python -m pytest -q`, and existing schema/sample checks. Update usage/design documentation to distinguish schema v3 from historical v2 decisions.
4. Create a private SQLite backup of the local database using SQLite's backup API, run the automatic migration through the importer with the original key file, and compare all records, versions and source provenance against the backup. Confirm replay remains idempotent and identities match PID-only IDs.
5. Update Agentic project notes, decision history and exact-content mirrors, preserving manual edits and historical discussion summaries.

No new dependencies or key rotation are needed. PID must be unique and stable; correcting a PID remains a separate identity-reconciliation operation.
