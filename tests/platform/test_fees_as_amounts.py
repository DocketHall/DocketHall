"""Booking fees that were once kept as text: what an upgrade and an older backup make of them."""
import pytest

from app import registry, tenancy
from app.db import pool
from app.modules.reservations.booking_fees import read_old_fee
from app.setup import startup
from tests.support.backup import download_archive, rebuild, restore, rows
from tests.support.payments import make_registration, make_reservation, ok, sql

SLUG, SCHEMA = "charged", "tenant_charged"
[CHANGE] = [m for m in registry.module_migrations() if m.name == "fees_as_amounts"]


@pytest.fixture()
def older(api_client):
    """The connection to a city whose booking fees are still text."""
    sql(f"CREATE SCHEMA {SCHEMA}")
    startup.bootstrap_tenant_schema(SLUG, SCHEMA)
    with tenancy.tenant_context(SLUG, SCHEMA), pool.connection() as conn:
        CHANGE.make_way(conn)
        conn.execute("ALTER TABLE reservable_facilities DROP COLUMN hour_rounding")
        yield conn


@pytest.mark.parametrize(("text", "fee", "deposit", "words"), [
    ("$80.00", 8000, 0, ""), ("80", 8000, 0, ""), ("", 0, 0, ""), ("Free", 0, 0, ""), ("no charge", 0, 0, ""),
    ("$75.00 + $100.00 deposit", 7500, 10000, ""), ("$0.00 + $50.00 deposit", 0, 5000, ""),
    ("See the clerk", 0, 0, "See the clerk"),
    ("$80 (members half)", 8000, 0, "$80 (members half)"),
    ("$120 + $3,500 refundable escrow", 362000, 0, "$120 + $3,500 refundable escrow"),
])
def test_an_old_fee_keeps_the_amount_it_charged(text, fee, deposit, words):
    old = read_old_fee(text)
    assert (old.fee_cents, old.deposit_cents, old.words) == (fee, deposit, words)


def test_the_prices_and_bookings_of_an_older_city(older):
    hall = older.execute(
        "INSERT INTO reservable_facilities (name, daily_fee, hourly_fee, deposit_amount, rules) "
        "VALUES ('Hall', '$200 per day', '$25', '100', 'No glitter') RETURNING id").fetchone()["id"]
    older.execute("INSERT INTO reservable_facilities (name, daily_fee, hourly_fee, deposit_amount) VALUES ('Barn', 'Call us', '', '$100 refundable')")
    older.execute("INSERT INTO facility_reservations (reservation_number, facility_id, facility_name, event_date, requester_name, fee_amount) "
                  "VALUES ('R-1', %s, 'Hall', '2031-05-01', 'Pat', '$200.00 + $100.00 deposit'), "
                  "('R-2', %s, 'Hall', '2031-05-02', 'Pat', 'See the clerk')", (hall, hall))
    camp = older.execute("INSERT INTO recreation_programs (title, start_date, fee_amount) VALUES ('Camp', '2031-06-01', '$25 (members $20)') RETURNING id").fetchone()["id"]
    older.execute("INSERT INTO program_registrations (registration_number, program_id, participant_name, fee_amount) VALUES ('G-1', %s, 'Kid', '$25.00'), "
                  "('G-2', %s, 'Kid', '$30.00 + $5.00 deposit')", (camp, camp))
    older.execute("INSERT INTO recreation_programs (title, start_date, fee_amount) VALUES ('Swim', '2031-06-01', '10')")

    CHANGE.apply(older)
    # Once more changes nothing, also while another city on the server has yet to change.
    older.execute("CREATE SCHEMA not_changed_yet")
    older.execute("CREATE TABLE not_changed_yet.facility_reservations (fee_amount TEXT)")
    CHANGE.apply(older)
    older.execute("DROP SCHEMA not_changed_yet CASCADE")

    halls = older.execute("SELECT daily_fee, hourly_fee, hour_rounding, deposit_amount, rules FROM reservable_facilities ORDER BY id").fetchall()
    assert [tuple(row) for row in halls] == [
        ("$200.00", "$25.00 per hour", "exact", "$100.00", "No glitter"),
        ("$0.00", "", "exact", "$100.00", "Daily fee: Call us\nDeposit: $100 refundable"),
    ]
    booked = older.execute("SELECT fee_cents, deposit_cents, fee_note FROM facility_reservations ORDER BY id").fetchall()
    assert [tuple(row) for row in booked] == [(20000, 10000, ""), (0, 0, "See the clerk")]
    program, swim = older.execute("SELECT fee_amount, fee_note FROM recreation_programs ORDER BY id").fetchall()
    assert tuple(swim) == ("$10.00", "")
    assert program["fee_note"] == "$25 (members $20)" and program["fee_amount"].startswith("$")
    places = older.execute("SELECT fee_cents, fee_note FROM program_registrations ORDER BY id").fetchall()
    assert [tuple(place) for place in places] == [(2500, ""), (3500, "")]
    said = older.execute("SELECT summary FROM core_audit_log WHERE action = 'system.changed_unreadable_fee' ORDER BY id").fetchall()
    assert [row["summary"] for row in said][:2] == [
        "Changed daily_fee from 'Call us' to '$0.00', the amount it charged",
        "Changed deposit_amount from '$100 refundable' to '$100.00', the amount it charged",
    ]


def test_a_backup_from_before_restores_its_fees(admin_client, anon_client):
    make_reservation(fee_cents=1)
    make_registration(admin_client, anon_client)
    archive = download_archive(admin_client)
    tables = {"schema_migrations": [row for row in rows(archive, "schema_migrations") if row["version"] != CHANGE.version]}
    old = {"facility_reservations": "$75.00 + $100.00 deposit", "program_registrations": "$50.00"}
    for table, text in old.items():
        tables[table] = [
            {k: v for k, v in row.items() if k not in ("fee_cents", "deposit_cents", "fee_note")} | {"fee_amount": text}
            for row in rows(archive, table)]
    sql("DELETE FROM facility_reservations")
    ok(restore(admin_client, rebuild(archive, tables=tables)))
    assert sql("SELECT fee_cents, deposit_cents FROM facility_reservations") == (7500, 10000)
    assert sql("SELECT fee_cents FROM program_registrations") == (5000,)
    assert sql("SELECT count(*) FROM information_schema.columns WHERE column_name = 'fee_amount' "
               "AND table_name = 'facility_reservations' AND table_schema = current_schema()") == (0,)


def test_every_module_change_that_takes_a_column_away_can_be_repeated():
    from app.backup.tables import get_export_tables

    changes = [m for m in registry.module_migrations() if any(m.older_columns(table[0]) for table in get_export_tables())]
    assert CHANGE in changes and all(m.repeat_on_restore for m in changes)
