# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License

"""A database built before the schema was frozen is brought up to date, and so is a new one."""

import pytest

from app import migrations, registry, tenancy
from app.db import pool
from app.startup import bootstrap_tenant_schema
from tests.support.backup import download_archive, rebuild, restore, rows
from tests.support.payments import ok, sql

SLUG, SCHEMA = "upgrade", "tenant_upgrade"


def _query(statement, *params):
    with tenancy.tenant_context(SLUG, SCHEMA), pool.connection() as conn:
        found = conn.execute(statement, params)
        return [tuple(row) for row in found.fetchall()] if found.description else []


def _applied():
    return [version for (version,) in _query("SELECT version FROM schema_migrations ORDER BY version")]


@pytest.fixture()
def older_city(api_client):
    """A city as the release before the baseline left it: the startup tables and no later migration."""
    with pool.connection() as conn:
        conn.execute(f"CREATE SCHEMA {SCHEMA}")
    with pytest.MonkeyPatch.context() as older:
        older.setattr(migrations, "MIGRATIONS", tuple(m for m in migrations.MIGRATIONS if m.version < migrations.BASELINE_VERSION))
        bootstrap_tenant_schema(SLUG, SCHEMA)


def test_a_new_install_has_every_migration(api_client):
    with pool.connection() as conn:
        applied = {row[0] for row in conn.execute("SELECT version FROM schema_migrations").fetchall()}
    assert applied == {m.version for m in (*migrations.MIGRATIONS, *registry.module_migrations())}


def test_an_older_database_is_upgraded_and_the_startup_sql_then_stops(older_city):
    assert migrations.BASELINE_VERSION not in _applied()
    # Something an older install never got: the startup SQL still adds it on the way to the baseline.
    _query("ALTER TABLE complaints DROP COLUMN upload_token_hash")
    bootstrap_tenant_schema(SLUG, SCHEMA)
    assert _applied() == [m.version for m in (*migrations.MIGRATIONS, *registry.module_migrations())]
    assert _query("SELECT count(upload_token_hash) FROM complaints") == [(0,)]

    # From here on only migrations change tables.
    _query("ALTER TABLE complaints DROP COLUMN upload_token_hash")
    bootstrap_tenant_schema(SLUG, SCHEMA)
    assert not _query(
        "SELECT 1 FROM information_schema.columns WHERE table_schema = %s AND column_name = 'upload_token_hash'", SCHEMA
    )


def _bill(reference, due, paid=""):
    _query(
        "INSERT INTO municipal_bills (reference_number, amount_due, amount_paid) VALUES (%s, %s, %s)", reference, due, paid
    )


def test_bill_amounts_become_whole_cents(older_city):
    for reference, due, paid in (
        ("A", "$100.00", "$0.00"),
        ("B", "$1,234.50", ""),
        ("C", "85.50", "$.5"),
        ("D", "$50.00 + $100.00 deposit", ""),
        ("E", "", ""),
    ):
        _bill(reference, due, paid)
    _query("UPDATE billing_automation_settings SET flat_fee = '$12.34'")
    bootstrap_tenant_schema(SLUG, SCHEMA)
    assert _query("SELECT amount_due_cents, amount_paid_cents FROM municipal_bills ORDER BY reference_number") == [
        (10000, 0), (123450, None), (8550, 50), (15000, None), (None, None),
    ]
    assert _query("SELECT flat_fee_cents FROM billing_automation_settings") == [(1234,)]
    bootstrap_tenant_schema(SLUG, SCHEMA)  # a second start changes nothing
    assert _query("SELECT sum(amount_due_cents) FROM municipal_bills") == [(157000,)]


@pytest.mark.parametrize("amount", ["$10.005", "ten dollars", "Free", "-5", "$1,00", "$50 for 4 hours"])
def test_an_amount_that_cannot_be_read_exactly_stops_the_upgrade(older_city, amount):
    _bill("GOOD", "$1.00")
    _bill("BAD", amount)
    with pytest.raises(RuntimeError, match="BAD|cannot be read exactly"):
        bootstrap_tenant_schema(SLUG, SCHEMA)
    assert _query("SELECT amount_due FROM municipal_bills ORDER BY id") == [("$1.00",), (amount,)]
    assert migrations.BASELINE_VERSION not in _applied()

    _query("UPDATE municipal_bills SET amount_due = '$10.00' WHERE reference_number = 'BAD'")
    bootstrap_tenant_schema(SLUG, SCHEMA)
    assert _query("SELECT sum(amount_due_cents) FROM municipal_bills") == [(1100,)]


def _fine(number, amount):
    _query("INSERT INTO complaints (complaint_number, citation_amount) VALUES (%s, %s)", number, amount)


def test_citation_fines_become_whole_cents(older_city):
    for number, amount in (("A", "$1,250.00"), ("B", "75.5"), ("C", ""), ("D", "0")):
        _fine(number, amount)
    bootstrap_tenant_schema(SLUG, SCHEMA)
    assert _query("SELECT citation_amount_cents FROM complaints ORDER BY complaint_number") == [(125000,), (7550,), (None,), (0,)]


def test_a_fine_that_cannot_be_read_exactly_stops_the_upgrade(older_city):
    _fine("BAD", "50.005")
    with pytest.raises(RuntimeError, match="complaints id .*50.005"):
        bootstrap_tenant_schema(SLUG, SCHEMA)
    assert _query("SELECT citation_amount FROM complaints") == [("50.005",)]


def test_an_archive_with_text_fines_restores_as_cents(admin_client):
    sql("INSERT INTO complaints (complaint_number, citation_amount_cents) VALUES ('C-1', 5000)")
    current = download_archive(admin_client)
    older = rows(current, "complaints")
    for row in older:
        del row["citation_amount_cents"]
        row["citation_amount"] = "$75.50"
    res = restore(admin_client, rebuild(current, tables={"complaints": older}))
    assert res.status_code == 200, res.text
    assert sql("SELECT citation_amount_cents FROM complaints") == (7550,)


def test_an_archive_with_text_amounts_restores_as_cents(admin_client):
    """Archives made before the change hold the amounts as text."""
    made = ok(admin_client.post("/api/payments/bills", json={"payer_name": "Pat", "amount_due": "$1,234.50"}), 201)
    current = download_archive(admin_client)

    def as_before(table):
        found = rows(current, table)
        for row in found:
            for name, old, new in migrations.TEXT_MONEY_COLUMNS:
                if name == table:
                    cents = row.pop(new)
                    row[old] = "" if cents is None else f"${cents / 100:.2f}"
        return found

    sql("DELETE FROM municipal_bills")
    res = restore(admin_client, rebuild(current, tables={t: as_before(t) for t in ("municipal_bills", "billing_automation_settings")}))
    assert res.status_code == 200, res.text
    assert sql("SELECT amount_due_cents, amount_paid_cents FROM municipal_bills WHERE id = %s", made["id"]) == (123450, None)
