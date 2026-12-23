# SQLite service records design

Approved direction: preserve the original home and client details on historical records using separate identity and version tables.

Homes and clients have stable application-generated text identifiers. Their version rows have integer primary keys; service records reference these version keys. At most one version per identity is active. Versions are immutable except for a one-way retirement timestamp. An import compares the current version, does nothing for identical details, or retires and replaces it atomically.

Programs, levels of care, case managers, offices and referral sources are shared lookup tables. Lookup names and home names are immutable to prevent changes to historical reports; changed labels require a new identity. Clients retain encrypted PID bytes on the identity, with name and deterministic display mask on the version. Encryption and keyed identifier generation are application responsibilities, not SQL functions. Names alone cannot distinguish different people with identical names; the importer must resolve such collisions.

Records store reported age and respite status, ISO dates with exclusive end dates, and integer daily rates in cents. Duration and amounts are generated from dates and rates, matching the supplied examples. Missing operation values are NULL. Authorization columns are omitted. Office is required explicitly: the sample office differs from the proposed Houston default.

Alternatives considered: updating identity rows in place loses historical detail; copying all labels onto every record duplicates information. Version references provide stable history with shared data.

Version timestamps describe database observation and retirement, not the service dates or a claim of when a real-world change took effect. This schema does not implement an importer, encryption, file encryption, access control or automatic matching of renamed entities.
