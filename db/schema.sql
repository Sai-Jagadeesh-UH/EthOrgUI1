-- Requires SQLite 3.37+ (STRICT tables). Enable foreign_keys on EVERY connection.
PRAGMA foreign_keys = ON;
BEGIN IMMEDIATE;

CREATE TABLE homes (
    home_id TEXT PRIMARY KEY CHECK (length(trim(home_id)) > 0),
    home_name TEXT NOT NULL UNIQUE CHECK (length(trim(home_name)) > 0)
) STRICT;

CREATE TABLE clients (
    client_id TEXT PRIMARY KEY CHECK (length(trim(client_id)) > 0),
    pid_encrypted BLOB NOT NULL CHECK (length(pid_encrypted) > 0)
) STRICT;

CREATE TABLE referral_sources (
    referral_source_id TEXT PRIMARY KEY,
    referral_source_name TEXT NOT NULL UNIQUE CHECK (length(trim(referral_source_name)) > 0)
) STRICT;
CREATE TABLE programs (
    program_id TEXT PRIMARY KEY,
    program_name TEXT NOT NULL UNIQUE CHECK (length(trim(program_name)) > 0)
) STRICT;
CREATE TABLE levels_of_care (
    loc_id TEXT PRIMARY KEY,
    loc_name TEXT NOT NULL UNIQUE CHECK (length(trim(loc_name)) > 0)
) STRICT;
CREATE TABLE case_managers (
    case_manager_id TEXT PRIMARY KEY,
    case_manager_name TEXT NOT NULL CHECK (length(trim(case_manager_name)) > 0)
) STRICT;
CREATE TABLE offices (
    office_id TEXT PRIMARY KEY,
    office_name TEXT NOT NULL UNIQUE CHECK (length(trim(office_name)) > 0)
) STRICT;

CREATE TABLE home_versions (
    home_version_id INTEGER PRIMARY KEY,
    home_id TEXT NOT NULL REFERENCES homes(home_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    address TEXT NOT NULL CHECK (length(trim(address)) > 0),
    home_operation TEXT CHECK (home_operation IS NULL OR length(trim(home_operation)) > 0),
    updated_on TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        CHECK (julianday(updated_on) IS NOT NULL),
    retired_on TEXT CHECK (retired_on IS NULL OR
        (julianday(retired_on) IS NOT NULL AND julianday(retired_on) >= julianday(updated_on))),
    is_active INTEGER GENERATED ALWAYS AS (retired_on IS NULL) STORED
) STRICT;
CREATE UNIQUE INDEX one_active_home_version ON home_versions(home_id) WHERE is_active=1;
CREATE INDEX home_version_history ON home_versions(home_id, home_version_id);

CREATE TABLE client_versions (
    client_version_id INTEGER PRIMARY KEY,
    client_id TEXT NOT NULL REFERENCES clients(client_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    client_name TEXT NOT NULL CHECK (length(trim(client_name)) > 0),
    client_mask TEXT NOT NULL CHECK (length(trim(client_mask)) > 0),
    region TEXT NOT NULL CHECK (length(region) > 0 AND region NOT GLOB '*[^0-9]*'),
    county TEXT NOT NULL CHECK (length(trim(county)) > 0),
    referral_source_id TEXT NOT NULL REFERENCES referral_sources(referral_source_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    updated_on TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
        CHECK (julianday(updated_on) IS NOT NULL),
    retired_on TEXT CHECK (retired_on IS NULL OR
        (julianday(retired_on) IS NOT NULL AND julianday(retired_on) >= julianday(updated_on))),
    is_active INTEGER GENERATED ALWAYS AS (retired_on IS NULL) STORED
) STRICT;
CREATE UNIQUE INDEX one_active_client_version ON client_versions(client_id) WHERE is_active=1;
CREATE INDEX client_version_history ON client_versions(client_id, client_version_id);
CREATE INDEX client_version_referral ON client_versions(referral_source_id);

CREATE TABLE records (
    record_id INTEGER PRIMARY KEY,
    home_version_id INTEGER NOT NULL REFERENCES home_versions(home_version_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    client_version_id INTEGER NOT NULL REFERENCES client_versions(client_version_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    program_id TEXT NOT NULL REFERENCES programs(program_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    loc_id TEXT NOT NULL REFERENCES levels_of_care(loc_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    case_manager_id TEXT NOT NULL REFERENCES case_managers(case_manager_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    office_id TEXT NOT NULL REFERENCES offices(office_id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    reported_age INTEGER NOT NULL CHECK (reported_age BETWEEN 0 AND 130),
    is_respite INTEGER NOT NULL CHECK (is_respite IN (0,1)),
    start_date TEXT NOT NULL CHECK (length(start_date)=10 AND
        coalesce(date(start_date,'+0 days')=start_date,0) AND start_date BETWEEN '0001-01-01' AND '9999-12-31'),
    end_date TEXT NOT NULL CHECK (length(end_date)=10 AND
        coalesce(date(end_date,'+0 days')=end_date,0) AND end_date BETWEEN '0001-01-01' AND '9999-12-31' AND end_date>start_date),
    total_days INTEGER GENERATED ALWAYS AS (CAST(julianday(end_date)-julianday(start_date) AS INTEGER)) STORED,
    home_rate_cents INTEGER NOT NULL CHECK (home_rate_cents>=0),
    agency_rate_cents INTEGER NOT NULL CHECK (agency_rate_cents>=0),
    home_amount_cents INTEGER GENERATED ALWAYS AS (total_days*home_rate_cents) STORED
        CHECK (typeof(home_amount_cents)='integer'),
    agency_amount_cents INTEGER GENERATED ALWAYS AS (total_days*agency_rate_cents) STORED
        CHECK (typeof(agency_amount_cents)='integer'),
    created_on TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
) STRICT;
CREATE INDEX records_home_period ON records(home_version_id,start_date);
CREATE INDEX records_client_period ON records(client_version_id,start_date);
CREATE INDEX records_program ON records(program_id);
CREATE INDEX records_loc ON records(loc_id);
CREATE INDEX records_case_manager ON records(case_manager_id);
CREATE INDEX records_office_period ON records(office_id,start_date);

-- Version payloads cannot change, even before a record references them.
-- Retirement is a one-way change; insert a new row for every subsequent version.
CREATE TRIGGER home_version_immutable BEFORE UPDATE ON home_versions
WHEN NEW.home_version_id IS NOT OLD.home_version_id
  OR NEW.home_id IS NOT OLD.home_id
  OR NEW.address IS NOT OLD.address
  OR NEW.home_operation IS NOT OLD.home_operation
  OR NEW.updated_on IS NOT OLD.updated_on
  OR (OLD.retired_on IS NOT NULL AND NEW.retired_on IS NOT OLD.retired_on)
BEGIN SELECT RAISE(ABORT,'Home versions are immutable except for initial retirement'); END;
CREATE TRIGGER client_version_immutable BEFORE UPDATE ON client_versions
WHEN NEW.client_version_id IS NOT OLD.client_version_id
  OR NEW.client_id IS NOT OLD.client_id
  OR NEW.client_name IS NOT OLD.client_name
  OR NEW.client_mask IS NOT OLD.client_mask
  OR NEW.region IS NOT OLD.region
  OR NEW.county IS NOT OLD.county
  OR NEW.referral_source_id IS NOT OLD.referral_source_id
  OR NEW.updated_on IS NOT OLD.updated_on
  OR (OLD.retired_on IS NOT NULL AND NEW.retired_on IS NOT OLD.retired_on)
BEGIN SELECT RAISE(ABORT,'Client versions are immutable except for initial retirement'); END;

-- Shared labels are historical data too. Insert a new identity for a new label.
CREATE TRIGGER homes_immutable BEFORE UPDATE ON homes
BEGIN SELECT RAISE(ABORT,'Home identities are immutable'); END;
CREATE TRIGGER clients_identity_immutable BEFORE UPDATE OF client_id ON clients
WHEN NEW.client_id IS NOT OLD.client_id
BEGIN SELECT RAISE(ABORT,'Client identifiers are immutable'); END;
CREATE TRIGGER referral_sources_immutable BEFORE UPDATE ON referral_sources
BEGIN SELECT RAISE(ABORT,'Referral source identities are immutable'); END;
CREATE TRIGGER programs_immutable BEFORE UPDATE ON programs
BEGIN SELECT RAISE(ABORT,'Program identities are immutable'); END;
CREATE TRIGGER levels_of_care_immutable BEFORE UPDATE ON levels_of_care
BEGIN SELECT RAISE(ABORT,'Level of care identities are immutable'); END;
CREATE TRIGGER case_managers_immutable BEFORE UPDATE ON case_managers
BEGIN SELECT RAISE(ABORT,'Case manager identities are immutable'); END;
CREATE TRIGGER offices_immutable BEFORE UPDATE ON offices
BEGIN SELECT RAISE(ABORT,'Office identities are immutable'); END;
PRAGMA user_version = 1;
COMMIT;
