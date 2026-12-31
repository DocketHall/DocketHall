"""Dates that were once kept as text: what an upgrade and an older backup make of them."""
import pytest

from app import registry, tenancy
from app.setup import startup
from app.db import pool
from app.migrations import MIGRATIONS
from app.schema_changes.text_to_dates import TextToDates
from tests.support.backup import download_archive, rebuild, restore, rows
from tests.support.payments import ok, sql

SLUG, SCHEMA = "dated", "tenant_dated"
CHANGES = [m for m in (*MIGRATIONS, *registry.module_migrations()) if isinstance(m, TextToDates)]
COLUMNS = [column for change in CHANGES for column in change.columns]


def _change_of(table):
    return next(change for change in CHANGES if table in {name for name, _ in change.columns})


@pytest.fixture()
def older(api_client):
    """The connection to a city whose dates are still text."""
    sql(f"CREATE SCHEMA {SCHEMA}")
    startup.bootstrap_tenant_schema(SLUG, SCHEMA)
    with tenancy.tenant_context(SLUG, SCHEMA), pool.connection() as conn:
        for change in CHANGES:
            change.make_way(conn)
        yield conn


def _bill(conn, number, due):
    conn.execute("INSERT INTO municipal_bills (reference_number, due_date) VALUES (%s, %s)", (number, due))


def _record(conn, number, expires, *, comes_off):
    conn.execute(
        "INSERT INTO repository_documents (doc_number, title, expiration_date, is_public, auto_unpublish_on_expire) "
        "VALUES (%s, 'Lease', %s, TRUE, %s)", (number, expires, comes_off),
    )


def test_every_text_date_becomes_a_date_that_may_be_missing(older):
    for change in CHANGES:
        change.apply(older)
        change.apply(older)  # once more changes nothing
    found = older.execute(
        "SELECT table_name, column_name FROM information_schema.columns "
        "WHERE table_schema = %s AND data_type = 'date' AND is_nullable = 'YES' AND column_default IS NULL", (SCHEMA,),
    ).fetchall()
    assert len(COLUMNS) == 15 and set(COLUMNS) <= {tuple(row) for row in found}


def test_readable_dates_are_kept_and_the_rest_is_named_before_the_upgrade(older):
    change = _change_of("municipal_bills")
    for number, due in (("A", "2027-03-05"), ("B", " 3/5/2027 "), ("C", ""), ("D", "next month"), ("E", "2027-02-30")):
        _bill(older, number, due)
    ids = {row["reference_number"]: row["id"] for row in older.execute("SELECT id, reference_number FROM municipal_bills").fetchall()}
    assert change.check(older) == [
        f"municipal_bills {ids['D']}: due_date is 'next month', which is not a date",
        f"municipal_bills {ids['E']}: due_date is '2027-02-30', which is not a date",
    ]
    change.apply(older)
    kept = {row["reference_number"]: str(row["due_date"]) for row in older.execute("SELECT * FROM municipal_bills").fetchall()}
    assert kept == {"A": "2027-03-05", "B": "2027-03-05", "C": "None", "D": "None", "E": "None"}
    said = older.execute("SELECT target_id, summary FROM core_audit_log WHERE action = 'system.removed_unreadable_date' ORDER BY id").fetchall()
    assert [tuple(row) for row in said] == [
        (str(ids["D"]), "Removed 'next month' from due_date: it is not a date"),
        (str(ids["E"]), "Removed '2027-02-30' from due_date: it is not a date"),
    ]
    assert change.check(older) == []


def test_a_record_that_was_to_come_off_the_site_stays_hidden_without_a_readable_day(older):
    _record(older, "HIDDEN", "when sold", comes_off=True)
    _record(older, "SHOWN", "when sold", comes_off=False)
    _record(older, "DATED", "2099-01-01", comes_off=True)
    _change_of("repository_documents").apply(older)
    public = older.execute("SELECT doc_number FROM repository_documents WHERE is_public ORDER BY doc_number").fetchall()
    assert [row["doc_number"] for row in public] == ["DATED", "SHOWN"]


def _as_before(archive):
    """The backup as the version before these migrations made it."""
    versions = {change.version for change in CHANGES}
    tables = {"schema_migrations": [row for row in rows(archive, "schema_migrations") if row["version"] not in versions]}
    for table, column in COLUMNS:
        tables.setdefault(table, rows(archive, table))
        for row in tables[table]:
            row[column] = row[column] or ""
    return rebuild(archive, tables=tables)


def test_a_backup_from_before_restores_its_dates(admin_client):
    sql("INSERT INTO municipal_bills (reference_number, due_date) VALUES ('DUE', '2027-03-05'), ('OPEN', NULL)")
    sql("INSERT INTO permits (permit_number) VALUES ('P-1')")
    sql("INSERT INTO permit_inspections (permit_id, inspection_type, scheduled_date) SELECT id, 'Final', '2027-04-06' FROM permits")
    sql("INSERT INTO complaints (complaint_number, conduct_description, reinspection_date) VALUES ('C-1', 'Weeds', '2027-05-07')")
    archive = _as_before(download_archive(admin_client))
    sql("DELETE FROM municipal_bills")
    ok(restore(admin_client, archive))
    assert sql("SELECT due_date::text FROM municipal_bills WHERE reference_number = 'DUE'") == ("2027-03-05",)
    assert sql("SELECT due_date FROM municipal_bills WHERE reference_number = 'OPEN'") == (None,)
    assert sql("SELECT scheduled_date::text FROM permit_inspections") == ("2027-04-06",)
    assert sql("SELECT reinspection_date::text FROM complaints") == ("2027-05-07",)
