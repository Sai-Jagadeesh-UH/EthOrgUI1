# EthORG revenue desktop app

NiceGUI's native mode opens a desktop window for file selection and submission, backed by the same transactional importer as the CLI. The schema in `db/schema.sql` stores service-period revenue records with historical home and client details. The importer generates PID-only client identifiers, encrypts PIDs, creates readable name masks, preserves versions, archives original files and skips exact-file replays. Source development requires Python 3.12+, SQLite 3.37+, and uv; standalone installers bundle Python and do not require end users to install it or uv.

## Install on Linux, macOS or Windows

See [installer instructions](docs/INSTALLERS.md) for Windows Setup `.exe`, macOS `.dmg`, and Linux `.deb`/portable builds, supported OS/architecture targets, first-launch storage, build commands and signing limitations. Packaged apps create user-local database/archive/key folders and provision keys once; test databases, source CSVs and credentials are excluded. Installer build tooling lives in `packaging/` and `scripts/`, with a native-runner workflow under `.github/workflows/`.

## Run the desktop app from source

```sh
uv sync
uv run main.py
```

The command opens an **EthORG · Revenue imports** desktop window using `ui.run(native=True, window_size=(1180, 900))` and pywebview. Choose or drop CSV files, review the queue, then click **Submit import**. Selecting files only stages them; submission performs the import and archive. Up to ten files are accepted, at ten MB each and fifty MB combined. The backend also validates filenames, limits and CSV contents. Successful submissions clear the queue; failed batches retain it for removal/correction/retry. Blocking database/file work runs in a NiceGUI I/O worker so the window stays responsive. Each window/page has its own queue.

For source runs, create the private key file once using the initialization command below before submitting files. Application paths are configured through `ETHORG_DATABASE`, `ETHORG_KEY_FILE`, and `ETHORG_ARCHIVE_DIR`; development defaults are `db/ethorg.sqlite3`, `$HOME/.config/ethorg/keys.json`, and an `archive` directory beside the database. Packaged runs instead use platform-specific user-data paths and automatic first-launch key creation. These paths are not editable through the upload page. NiceGUI internally uses a loopback backend and embedded native view (OS WebKit/WebView2 or bundled Linux QtWebEngine); native mode chooses an available local port and does not open a browser tab. See [NiceGUI native mode](https://nicegui.io/documentation/section_configuration_deployment#native_mode).

## Project structure

```text
main.py                  Native desktop launcher
importer.py              Compatibility CLI/import entry point
ethorg/
  importing.py           Shared validation, IDs, encryption, versions and archives
  cli.py                 Command-line interface
  config.py              Server-side path configuration
  uploads.py             Per-page upload queue and submission controller
  desktop.py             Native NiceGUI window, page and event handlers
  theme.py               Shared colors, typography and responsive styles
  key_permissions.py     Windows key ACL support
  selftest.py            Temporary synthetic frozen-runtime checks
packaging/               PyInstaller spec and native installer definitions
scripts/                 uv-managed distribution builder
.github/workflows/       Native-platform installer CI
db/
  schema.sql             Base schema
  migrations/            SQL setup migrations
  ethorg.sqlite3         Generated local database (ignored)
  archive/               Original source copies (ignored)
SampleFiles/             Original masked CSVs; preserved
tests/                   Importer, upload controller, server and schema checks
docs/                    Design and implementation notes
```

## Initialize and verify

From the repository root:

```sh
uv sync
uv run python importer.py init-key --key-file "$HOME/.config/ethorg/keys.json"
uv run python importer.py import \
  --key-file "$HOME/.config/ethorg/keys.json" \
  --database db/ethorg.sqlite3 \
  --archive-dir db/archive \
  SampleFiles/FCRevenue202611201304_1_MASKED.csv \
  SampleFiles/FCRevenue202611201304_2_MASKED.csv
```

Run `init-key` **once**. It creates independent encryption and identity keys, refuses to overwrite an existing key file, and rejects paths within this repository. Key files must be owned by the current user and private (`chmod 600`); new parent directories use mode 700. Reuse and securely back up this file: losing it prevents PID decryption and reproducible identifiers. Do not copy its contents into source files, logs, shell arguments or documentation. The importer binds each database to the key pair and rejects a different pair, including on file replay. Key rotation is not implemented.

The preferred package CLI is `uv run python -m ethorg.cli`; `uv run python importer.py` remains compatible. The importer initializes empty databases and upgrades schema v1 to v2 using `db/migrations/002_importer.sql`. After verifying the original keys, it migrates v2 client identities to PID-only IDs (v3), adds source archive locations (v4), then enforces unique service records and multi-source provenance (v5). A populated database without an importer key binding is rejected and needs explicit reconciliation before ingestion. Base schema/v2 setup commits separately; later data/schema upgrades and all selected CSV imports share one transaction and roll back together on any failure. Database files use mode 600; names and addresses are still stored as plaintext.

The prior validated sample load contained 108 records, 76 clients and 26 homes. On user request, the generated SQLite database and all development SQLite backups were removed for a clean manual test. Subsequent manual testing reloaded the samples. The current database was migrated to v5 with all 108 unique records retained; the deduplication change did not import or preload files. Original CSVs, both local archive copies and the external encryption/identity keys are retained. Existing archive copies are verified and reused, while records import fresh because database replay history has been cleared. Supply files from older to newer snapshots.

For a standalone schema-only database, use a **new** path (the schema deliberately fails if tables already exist):

```sh
sqlite3 -batch db/schema-only.sqlite3 <<'SQL'
.bail on
.read db/schema.sql
SQL
sh tests/schema.sh
ruby tests/samples.rb
```

Tests use disposable databases and synthetic fixtures; the Python suite also imports both masked samples into temporary databases.

Every application connection must execute `PRAGMA foreign_keys = ON;` before starting transactions. The setting in the initialization file does not persist to later connections. Roll back the transaction on **any** import failure; a failed statement does not necessarily roll back earlier statements.

## Tables and relationships

- `homes`: stable application-generated `home_id` and immutable home name.
- `home_versions`: address (including the supplied phone text), optional operation number as text, observation timestamp, retirement timestamp and generated active flag.
- `clients`: stable application-generated `client_id` and encrypted PID bytes. Ciphertext may be rotated without changing the identity; the application must ensure it still represents the same PID.
- `client_versions`: name, display mask, numeric region stored as text, county, referral source, observation and retirement timestamps, and generated active flag.
- `referral_sources`, `programs`, `levels_of_care`, `case_managers`, `offices`: shared identifiers and names. Their rows cannot be updated; create a new identity for changed labels. Case manager names are not unique because different people may share a name.
- `records`: foreign keys to the exact home/client versions and all service lookup rows; reported age, respite boolean, service dates, daily rates in cents, generated days and amounts, creation timestamp and a unique keyed `record_key` identifying the service.
- `importer_settings`: a single row containing `key_check`, a one-way verification digest of the encryption/identity key pair. It prevents accidental imports with different keys, which could split client identities or make stored PIDs unreadable. It contains no encryption keys, PIDs or user preferences. Keep this row with its database; continue using the original private external key file.
- `source_imports`: keyed fingerprint of exact file bytes, original basename, row count, import timestamp and `archive_uri`.
- `record_sources`: every source-file fingerprint and CSV line points to its canonical record. Multiple files/rows may reference the same record.

`record_id`, `home_version_id` and `client_version_id` are SQLite-generated integer keys. Other IDs are generated by the importer using domain-separated HMAC-SHA-256 over JSON arrays. Unicode NFKC, whitespace normalization and case folding canonicalize ID inputs. Client IDs use **PID alone**, with input `["client", "<PID string>"]`; the name is excluded. A name correction therefore creates a new version under the same client ID. Operation/PID leading zeros are preserved. PID must be unique and stable; correcting a PID requires explicit reconciliation. SQLite treats these identifiers as a trusted application boundary.

Only one version per home/client can be active. Existing version payloads cannot be edited; they can be retired once. Referenced rows cannot be deleted. Historical records may reference retired versions, which also supports late entry of old periods. The schema does not infer which version applies from service dates: importers must choose explicitly. Timestamps describe database observations, not real-world effective dates. Identity rows may temporarily have no active version; the importer creates/replaces versions transactionally.

## Import rules

1. Read CSV as UTF-8 with BOM support and skip blank lines. Normalize whitespace before matching identities (the samples contain double spaces in case manager names). Preserve PID and operation as strings, including any leading zeros; map blank operation to NULL.
2. Generate home/program/LOC/case-manager IDs deterministically from canonical names with a collision policy. A renamed home needs explicit identity reconciliation, and names alone cannot distinguish two case managers with the same name.
3. Generate client IDs using a stable keyed digest of the string PID alone. Do not derive IDs from the name or randomized ciphertext. A corrected name changes the client version, not the client identity. Store authenticated Fernet ciphertext with a `fernet-v1:` format prefix in the PID blob. The Fernet token carries its nonce, authentication data and encryption timestamp; the timestamp is visible. Reused client identities are checked by decrypting the existing PID. Keys remain outside the database and repository. See [Fernet's encryption/authentication contract](https://cryptography.io/en/stable/fernet/).
4. Generate a readable name mask: `Smith, Joseph` becomes `S****, J****h`; `Montgomery, Kara` becomes `M*********, K**a`. Each surname word exposes its initial; each given-name word exposes its initial and final letter when at least three letters long. Two-letter words expose only the initial; single-letter components become `*`. Mask length follows name length. Spaces, hyphens and apostrophes remain; initials are uppercase and visible final letters lowercase. Without a comma, expose only initials instead of guessing name order. Masks are display labels, can collide, and do not make the database anonymous; use PID-based ClientID to distinguish clients. Client names and home addresses remain present.
5. Compare the incoming home fields (address, operation) and client fields (name, mask, region, county, referral) against the active version. If equal, reuse it. If changed, retire it and insert the replacement in one transaction. Do not use `INSERT OR REPLACE` for identities, lookups or versions: it performs deletions. Use `INSERT` or carefully scoped conflict handling.
6. Convert `MM/DD/YYYY` to `YYYY-MM-DD`; parse money with decimal arithmetic into integer cents. Validate supplied Days and Amount fields against computed values, then insert rates and dates only. Generated columns cannot be supplied. Reject discrepancies for review.
7. Map `Yes`/`No` to `1`/`0`. Store Age as `reported_age` on the record; it is not a date of birth. Resolve the office explicitly rather than defaulting to Houston, since the sample office is Central Texas.

Both supplied CSVs contain 108 service rows combined. All dates use an exclusive end date and both sets of amounts equal daily rate times duration. The files include overlapping periods for the same home/client with different LOCs; overlapping periods are allowed, and differing LOCs remain distinct services. Authorization fields are omitted from storage; nonempty values are rejected for review. Exact headers, field counts, required values, dates, respite flags, integer age/days and decimal cents are validated. Errors identify the filename, line and field without printing input values.

Replay protection fingerprints exact file bytes with the identity key, so a renamed copy is skipped too. Changed files still pass through record-level matching: unchanged service rows are not inserted again, including duplicates within one file, reordered rows and overlapping exports. New service rows are inserted; changed existing billing values update in place as selected by the user. See the record matching rules below.

## Record matching and updates

A service is identified by stable home ID, PID-based client ID, program, LOC, office, respite flag, start date and end date. The keyed fingerprint excludes filenames, row order, generated version IDs, names/addresses, age, case manager, rates and amounts. SQLite enforces a unique record_key and requires it for new inserts.

- Repeated unchanged services keep the same record ID and add no records. This applies within a file and across new/reformatted/appended exports.
- An existing service with changed daily rates, reported age or case manager updates that record in place. Amounts regenerate from rates and duration. Incoming rows/files are applied in their selected order; later values win. Exact previously imported files remain skipped and cannot undo later updates.
- New periods, homes, clients, programs, LOCs, offices or respite classifications represent different services. Changes to those identity fields create a new record rather than relocating or deleting the prior service.
- Home/client snapshot references on existing records remain unchanged. Corrections to profile details can create active versions for future records. Repeated rows that match their original saved profile do not restore retired details over newer active profiles.
- Each processed source row links to the canonical record, even when no new record is inserted. source_imports.row_count counts source rows; desktop/CLI results separately report inserted, updated and duplicate rows. Archives retain the original export values, while a record shows its latest accepted billing values; there is no separate rate-change history table.

Schema v5 backfills service keys transactionally. Existing duplicate services merge into the earliest record ID; the highest previously inserted duplicate record ID supplies the latest billing values, and all provenance links are redirected to the surviving record. Home/client versions and archived files remain intact. The migration and subsequent batch roll back together on failure.

## Local source archive

Every imported file gets an exact byte-for-byte copy named `<source_digest>.csv` under the archive directory. The original basename remains in `source_imports.source_name`, and `archive_uri` records the absolute `file://` URI. Fingerprint filenames prevent collisions between different files sharing a name. Original CSVs are never moved or deleted. Archive directories are created private (700) and files private (600); archive data is excluded from version control.

Copies are staged privately and published without overwriting an existing archive. Existing copies are verified against the incoming bytes on replay; corruption is rejected rather than overwritten. Archive failure rolls back database data. SQLite and filesystem operations cannot share one atomic commit: a copy already published before a later batch failure may remain unreferenced, but a retry can safely reuse it. Do not remove copies solely because an import failed.

Legacy source rows can have NULL `archive_uri` until their original files are supplied again. Replaying those files backfills the archive without duplicating records. Changing `--archive-dir` on replay stores/verifies a copy at the new location and updates the URI; old copies remain untouched. ADLS upload is not implemented; the URI field allows future remote archive locations without changing record provenance.

## Migrate existing client identities

Reuse the original external key file and run the normal import command above. Migration runs before file-replay checks, so already imported files can safely trigger the upgrade without adding records. No new keys or CSV edits are needed. Back up other existing databases using SQLite's backup API before upgrading; a local pre-v3 backup was created during validation and later removed during the requested clean test reset. Keep backups private like the original database.

The migration authenticates and decrypts stored PIDs, derives the PID-only IDs, and redirects each version to its new client identity. All client-version IDs, names, masks, counties, regions, observation timestamps, service records and file provenance are preserved. If old name-based identities share the same PID, they merge: among previously active versions, the latest observation timestamp wins (highest version ID breaks ties), and the other active aliases are retired at that observation timestamp. Already retired versions stay retired. The PID-only migration itself does not deduplicate billing records; the subsequent schema-v5 record migration does, as described below.

The version-immutability trigger is temporarily removed and restored inside the migration transaction to permit ownership changes; normal imports still cannot modify snapshot payloads. Foreign keys stay enabled. Wrong keys, invalid ciphertext, identity collisions or later CSV failures roll back the whole data migration, including its schema-version marker and trigger changes. Once upgraded, repeat imports do not rekey clients again. A corrected name also produces a new name-based mask; historical versions keep their previous names and masks.

## Refresh existing client masks

The normal import command also refreshes active client profiles whose saved masks differ from the current readable format. This happens inside the import transaction, before file-replay checks, so rerunning the existing sample command upgrades masks without inserting service records. Each changed mask creates a new active client version; the prior version is retired and retains its saved mask. Existing billing records continue pointing to their original snapshots, including old `Client-...` masks. Reports using those historical versions will therefore still show the saved historical mask. Use active client profiles when showing the current readable client directory.

PID-based IDs, encrypted PIDs, names and other client details are unchanged by the formatting refresh. No schema-version increment is needed; masks are compared directly, so repeated imports add no further versions. Failed imports roll back the refresh. A pre-refresh backup was created during validation and later removed during the requested clean test reset.

## Replace a home version

Use bound parameters in application code. Compare first inside the transaction; this example assumes details have changed and the application has verified `:old_version_id` is the current active version for `:home_id`.

```sql
PRAGMA foreign_keys = ON;
BEGIN IMMEDIATE;
UPDATE home_versions
SET retired_on = strftime('%Y-%m-%dT%H:%M:%fZ','now')
WHERE home_version_id = :old_version_id AND home_id = :home_id AND is_active = 1;
-- Require exactly one updated row; otherwise ROLLBACK and retry/review.
INSERT INTO home_versions(home_id, address, home_operation)
VALUES (:home_id, :address, :operation);
COMMIT;
```

Use the same pattern for client versions. Old records keep their original version IDs; new records use the inserted key (`last_insert_rowid()` on the same connection). Roll back on any failure.

## Historical report

```sql
SELECT r.record_id, h.home_name, hv.address, hv.home_operation,
       cv.client_mask, cv.region, cv.county, rs.referral_source_name,
       p.program_name, l.loc_name, cm.case_manager_name, o.office_name,
       r.reported_age, r.is_respite, r.start_date, r.end_date,
       r.total_days, r.home_rate_cents, r.home_amount_cents,
       r.agency_rate_cents, r.agency_amount_cents
FROM records AS r
JOIN home_versions AS hv USING (home_version_id)
JOIN homes AS h USING (home_id)
JOIN client_versions AS cv USING (client_version_id)
JOIN referral_sources AS rs USING (referral_source_id)
JOIN programs AS p USING (program_id)
JOIN levels_of_care AS l USING (loc_id)
JOIN case_managers AS cm USING (case_manager_id)
JOIN offices AS o USING (office_id);
```

Do not filter versions by `is_active` when reporting historical records. Amounts are integer cents; format dollars in the reporting layer. There are no stored source amount overrides or proration rules.

## Validation scope

```sh
uv sync
uv run python -m pytest -q
uv run ruff check --fix main.py importer.py ethorg scripts packaging/runtime_hook.py packaging/EthORG.spec tests
uv run ruff check main.py importer.py ethorg scripts packaging/runtime_hook.py packaging/EthORG.spec tests
sh tests/schema.sh
ruby tests/samples.rb
```

The Python suite covers importer validation/history/encryption, readable masks, identity migration, local archive contents/permissions/corruption/rollback, upload-controller integration and limits, native-mode defaults and real backend startup. `--headless --port <port>` is available solely for backend automation without opening a desktop window. Browser checks exercised the shared page's selection, submission/replay, queue clearing, invalid CSV feedback and desktop/mobile layouts; they do not substitute for native-window interaction testing. `sh tests/schema.sh` checks schema constraints and generated billing arithmetic. `ruby tests/samples.rb` independently checks source dates and amounts. There is no application authentication or database-wide encryption.

Dependencies were added with `uv add cryptography`, `uv add nicegui`, `uv add pywebview` and `uv add --dev pytest ruff`. Use `uv add <package>` without specifying versions for future changes, then `uv sync` and `uv run`; do not install packages globally or edit dependency entries manually. Keep imports at file scope. Check modified Python files with `uv run ruff check <file>` and apply automatic fixes with `uv run ruff check --fix <file>` (Ruff's supported fix syntax), then check again.
