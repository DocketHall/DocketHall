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

from app import migrations, upgrade_check
from app.migrations import Migration
from tests.support.payments import sql
from tests.support.platform import another_city


@pytest.fixture()
def city(api_client, monkeypatch):
    """A second city, and its schema."""
    with another_city(monkeypatch) as (_, schema):
        yield schema


def _release(monkeypatch, check):
    monkeypatch.setattr(migrations, "MIGRATIONS", (Migration(version="9999", name="new_rule", up="SELECT 1", check=check),))


def _bad_bills(conn):
    rows = conn.execute("SELECT id, description FROM municipal_bills WHERE description = 'BAD'").fetchall()
    return [f"municipal_bills id {row['id']}: description = {row['description']!r}" for row in rows]


def test_an_up_to_date_site_has_nothing_in_the_way(api_client, capsys):
    assert upgrade_check.main() == 0
    assert "No stored data" in capsys.readouterr().out


def test_rows_that_would_stop_a_migration_are_listed_with_their_city(city, monkeypatch, capsys):
    _release(monkeypatch, _bad_bills)
    sql(f"INSERT INTO {city}.municipal_bills (reference_number, description) VALUES ('1', 'BAD')")
    assert upgrade_check.main() == upgrade_check.PROBLEMS_FOUND
    listed = capsys.readouterr().err
    assert "City oakridge: 1 thing(s)" in listed and "City default" not in listed
    assert "description = 'BAD'" in listed

    sql(f"UPDATE {city}.municipal_bills SET description = ''")
    assert upgrade_check.find_problems() == {}


def test_a_migration_whose_tables_are_not_there_yet_is_passed_over(api_client, monkeypatch):
    _release(monkeypatch, lambda conn: conn.execute("SELECT 1 FROM made_by_an_earlier_migration").fetchall())
    assert upgrade_check.find_problems() == {}


def test_a_check_cannot_write(api_client, monkeypatch):
    _release(monkeypatch, lambda conn: conn.execute("DELETE FROM users") and [])
    with pytest.raises(Exception, match="read-only"):
        upgrade_check.find_problems()
