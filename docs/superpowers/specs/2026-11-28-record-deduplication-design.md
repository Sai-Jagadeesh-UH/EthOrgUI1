# Record-level deduplication and billing updates

The user requested no duplicate records on repeated drops or updated exports containing prior rows plus new rows. In an explicit clarification they selected updating the existing record when a previously seen service has changed rates/amounts.

A service key is a domain-separated keyed SHA-256 digest over stable home ID, PID-based client ID, program ID, LOC ID, office ID, respite flag and ISO start/end dates. Filenames, byte layout, ordering, mutable home/client version keys and billing values are excluded. Different key fields denote distinct services. This is the agreed business identity in the absence of a source record ID.

Unchanged rows reuse the canonical record. Changed rates, reported age and case manager update it in place; generated amounts recalculate. Existing home/client snapshot references stay fixed. New profile details may create active versions, while repeated original-profile rows do not restore old active details. New service keys insert records. Input order resolves conflicting values; exact-file replay remains skipped.

Schema v5 adds records.record_key with a unique index and required-value triggers. record_sources becomes many-to-one with records, preserving every processed source row. source_imports.row_count remains the number of source rows, not inserted records. Archives remain exact originals; record billing values represent latest accepted values, without an additional billing audit table.

The transactional migration derives keys from existing joined identities. Legacy duplicates merge into the earliest record ID, taking billing attributes from the latest inserted duplicate. All source links are reassigned; duplicate record rows are removed while entity versions stay intact. Any batch failure rolls back schema, merge and billing updates together.

Validation covers appended files, repeated rows within files, reformatted/reordered exports, in-place rate updates, retained history, old-profile replay protection, distinct periods/LOCs, uniqueness enforcement, rollback and legacy duplicate cleanup. No source files or records are preloaded into the user's database during rollout.
