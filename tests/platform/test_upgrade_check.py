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

"""Records that would stop an upgrade are found before it is deployed, in every city, without a change."""

import pytest

from app import migrations, tenancy, upgrade_check
from app.db import pool
from app.startup import bootstrap_tenant_schema

SLUG, SCHEMA = "older", "tenant_older"


def _query(statement, *params):
    with tenancy.tenant_context(SLUG, SCHEMA), pool.connection() as conn:
        found = conn.execute(statement, params)
        return [tuple(row) for row in found.fetchall()] if found.description else []


@pytest.fixture()
def city_before(api_client, monkeypatch):
    """Makes a second city as a release left it, before the migration with the given number."""
    monkeypatch.setenv("MULTI_TENANT", "true")

    def make(version):
        with pool.connection() as conn:
            conn.execute(f"CREATE SCHEMA {SCHEMA}")
            conn.execute(
                "INSERT INTO platform_tenants (slug, schema_name, display_name, status) VALUES (%s, %s, 'Older', 'active')",
                (SLUG, SCHEMA),
            )
        with pytest.MonkeyPatch.context() as older:
            older.setattr(migrations, "MIGRATIONS", tuple(m for m in migrations.MIGRATIONS if m.version < version))
            bootstrap_tenant_schema(SLUG, SCHEMA)

    return make


def test_an_up_to_date_site_has_nothing_in_the_way(api_client, capsys):
    assert upgrade_check.main() == 0
    assert "No stored record" in capsys.readouterr().out


def test_rows_that_break_a_new_rule_are_listed_with_their_city(city_before, capsys):
    city_before("0010")
    _query("INSERT INTO municipal_bills (reference_number, amount_due_cents) VALUES ('BAD', -5)")
    _query("INSERT INTO complaints (complaint_number, code_section_id) VALUES ('C-1', 999)")
    assert upgrade_check.main() == upgrade_check.PROBLEMS_FOUND
    listed = capsys.readouterr().err
    assert "City older: 2 record(s)" in listed and "City default" not in listed
    assert "amount_due_cents = '-5'" in listed and "code_section_id = 999" in listed

    _query("UPDATE municipal_bills SET amount_due_cents = 5")
    _query("UPDATE complaints SET code_section_id = NULL")
    assert upgrade_check.find_problems() == {}
    bootstrap_tenant_schema(SLUG, SCHEMA)  # what the check passed, the upgrade accepts


def test_rows_are_checked_before_the_earlier_migrations_have_run(city_before):
    """The amounts are still text here, so the rule about the new column has nothing to read yet."""
    city_before(migrations.BASELINE_VERSION)
    _query("INSERT INTO municipal_bills (reference_number, amount_due, payment_status) VALUES ('BAD', 'ten dollars', 'settled')")
    found = upgrade_check.find_problems()[SLUG]
    assert len(found) == 2
    assert "'ten dollars' is not an exact amount" in found[0]
    assert "payment_status = 'settled'" in found[1]


def test_a_check_cannot_write(city_before, monkeypatch):
    city_before("0010")
    writes = migrations.Migration(
        version="9999", name="writes", up="SELECT 1", check=lambda conn: conn.execute("DELETE FROM users") and []
    )
    monkeypatch.setattr(migrations, "MIGRATIONS", (writes,))
    with pytest.raises(Exception, match="read-only"):
        upgrade_check.find_problems()
