# NiceGUI upload workspace implementation plan

User requested a NiceGUI frontend for file upload and explicit submission, plus an updated project structure. Continue the authorized local source archiving and clean database reload; retain source CSVs.

User clarification during implementation: this must be a desktop app using NiceGUI native mode. Supersede the initial browser-launch direction: default to `ui.run(native=True)` with pywebview and a resizable 1180×900 window. Put the frontend in ethorg/desktop.py, leave only an explicit headless backend mode for automated checks, and launch using `uv run main.py`. No packaged/signed app bundle is part of this change.

Use one local-only page with a quiet editorial cream/green theme, a multi-file selection area, a visible queue with remove/clear actions, a separate Submit import button, and success/error feedback. Queue upload bytes per page/client and do not ingest before Submit. Run the shared transactional importer in NiceGUI's I/O worker; never expose encryption keys as browser-upload fields. Keep failed queues available for correction/retry and clear successful queues. Bound selections to ten CSVs, ten MB per file, fifty MB total; validate filenames and sizes on the server too.

Refactor business logic into ethorg/importing.py; place CLI, config, upload controller, page and theme in focused package modules. Preserve importer.py as a compatibility entry point and main.py as a thin UI launcher. Keep SQL, masked sample CSVs and data paths stable. Configure server-side paths with ETHORG_DATABASE, ETHORG_KEY_FILE and ETHORG_ARCHIVE_DIR. Bind only to 127.0.0.1; no public hosting or login flow is requested.

Dependencies: `uv add nicegui`, then `uv sync`. Write controller integration tests for actual ingestion/archive, no ingestion on selection, invalid batch rollback, safe names, queue operations and upload limits. Run `uv run python -m pytest -q`, Ruff checks/fixes on every Python file, existing SQL/sample tests, and inspect actual browser upload/submit at desktop/mobile sizes.

Complete the local archive/reload task by creating a private backup, importing the two unchanged sample CSVs into a fresh staged database, verifying exact archives, readable masks and counts, then replacing the old generated database only after success. Update README and Agentic documentation/mirrors after validation.
