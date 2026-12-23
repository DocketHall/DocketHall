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
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""Importing utility statements from a spreadsheet of meter readings."""

import pytest

from tests.support.payments import account, make_account, ok, sql, upload

URL = "/api/utilities/import-csv"


def test_the_template_uses_dates_that_the_import_accepts(admin_client):
    template = admin_client.get("/api/utilities/csv-template").text
    assert "2027-01-05" in template
    assert "01/05/2027" not in template


@pytest.mark.parametrize(("column", "value", "reason"), [
    ("customer_email", "not-an-address", "Invalid customer_email"),
    ("customer_email", "pat@example.com\nBcc: all@example.com", "Invalid customer_email"),
    ("previous_balance", "NaN", "Invalid numeric value"),
    ("cur_read", "Infinity", "Invalid numeric value"),
    ("payments", "1e12", "Invalid numeric value"),
    ("payments", "20", "cannot be negative"),
])
def test_a_bad_row_is_reported_and_the_others_are_saved(admin_client, column, value, reason):
    data = ok(upload(admin_client, URL, f'account_number,customer_name,{column}\nBAD-1,Pat,"{value}"\nGOOD-1,Pat,\n'), 201)
    assert [b["account_number"] for b in data["bills"]] == ["GOOD-1"]
    assert [(e["row"], e["account_number"]) for e in data["errors"]] == [(2, "BAD-1")]
    assert reason in data["errors"][0]["error"]
    assert sql("SELECT count(*) FROM utility_accounts WHERE account_number = 'BAD-1'")[0] == 0


def test_an_account_stored_in_small_letters_is_updated_not_doubled(admin_client):
    old = make_account(admin_client, "ELM-1", customer_email="pat@example.com")
    sql("UPDATE utility_accounts SET account_number = 'elm-1' WHERE id = %s", old["id"])
    ok(upload(admin_client, URL, "account_number,customer_name,previous_balance\nELM-1,New Name,12.50\n"), 201)
    assert sql("SELECT count(*) FROM utility_accounts WHERE UPPER(account_number) = 'ELM-1'")[0] == 1
    after = account(old["id"])
    assert (after["customer_name"], after["customer_email"], after["previous_balance"]) == ("New Name", "pat@example.com", 12.5)


def test_an_import_over_the_row_limit_saves_nothing(admin_client, monkeypatch):
    from app.modules.utilities import imports as utility_imports

    monkeypatch.setattr(utility_imports, "MAX_UTILITY_CSV_ROWS", 1)
    res = upload(admin_client, URL, "account_number,customer_name\nROW-1,Pat\nROW-2,Pat\n")
    assert res.status_code == 400
    assert sql("SELECT count(*) FROM utility_accounts WHERE account_number LIKE 'ROW-%%'")[0] == 0


def test_a_file_over_the_size_limit_is_refused(admin_client):
    assert upload(admin_client, URL, ("x" * 99 + "\n") * 52_429).status_code == 413


def test_demo_sites_import_nothing(admin_client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    assert upload(admin_client, URL, "account_number,customer_name\nROW-1,Pat\n").status_code == 403


@pytest.mark.parametrize("text", ["1234.50", "$1,234.50", ""])
def test_amounts_may_be_written_with_a_currency_sign_or_left_out(text):
    from app.modules.utilities import imports as utility_imports

    assert utility_imports._num_field({"amt": text}, "amt") == (1234.5 if text else 0.0)
