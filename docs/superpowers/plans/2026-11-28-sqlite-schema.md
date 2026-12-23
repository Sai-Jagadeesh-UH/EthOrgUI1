# SQLite schema implementation plan

Goal: deliver the approved versioned design as executable SQL with reproducible checks.

1. Create SQL fixtures and a shell test runner covering sample billing, history preservation, invalid foreign keys, duplicate active versions, immutability and invalid dates/rates. Confirm the schema is initially absent.
2. Implement `db/schema.sql` with identity, version, lookup and record tables, indexes and integrity triggers. Run tests against a temporary SQLite database.
3. Document initialization, per-connection foreign keys, identifier generation, encryption boundaries and atomic version replacement in `README.md`.
4. Create an empty local database from the schema, run integrity checks, and synchronize applicable project notes and requested Markdown into Agentic when filesystem access permits.

Use the SQLite CLI; no Python files, environments or third-party dependencies are needed. Review boundaries: historical details, cents arithmetic, NULL optional operation, strict dates, and transaction rollback on failed replacement.
