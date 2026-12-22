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
"""Certifying unpaid utility balances to the county tax roll."""

import pytest

from tests.support.payments import account, make_account, make_bill, meanwhile, ok, sql

CERTIFY = "/api/utilities/tax-certification/certify"


def certified(made):
    return sql("SELECT balance_cents FROM utility_tax_certifications WHERE account_id = %s", made["id"])


def test_certifying_moves_the_debt_to_the_tax_roll_once(admin_client):
    made = make_account(admin_client)
    bill = make_bill(admin_client, bill_type="utility", account_number=made["account_number"])
    ok(admin_client.post(f"{CERTIFY}?year=2030"))
    assert certified(made) == (10000,)
    assert account(made["id"])["previous_balance"] == 0
    assert sql("SELECT payment_status FROM municipal_bills WHERE id = %s", bill["id"])[0] == "certified_to_tax"
    sql("UPDATE utility_accounts SET previous_balance = 5 WHERE id = %s", made["id"])
    assert ok(admin_client.post(f"{CERTIFY}?year=2030"))["certified_count"] == 0
    assert account(made["id"])["previous_balance"] == 5


def test_a_balance_paid_at_the_same_moment_is_not_certified(admin_client):
    made = make_account(admin_client, previous_balance=80)
    ok(meanwhile("UPDATE utility_accounts SET previous_balance = 0 WHERE id = %s", (made["id"],),
                 lambda: admin_client.post(f"{CERTIFY}?year=2030")))
    assert certified(made) is None
    assert account(made["id"])["tax_certified_year"] is None


def test_demo_sites_certify_nothing(admin_client, monkeypatch):
    made = make_account(admin_client, previous_balance=80)
    monkeypatch.setenv("DEMO_MODE", "true")
    assert admin_client.post(CERTIFY).status_code == 403
    assert account(made["id"])["previous_balance"] == 80


@pytest.mark.parametrize("year", [1999, 2101])
@pytest.mark.parametrize(("method", "path"), [("GET", ""), ("GET", ".csv"), ("GET", ".pdf"), ("POST", "/certify")])
def test_an_impossible_tax_year_is_refused(admin_client, method, path, year):
    assert admin_client.request(method, f"/api/utilities/tax-certification{path}?year={year}").status_code == 422
