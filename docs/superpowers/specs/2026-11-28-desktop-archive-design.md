# Desktop uploads and local source archive

The user requested source archiving, a clean SQLite reload while retaining CSV originals, and a NiceGUI upload-and-submit interface. They then clarified that the interface must use NiceGUI's native desktop option. The default launcher opens a native window via pywebview, with no automatic browser tab. The embedded view uses the same local loopback backend as NiceGUI internally. A headless flag exists for automated backend checks, not as the default user experience.

Application code lives under ethorg/: importing.py owns ingestion and archive persistence; cli.py preserves command-line access; config.py holds server-side paths; uploads.py owns bounded per-page queues; desktop.py contains the native launcher and page; theme.py owns presentation. main.py and importer.py are thin entry points. SQL and source data paths stay stable. All Python imports stay at module scope and all dependencies are managed by uv.

Users select up to ten CSV files, review/remove them, then explicitly submit. Selection alone does not ingest records. Submission uses the shared importer in an I/O worker; successful queues clear and failed queues remain available. Keys remain on the local filesystem and are not browser-upload fields. The app binds only to loopback; packaging, signing and authentication are outside this change.

Schema v4 adds a nullable archive_uri to source_imports. New imports must archive exact bytes before committing database metadata. Files are private and fingerprint-named; same-name files with different contents coexist. Archive files are staged and published without overwrites; replays verify existing bytes and can backfill missing legacy locations. Database failures roll back database changes, but already published archive copies may remain unreferenced. Source originals are not deleted. ADLS transport is deferred; file URIs allow future remote location metadata.

importer_settings contains only a key-pair verification digest and singleton key. It is not a secrets store or preference screen. It protects client-ID/encryption consistency by rejecting the wrong external key pair.

The existing local database is backed up, then a fresh staged database is loaded from the original sample files and validated before replacing the generated database. This intentionally resets development-only version history so all fresh records use readable masks; old history remains available in the private backup.
