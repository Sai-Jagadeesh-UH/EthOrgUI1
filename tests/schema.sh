#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
test -f db/schema.sql || { echo 'FAIL: db/schema.sql is missing'; exit 1; }
database=$(mktemp "${TMPDIR:-/tmp}/ethorg-test.XXXXXX")
trap 'rm -f "$database"' EXIT HUP INT TERM
{ printf ".bail on\n"; cat db/schema.sql; } | sqlite3 -batch "$database"
{ printf ".bail on\nPRAGMA foreign_keys=ON;\n"; cat tests/fixtures.sql; } | sqlite3 -batch "$database"
query() { printf '.bail on\nPRAGMA foreign_keys=ON;\n%s\n' "$1" | sqlite3 -batch "$database"; }
reject() {
    if query "$1" > /dev/null 2>&1; then
        echo "FAIL: accepted $1"; exit 1
    fi
}
test "$(query 'SELECT total_days,home_amount_cents,agency_amount_cents FROM records;')" = '15|196815|192870'
reject "INSERT INTO home_versions(home_id,address) VALUES ('missing','Address');"
reject "INSERT INTO home_versions(home_id,address) VALUES ('home-1','Duplicate');"
reject "UPDATE home_versions SET address='Changed' WHERE home_version_id=1;"
reject "UPDATE client_versions SET county='Changed' WHERE client_version_id=1;"
reject "UPDATE homes SET home_name='Renamed';"
reject "UPDATE programs SET program_name='Renamed';"
reject "UPDATE records SET home_version_id=999;"
reject "UPDATE records SET end_date='2027-02-30';"
reject "UPDATE records SET start_date='2027-01-30';"
reject "UPDATE records SET home_rate_cents=-1;"
reject "UPDATE records SET home_rate_cents=1.25;"
reject "UPDATE records SET is_respite=2;"
reject "DELETE FROM home_versions WHERE home_version_id=1;"
query "BEGIN IMMEDIATE;
UPDATE home_versions SET retired_on=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE home_version_id=1;
INSERT INTO home_versions(home_id,address,home_operation) VALUES ('home-1','New address','2509402');
UPDATE client_versions SET retired_on=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE client_version_id=1;
INSERT INTO client_versions(client_id,client_name,client_mask,region,county,referral_source_id)
VALUES ('client-1','Montgomery, Kara','Sample mask','23','New county','ref-1');
COMMIT;"
test "$(query 'SELECT h.address,c.county FROM records r JOIN home_versions h USING(home_version_id) JOIN client_versions c USING(client_version_id);')" = 'Original address|Sample County 01'
test "$(query 'SELECT count(*) FROM home_versions WHERE is_active=1;')" = 1
reject "UPDATE home_versions SET retired_on=NULL WHERE home_version_id=1;"
reject "UPDATE home_versions SET address='Changed' WHERE home_version_id=2;"
reject "BEGIN IMMEDIATE;
UPDATE home_versions SET retired_on=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE home_version_id=2;
INSERT INTO home_versions(home_id,address) VALUES ('missing','Bad');
COMMIT;"
test "$(query 'SELECT is_active FROM home_versions WHERE home_version_id=2;')" = 1
query "UPDATE records SET start_date='2027-02-01',end_date='2027-02-25',home_rate_cents=10229,agency_rate_cents=21959;"
test "$(query 'SELECT total_days,home_amount_cents,agency_amount_cents FROM records;')" = '24|245496|527016'
test -z "$(query 'PRAGMA foreign_key_check;')"
test "$(query 'PRAGMA integrity_check;')" = ok
echo 'PASS: billing, history, constraints, rollback and integrity checks'
