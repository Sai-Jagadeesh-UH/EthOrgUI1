# PID-only client identity and migration

The user selected PID alone as the client identifier input so corrected names remain part of the same client's history. HMAC-SHA-256 over the domain-separated JSON array `["client", pid_string]` uses the existing identity key. Leading zeros remain significant. A corrected PID is outside this identity-preserving workflow because PID is assumed unique and stable.

Fresh imports use PID-only IDs. Existing schema-v2 databases migrate automatically after key-pair verification and before file replay checks, within the same transaction as selected imports. The migration decrypts/authenticates all existing PIDs, validates numeric strings, groups identities by their new IDs and checks target-ID collisions before writes. It inserts the new parent identities using existing authenticated ciphertext, redirects version ownership and removes obsolete parent identities.

Legacy aliases sharing a PID merge without changing snapshot IDs or payloads. Among active aliases, the latest `updated_on` observation wins, with highest client-version ID breaking ties. Other active aliases retire at that observation timestamp. Already retired versions remain unchanged. Billing records and source provenance retain their original values and references; this migration does not deduplicate billing records.

Normal snapshot immutability is temporarily relaxed by dropping only the client-version immutability trigger inside the transaction; its original SQL definition is restored before commit. Foreign keys remain enabled. Errors roll back changes to identities, active states, trigger definitions, imports and the schema version. A successful migration sets `PRAGMA user_version=3`, keeping thirteen tables and the existing keys. Replaying old files then skips their data normally.

Alternatives rejected: changing ID generation without migrating would strand old clients and create duplicates; rewriting historical names would erase the original details; rebuilding record/version tables would unnecessarily change more data. Client masks remain name-based and versioned, so a corrected name gets a new mask while old records keep their former name and mask.

Before upgrading the local database, create a private backup using SQLite's backup API. Validate against the backup that records, version IDs/payloads and source provenance remain intact, PID-only IDs match decrypted stored PIDs, foreign keys are valid and repeat import adds no records.
