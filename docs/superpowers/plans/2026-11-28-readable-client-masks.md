# Readable client masks

User requested a visual name mask similar to `S***, J****h`. Use length-preserving word masks: surname words expose the first letter; given-name words expose first/last letters when at least three letters long. Two-letter words expose the initial only; one-letter components become `*`. Preserve spaces, hyphens and apostrophes; normalize visible initials to uppercase and visible final letters to lowercase. Without a comma, expose only initials rather than guessing surname/given-name order. Examples: `Smith, Joseph` becomes `S****, J****h`; `Montgomery, Kara` becomes `M*********, K**a`.

- Add regression cases for ordinary, short, compound, accented and whitespace/case-varied names, plus refresh of existing hash masks. Confirm old implementation fails.
- Update the existing mask helper and refresh active profiles inside the import transaction before replay checks. Changed mask formatting creates a replacement active version under the same PID-only client ID. Historical masks, version payloads and record references remain intact. Refresh must be idempotent and roll back with invalid CSV input. No new schema version or dependencies are required.
- Run `uv run ruff check --fix importer.py tests/test_importer.py`, `uv run ruff check importer.py tests/test_importer.py`, `uv run python -m pytest -q`, and existing SQL/sample checks.
- Back up the local database privately, refresh masks through the normal import command with the original keys, and compare historical records/provenance/versions against the backup. Validate active masks without printing names or keys.
- Update README and Agentic notes/mirrors. Name masks are display labels, not unique identifiers or anonymization; PID-only client identity remains unchanged.
