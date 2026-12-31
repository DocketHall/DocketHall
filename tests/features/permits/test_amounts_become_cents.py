"""The amounts of permits, items and bonds that a city stored as text become whole cents."""

import pytest

from app.db import pool
from app.modules.permits.migrations import MIGRATIONS
from tests.support.payments import make_permit
from tests.support.permits import make_contractor

CHANGE = next(change for change in MIGRATIONS if change.name == "permit_amounts_in_cents")


def _changed(table, column, text, *columns, note=None):
    """What the only row of the table holds once this text is changed, and what the check said about it."""
    with pool.connection() as conn:
        CHANGE.make_way(conn)
        if note is not None:
            conn.execute("UPDATE permit_uses SET fee_note = %s", (note,))
        conn.execute(f"UPDATE {table} SET {column} = %s", (text,))
        warned = CHANGE.check(conn)
        CHANGE.apply(conn)
        found = tuple(conn.execute(f"SELECT {', '.join(columns)} FROM {table} ORDER BY id DESC LIMIT 1").fetchone())
        logged = [row[0] for row in conn.execute(
            "SELECT summary FROM core_audit_log WHERE action = 'system.removed_unreadable_amount' AND target_type = %s", (table,)
        ).fetchall()]
        conn.rollback()
    return found, warned, logged


@pytest.fixture
def permit(admin_client, applicant_client):
    return make_permit(admin_client, applicant_client)


@pytest.mark.usefixtures("permit")
@pytest.mark.parametrize(("text", "note", "found"), [
    ("$1,120", "", (112000, False, "")),
    ("$80/yr", "Due in May", (8000, True, "Due in May")),
    ("Free", "", (0, False, "")),
    ("", "Varies", (None, False, "Varies")),
    ("$150 + $100/hr after 1 hr", "", (None, False, "$150 + $100/hr after 1 hr")),
    ("$120 + $3,500 refundable escrow", "Call us", (None, False, "$120 + $3,500 refundable escrow · Call us")),
])
def test_what_an_item_lists_stays_for_the_public_to_read(text, note, found):
    columns = ("fee_amount_cents", "fee_is_yearly", "fee_note")
    assert _changed("permit_uses", "fee_amount", text, *columns, note=note) == (found, [], [])


@pytest.mark.usefixtures("permit")
@pytest.mark.parametrize(("text", "cents"), [
    ("$1,120", 112000), ("75", 7500), ("$80/yr", 8000), ("Free", 0), ("", None), ("$150 + $100/hr after 1 hr", None), ("Call us", None),
])
def test_only_a_plain_quoted_fee_is_charged(text, cents):
    """A described fee was never charged. It must not start to be, nor stop an upgrade."""
    found, warned, logged = _changed("permits", "fee_amount", text, "fee_amount_cents")
    assert (found, warned) == ((cents,), [])
    assert logged == ([f"Removed '{text}' from fee_amount: it is not an amount"] if text and cents is None else [])


@pytest.mark.usefixtures("permit")
@pytest.mark.parametrize(("text", "cents"), [
    ("$15,000", 1500000), ("about $15,000", 1500000), ("$10,000 - $15,000", 1000000), ("15k", 1500), (".50", 50), ("", None), ("unknown", None),
])
def test_a_value_counts_in_reports_as_it_did(text, cents):
    found, warned, logged = _changed("permits", "estimated_value", text, "estimated_value_cents")
    assert (found, warned) == ((cents,), [])
    assert len(logged) == (text == "unknown")


def test_a_bond_that_is_no_amount_is_named_before_the_upgrade(admin_client):
    contractor = make_contractor(admin_client)["id"]
    assert _changed("contractor_licenses", "bond_amount", "$25,000", "bond_amount_cents") == ((2500000,), [], [])
    found, warned, logged = _changed("contractor_licenses", "bond_amount", "see file", "bond_amount_cents")
    assert (found, len(logged)) == ((None,), 1)
    assert warned == [f"contractor_licenses {contractor}: bond_amount is 'see file', which is not an amount"]
