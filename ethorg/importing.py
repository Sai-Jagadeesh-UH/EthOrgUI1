"""Transactional CSV importer for EthORG's versioned SQLite schema."""

import base64
import csv
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import sqlite3
import stat
import sys
import tempfile
import unicodedata
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from .key_permissions import restrict_windows_key

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
MAX_INT = 2**63 - 1
HEADERS = (
    "Home",
    "Operation",
    "Address",
    "Client",
    "Programs",
    "Age",
    "Office",
    "County",
    "Referral Source",
    "PID",
    "Region",
    "Respite",
    "Case Manager",
    "ASFC Authorization",
    "OOHM Authorization",
    "LOC",
    "From",
    "To",
    "Days",
    "Home Rate",
    "Home Amount",
    "Agency Rate",
    "Agency Amount",
)
LOOKUPS = {
    "home": ("homes", "home_id", "home_name"),
    "program": ("programs", "program_id", "program_name"),
    "loc": ("levels_of_care", "loc_id", "loc_name"),
    "case-manager": ("case_managers", "case_manager_id", "case_manager_name"),
    "office": ("offices", "office_id", "office_name"),
    "referral": ("referral_sources", "referral_source_id", "referral_source_name"),
}


class ImportFailure(ValueError):
    """A user-facing failure that does not include sensitive input values."""


def clean(value):
    return " ".join(unicodedata.normalize("NFKC", value).split())


def canonical(value):
    return clean(value).casefold()


def encoded(parts):
    return json.dumps(parts, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def mask_word(word, reveal_last=False):
    if len(word) == 1:
        return "*"
    if reveal_last and len(word) > 2:
        return word[0].upper() + "*" * (len(word) - 2) + word[-1].lower()
    return word[0].upper() + "*" * (len(word) - 1)


@dataclass(frozen=True, repr=False)
class Keyring:
    fernet_key: bytes
    identity_key: bytes

    @classmethod
    def generate(cls, path):
        path = Path(path).expanduser().resolve()
        if path.is_relative_to(ROOT):
            raise ImportFailure("Key file must be outside the repository")
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        content = {
            "version": 1,
            "fernet_key": Fernet.generate_key().decode("ascii"),
            "identity_key": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(
                "ascii"
            ),
        }
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as target:
            if os.name == "nt":
                restrict_windows_key(path)
            json.dump(content, target)
            target.write("\n")

    @classmethod
    def load(cls, path):
        path = Path(path).expanduser()
        if path.resolve().is_relative_to(ROOT):
            raise ImportFailure("Key file must be outside the repository")
        try:
            if path.is_symlink():
                raise ImportFailure("Key file must not be a symbolic link")
            if os.name == "nt":
                restrict_windows_key(path)
            descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
            with os.fdopen(descriptor, "r", encoding="utf-8") as source:
                info = os.fstat(source.fileno())
                if not stat.S_ISREG(info.st_mode) or (
                    os.name != "nt"
                    and (info.st_uid != os.getuid() or info.st_mode & 0o077)
                ):
                    raise ImportFailure(
                        "Key file ownership/permissions must be private (chmod 600)"
                    )
                data = json.loads(source.read(4096))
            if data["version"] != 1:
                raise ValueError
            fernet = data["fernet_key"].encode("ascii")
            identity = base64.b64decode(
                data["identity_key"], altchars=b"-_", validate=True
            )
            if len(identity) != 32:
                raise ValueError
            Fernet(fernet)
            return cls(fernet, identity)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            if isinstance(error, ImportFailure):
                raise
            raise ImportFailure("Cannot load valid private key file") from None

    def identifier(self, namespace, *values):
        # Domain separation and JSON arrays prevent ambiguous name/PID concatenation.
        digest = hmac.digest(
            self.identity_key, encoded([namespace, *map(canonical, values)]), "sha256"
        )
        return f"{namespace}_{digest.hex()}"

    def mask(self, name):
        surname, comma, given = clean(name).partition(",")
        surname = re.sub(r"[^\W\d_]+", lambda match: mask_word(match[0]), surname)
        if not comma:
            return surname
        given = re.sub(
            r"[^\W\d_]+",
            lambda match: mask_word(match[0], reveal_last=True),
            given.strip(),
        )
        return f"{surname.rstrip()}, {given}"

    def encrypt_pid(self, pid):
        return b"fernet-v1:" + Fernet(self.fernet_key).encrypt(pid.encode("ascii"))

    def decrypt_pid(self, ciphertext):
        if not ciphertext.startswith(b"fernet-v1:"):
            raise InvalidToken
        return (
            Fernet(self.fernet_key)
            .decrypt(ciphertext[len(b"fernet-v1:") :])
            .decode("ascii")
        )

    def check(self):
        return hmac.digest(
            self.identity_key, b"ethorg-key-check-v1:" + self.fernet_key, "sha256"
        ).hex()


@dataclass(frozen=True)
class ImportResult:
    imported_files: int
    skipped_files: int
    inserted_records: int
    updated_records: int = 0
    duplicate_records: int = 0


def integer(value, field, maximum=MAX_INT):
    if not re.fullmatch(r"[0-9]{1,19}", value) or int(value) > maximum:
        raise ImportFailure(f"Invalid {field}")
    return int(value)


def cents(value, field):
    # Bound the length before Decimal arithmetic; reject nonfinite/exponent values.
    if len(value) > 22 or not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", value):
        raise ImportFailure(f"Invalid {field}: expected nonnegative decimal cents")
    result = int(Decimal(value) * 100)
    if result > MAX_INT:
        raise ImportFailure(f"Invalid {field}: exceeds SQLite integer range")
    return result


def service_date(value, field):
    try:
        if not re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", value):
            raise ValueError
        return datetime.strptime(value, "%m/%d/%Y").date()
    except ValueError:
        raise ImportFailure(f"Invalid {field}: expected valid MM/DD/YYYY") from None


def validate(row):
    for field in HEADERS:
        if (
            field not in ("Operation", "ASFC Authorization", "OOHM Authorization")
            and not row[field]
        ):
            raise ImportFailure(f"Missing {field}")
    for field in ("ASFC Authorization", "OOHM Authorization"):
        if row[field]:
            raise ImportFailure(f"Unsupported nonempty {field}")
    for field in ("PID", "Region"):
        if not re.fullmatch(r"[0-9]+", row[field]):
            raise ImportFailure(f"Invalid {field}: expected numeric text")
    age = integer(row["Age"], "Age", 130)
    respite = {"yes": 1, "no": 0}.get(row["Respite"].casefold())
    if respite is None:
        raise ImportFailure("Invalid Respite: expected Yes or No")
    start = service_date(row["From"], "From")
    end = service_date(row["To"], "To")
    days = (end - start).days
    if days <= 0 or days != integer(row["Days"], "Days"):
        raise ImportFailure("Days must equal the positive exclusive date difference")
    rates = []
    for kind in ("Home", "Agency"):
        rate = cents(row[f"{kind} Rate"], f"{kind} Rate")
        amount = cents(row[f"{kind} Amount"], f"{kind} Amount")
        if days * rate != amount:
            raise ImportFailure(f"{kind} Amount does not match Days times rate")
        rates.append(rate)
    return age, respite, start.isoformat(), end.isoformat(), *rates


def prepare_database(connection):
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if version == 0:
        if connection.execute(
            "SELECT 1 FROM sqlite_schema WHERE type='table' LIMIT 1"
        ).fetchone():
            raise ImportFailure("Unrecognized database schema; refusing initialization")
        connection.executescript((ROOT / "db/schema.sql").read_text())
        version = 1
    if version == 1:
        try:
            migration = (ROOT / "db/migrations/002_importer.sql").read_text()
            connection.executescript("BEGIN IMMEDIATE;\n" + migration + "\nCOMMIT;")
        except sqlite3.Error:
            connection.rollback()
            raise
    elif version not in (2, 3, 4, 5):
        raise ImportFailure("Unsupported database schema version")


def bind_keys(connection, keys):
    existing = connection.execute(
        "SELECT key_check FROM importer_settings WHERE singleton=1"
    ).fetchone()
    if existing:
        if not hmac.compare_digest(existing[0], keys.check()):
            raise ImportFailure("Wrong key file for this database")
    else:
        for table in ("clients", "homes", "records", "source_imports"):
            if connection.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
                raise ImportFailure(
                    "Populated database has no importer key binding; explicit migration required"
                )
        connection.execute(
            "INSERT INTO importer_settings VALUES (1,?)", (keys.check(),)
        )


def migrate_client_ids(connection, keys):
    """Rekey v2 clients by PID inside the caller's keyed import transaction."""
    if connection.execute("PRAGMA user_version").fetchone()[0] >= 3:
        return
    groups = {}
    mapping = {}
    for old_id, ciphertext in connection.execute(
        "SELECT client_id,pid_encrypted FROM clients ORDER BY client_id"
    ):
        try:
            pid = keys.decrypt_pid(ciphertext)
            if not re.fullmatch(r"[0-9]+", pid):
                raise InvalidToken
        except (InvalidToken, UnicodeError):
            raise ImportFailure(
                "Cannot migrate: client PID verification failed"
            ) from None
        new_id = keys.identifier("client", pid)
        if new_id in groups and groups[new_id][0] != pid:
            raise ImportFailure("Cannot migrate: client identity collision")
        groups.setdefault(new_id, (pid, []))[1].append((old_id, ciphertext))
        mapping[old_id] = new_id

    # Detect a target ID occupied by an unrelated identity before any writes.
    if any(target in mapping and mapping[target] != target for target in groups):
        raise ImportFailure("Cannot migrate: client identity collision")
    trigger = connection.execute(
        "SELECT sql FROM sqlite_schema WHERE type='trigger' AND name='client_version_immutable'"
    ).fetchone()
    if not trigger:
        raise ImportFailure("Cannot migrate: missing client version integrity trigger")
    # Only the migration may redirect ownership; snapshot payloads and IDs stay intact.
    connection.execute("DROP TRIGGER client_version_immutable")
    for new_id, (_, members) in groups.items():
        if new_id not in mapping:
            connection.execute(
                "INSERT INTO clients VALUES (?,?)", (new_id, members[0][1])
            )
        active = []
        for old_id, _ in members:
            active.extend(
                connection.execute(
                    "SELECT julianday(updated_on),client_version_id,updated_on FROM client_versions "
                    "WHERE client_id=? AND is_active=1",
                    (old_id,),
                ).fetchall()
            )
        if active:
            latest = max(active)
            for _, version_id, _ in active:
                if version_id != latest[1]:
                    connection.execute(
                        "UPDATE client_versions SET retired_on=? WHERE client_version_id=?",
                        (latest[2], version_id),
                    )
        for old_id, _ in members:
            if old_id != new_id:
                connection.execute(
                    "UPDATE client_versions SET client_id=? WHERE client_id=?",
                    (new_id, old_id),
                )
                connection.execute("DELETE FROM clients WHERE client_id=?", (old_id,))
    connection.execute(trigger[0])
    if connection.execute("PRAGMA foreign_key_check").fetchone():
        raise ImportFailure("Cannot migrate: foreign key integrity check failed")
    connection.execute("PRAGMA user_version=3")


def lookup(connection, keys, kind, name):
    table, id_column, name_column = LOOKUPS[kind]
    identity = keys.identifier(kind, name)
    existing = connection.execute(
        f"SELECT {name_column} FROM {table} WHERE {id_column}=?", (identity,)
    ).fetchone()
    if existing:
        if canonical(existing[0]) != canonical(name):
            raise ImportFailure("Identity collision; manual review required")
    else:
        connection.execute(
            f"INSERT INTO {table}({id_column},{name_column}) VALUES (?,?)",
            (identity, name),
        )
    return identity


def version(connection, table, identity_column, identity, payload):
    key_column = "home_version_id" if table == "home_versions" else "client_version_id"
    columns = list(payload)
    active = connection.execute(
        f"SELECT {key_column},{','.join(columns)} FROM {table} WHERE {identity_column}=? AND is_active=1",
        (identity,),
    ).fetchone()
    if active and tuple(active[1:]) == tuple(payload.values()):
        return active[0]
    if active:
        connection.execute(
            f"UPDATE {table} SET retired_on=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE {key_column}=?",
            (active[0],),
        )
    fields = [identity_column, *columns]
    cursor = connection.execute(
        f"INSERT INTO {table}({','.join(fields)}) VALUES ({','.join('?' for _ in fields)})",
        (identity, *payload.values()),
    )
    return cursor.lastrowid


def refresh_client_masks(connection, keys):
    columns = ("client_name", "client_mask", "region", "county", "referral_source_id")
    active = connection.execute(
        f"SELECT client_id,{','.join(columns)} FROM client_versions WHERE is_active=1"
    ).fetchall()
    for client_id, *values in active:
        payload = dict(zip(columns, values, strict=True))
        readable = keys.mask(payload["client_name"])
        if payload["client_mask"] != readable:
            payload["client_mask"] = readable
            version(connection, "client_versions", "client_id", client_id, payload)


def service_key(keys, home, client, program, loc, office, respite, start, end):
    return keys.identifier(
        "record", home, client, program, loc, office, str(respite), start, end
    )


def migrate_record_identity(connection, keys):
    if connection.execute("PRAGMA user_version").fetchone()[0] >= 5:
        return
    connection.execute("ALTER TABLE records ADD COLUMN record_key TEXT")
    # A service can occur in many files/rows; keep every source reference.
    connection.execute("""CREATE TABLE record_sources_v5 (
        source_digest TEXT NOT NULL REFERENCES source_imports(source_digest) ON DELETE RESTRICT,
        source_line INTEGER NOT NULL CHECK(source_line>=2),
        record_id INTEGER NOT NULL REFERENCES records(record_id) ON DELETE RESTRICT,
        PRIMARY KEY(source_digest,source_line)
    ) STRICT""")
    connection.execute("INSERT INTO record_sources_v5 SELECT * FROM record_sources")
    connection.execute("DROP TABLE record_sources")
    connection.execute("ALTER TABLE record_sources_v5 RENAME TO record_sources")
    connection.execute(
        "CREATE INDEX record_sources_record ON record_sources(record_id)"
    )
    rows = connection.execute("""SELECT r.record_id,h.home_id,c.client_id,
        r.program_id,r.loc_id,r.office_id,r.is_respite,r.start_date,r.end_date,
        r.reported_age,r.case_manager_id,r.home_rate_cents,r.agency_rate_cents
        FROM records r JOIN home_versions h USING(home_version_id)
        JOIN client_versions c USING(client_version_id) ORDER BY r.record_id""").fetchall()
    seen = {}
    for record_id, *values in rows:
        identity = service_key(keys, *values[:8])
        if identity in seen:
            original_id = seen[identity]
            # Latest previously inserted billing values win; retain the original snapshot.
            connection.execute(
                """UPDATE records SET reported_age=?,case_manager_id=?,
                home_rate_cents=?,agency_rate_cents=? WHERE record_id=?""",
                (*values[8:], original_id),
            )
            connection.execute(
                "UPDATE record_sources SET record_id=? WHERE record_id=?",
                (original_id, record_id),
            )
            connection.execute("DELETE FROM records WHERE record_id=?", (record_id,))
        else:
            seen[identity] = record_id
            connection.execute(
                "UPDATE records SET record_key=? WHERE record_id=?",
                (identity, record_id),
            )
    connection.execute(
        "CREATE UNIQUE INDEX records_service_identity ON records(record_key)"
    )
    for event in ("INSERT", "UPDATE OF record_key"):
        suffix = "insert" if event == "INSERT" else "update"
        connection.execute(f"""CREATE TRIGGER record_key_required_{suffix} BEFORE {event} ON records
            WHEN NEW.record_key IS NULL OR length(NEW.record_key)=0
            BEGIN SELECT RAISE(ABORT,'Record identity is required'); END""")
    if connection.execute("PRAGMA foreign_key_check").fetchone():
        raise ImportFailure("Record deduplication migration failed integrity check")
    connection.execute("PRAGMA user_version=5")


def insert_row(connection, keys, row):
    record_values = validate(row)
    home_id = lookup(connection, keys, "home", row["Home"])
    client_id = keys.identifier("client", row["PID"])
    existing = connection.execute(
        "SELECT pid_encrypted FROM clients WHERE client_id=?", (client_id,)
    ).fetchone()
    if existing:
        try:
            if keys.decrypt_pid(existing[0]) != row["PID"]:
                raise InvalidToken
        except (InvalidToken, UnicodeError):
            raise ImportFailure(
                "Client ciphertext/identity verification failed"
            ) from None
    else:
        connection.execute(
            "INSERT INTO clients VALUES (?,?)",
            (client_id, keys.encrypt_pid(row["PID"])),
        )
    referral = lookup(connection, keys, "referral", row["Referral Source"])
    related = [
        lookup(connection, keys, kind, row[field])
        for kind, field in (
            ("program", "Programs"),
            ("loc", "LOC"),
            ("case-manager", "Case Manager"),
            ("office", "Office"),
        )
    ]
    age, respite, start, end, home_rate, agency_rate = record_values
    program, loc, manager, office = related
    identity = service_key(
        keys, home_id, client_id, program, loc, office, respite, start, end
    )
    cursor = connection.execute(
        """SELECT r.*, h.address AS saved_address,
        h.home_operation AS saved_operation,c.client_name AS saved_name,
        c.region AS saved_region,c.county AS saved_county,c.referral_source_id AS saved_referral
        FROM records r JOIN home_versions h USING(home_version_id)
        JOIN client_versions c USING(client_version_id) WHERE r.record_key=?""",
        (identity,),
    )
    saved = cursor.fetchone()
    saved = (
        dict(zip((item[0] for item in cursor.description), saved, strict=True))
        if saved
        else None
    )
    home_payload = {
        "address": row["Address"],
        "home_operation": row["Operation"] or None,
    }
    client_payload = {
        "client_name": row["Client"],
        "client_mask": keys.mask(row["Client"]),
        "region": row["Region"],
        "county": row["County"],
        "referral_source_id": referral,
    }
    home_changed = not saved or (row["Address"], row["Operation"] or None) != (
        saved["saved_address"],
        saved["saved_operation"],
    )
    client_changed = not saved or (
        row["Client"],
        row["Region"],
        row["County"],
        referral,
    ) != (
        saved["saved_name"],
        saved["saved_region"],
        saved["saved_county"],
        saved["saved_referral"],
    )
    home_version = (
        version(connection, "home_versions", "home_id", home_id, home_payload)
        if home_changed
        else saved["home_version_id"]
    )
    client_version = (
        version(connection, "client_versions", "client_id", client_id, client_payload)
        if client_changed
        else saved["client_version_id"]
    )
    if saved:
        billing = (age, manager, home_rate, agency_rate)
        changed = billing != tuple(
            saved[field]
            for field in (
                "reported_age",
                "case_manager_id",
                "home_rate_cents",
                "agency_rate_cents",
            )
        )
        if changed:
            connection.execute(
                """UPDATE records SET reported_age=?,case_manager_id=?,
                home_rate_cents=?,agency_rate_cents=? WHERE record_id=?""",
                (*billing, saved["record_id"]),
            )
        return saved["record_id"], False, changed
    cursor = connection.execute(
        "INSERT INTO records(home_version_id,client_version_id,program_id,loc_id,case_manager_id,office_id,"
        "reported_age,is_respite,start_date,end_date,home_rate_cents,agency_rate_cents,record_key) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (home_version, client_version, *related, *record_values, identity),
    )
    return cursor.lastrowid, True, False


def archive_source(contents, digest, archive_dir):
    """Publish an exact private copy without overwriting an existing archive."""
    temporary = None
    try:
        archive_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        target = archive_dir / f"{digest}.csv"
        if not target.exists():
            with tempfile.NamedTemporaryFile(
                dir=archive_dir, prefix=".staging-", delete=False
            ) as output:
                temporary = Path(output.name)
                output.write(contents)
                output.flush()
                os.fsync(output.fileno())
            try:
                os.link(temporary, target)
            except FileExistsError:
                pass
        if target.is_symlink() or target.read_bytes() != contents:
            raise ImportFailure("Source archive mismatch; refusing to overwrite")
        target.chmod(0o600)
        return target.as_uri()
    except OSError:
        raise ImportFailure("Cannot create or verify local source archive") from None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def import_file(connection, path, keys, archive_dir):
    try:
        contents = path.read_bytes()
        text = contents.decode("utf-8-sig")
    except (OSError, UnicodeError):
        raise ImportFailure(f"{path.name}: cannot read UTF-8 CSV") from None
    digest = keys.identifier("source-file", hashlib.sha256(contents).hexdigest())
    if connection.execute(
        "SELECT 1 FROM source_imports WHERE source_digest=?", (digest,)
    ).fetchone():
        uri = archive_source(contents, digest, archive_dir)
        connection.execute(
            "UPDATE source_imports SET archive_uri=? WHERE source_digest=?",
            (uri, digest),
        )
        return None
    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    line = 1
    try:
        if (
            reader.fieldnames is None
            or len(reader.fieldnames) != len(HEADERS)
            or set(reader.fieldnames) != set(HEADERS)
        ):
            raise ImportFailure("CSV headers must match the documented 23 columns")
        connection.execute(
            "INSERT INTO source_imports(source_digest,source_name,row_count) VALUES (?,?,0)",
            (digest, path.name),
        )
        count = inserted = updated = duplicates = 0
        for raw in reader:
            line = reader.line_num
            if None in raw or any(value is None for value in raw.values()):
                raise ImportFailure("CSV row has the wrong number of fields")
            row = {field: clean(value) for field, value in raw.items()}
            if not any(row.values()):
                continue
            record_id, is_new, is_updated = insert_row(connection, keys, row)
            inserted += is_new
            updated += is_updated
            duplicates += not is_new and not is_updated
            connection.execute(
                "INSERT INTO record_sources VALUES (?,?,?)", (digest, line, record_id)
            )
            count += 1
        if not count:
            raise ImportFailure("CSV contains no service rows")
        uri = archive_source(contents, digest, archive_dir)
        connection.execute(
            "UPDATE source_imports SET row_count=?,archive_uri=? WHERE source_digest=?",
            (count, uri, digest),
        )
        return inserted, updated, duplicates
    except ImportFailure as error:
        raise ImportFailure(f"{path.name}: line {line}: {error}") from None
    except csv.Error:
        raise ImportFailure(
            f"{path.name}: line {reader.line_num}: malformed CSV"
        ) from None
    except (sqlite3.Error, OverflowError):
        raise ImportFailure(
            f"{path.name}: line {line}: database constraint or identity conflict"
        ) from None


def import_files(database, paths, keys, *, archive_dir=None):
    if not paths:
        raise ImportFailure("Select at least one CSV file")
    database = Path(database).expanduser()
    archive_dir = (
        Path(archive_dir or database.parent / "archive").expanduser().resolve()
    )
    database.parent.mkdir(parents=True, exist_ok=True)
    # The database still contains names and addresses, so restrict filesystem access.
    try:
        descriptor = os.open(database, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        pass
    else:
        os.close(descriptor)
    database.chmod(0o600)
    with closing(sqlite3.connect(database, isolation_level=None)) as connection:
        connection.execute("PRAGMA foreign_keys=ON")
        prepare_database(connection)
        connection.execute("BEGIN IMMEDIATE")
        try:
            bind_keys(connection, keys)
            migrate_client_ids(connection, keys)
            if connection.execute("PRAGMA user_version").fetchone()[0] == 3:
                connection.execute(
                    "ALTER TABLE source_imports ADD COLUMN archive_uri TEXT"
                )
                connection.execute("PRAGMA user_version=4")
            refresh_client_masks(connection, keys)
            migrate_record_identity(connection, keys)
            imported = skipped = total = updated = duplicates = 0
            for path in paths:
                count = import_file(connection, Path(path), keys, archive_dir)
                if count is None:
                    skipped += 1
                else:
                    imported += 1
                    total += count[0]
                    updated += count[1]
                    duplicates += count[2]
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
    return ImportResult(imported, skipped, total, updated, duplicates)
