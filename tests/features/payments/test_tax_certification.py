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

from tests.support.days import day
from tests.support.payments import account, make_account, make_bill, meanwhile, ok, sql
from tests.support.questions import agree

CERTIFY = "/api/utilities/tax-certification/certify"


def certified(made):
    return sql("SELECT balance_cents FROM utility_tax_certifications WHERE account_id = %s", made["id"])


def test_certifying_moves_the_debt_to_the_tax_roll_once(admin_client):
    made = make_account(admin_client, parcel_id="PAR-1")
    bill = make_bill(admin_client, bill_type="utility", account_number=made["account_number"], due_date=day(-3))
    ok(agree(admin_client, "POST", f"{CERTIFY}?year=2030"))
    assert certified(made) == (10000,)
    assert account(made["id"])["previous_balance"] == 0
    assert sql("SELECT payment_status FROM municipal_bills WHERE id = %s", bill["id"])[0] == "certified_to_tax"
    sql("UPDATE utility_accounts SET previous_balance_cents = 500 WHERE id = %s", made["id"])
    assert ok(agree(admin_client, "POST", f"{CERTIFY}?year=2030"))["certified_count"] == 0
    assert account(made["id"])["previous_balance"] == 5


def test_a_balance_paid_at_the_same_moment_is_not_certified(admin_client):
    made = make_account(admin_client, parcel_id="PAR-1", previous_balance=80)
    ok(meanwhile("UPDATE utility_accounts SET previous_balance_cents = 0 WHERE id = %s", (made["id"],),
                 lambda: agree(admin_client, "POST", f"{CERTIFY}?year=2030")))
    assert certified(made) is None
    assert account(made["id"])["tax_certified_year"] is None


def test_demo_sites_certify_nothing(admin_client, monkeypatch):
    made = make_account(admin_client, parcel_id="PAR-1", previous_balance=80)
    monkeypatch.setenv("DEMO_MODE", "true")
    assert agree(admin_client, "POST", CERTIFY).status_code == 403
    assert account(made["id"])["previous_balance"] == 80


@pytest.mark.parametrize("year", [1999, 2101])
@pytest.mark.parametrize(("method", "path"), [("GET", ""), ("GET", ".csv"), ("GET", ".pdf"), ("POST", "/certify")])
def test_an_impossible_tax_year_is_refused(admin_client, method, path, year):
    assert admin_client.request(method, f"/api/utilities/tax-certification{path}?year={year}").status_code == 422


def test_an_account_without_a_parcel_id_is_left_out_and_keeps_its_balance(admin_client):
    listed = make_account(admin_client, parcel_id="PAR-1", previous_balance=80)
    missing = [make_account(admin_client, parcel_id=parcel, previous_balance=70) for parcel in ("", "  ")]
    numbers = {a["account_number"] for a in missing}
    roll = ok(admin_client.get("/api/utilities/tax-certification?year=2030"))
    assert [i["account_number"] for i in roll["items"]] == [listed["account_number"]]
    assert ({i["account_number"] for i in roll["no_parcel"]}, roll["count"]) == (numbers, 1)
    exported = admin_client.get("/api/utilities/tax-certification.csv?year=2030").text
    assert listed["account_number"] in exported and not any(n in exported for n in numbers)
    done = ok(agree(admin_client, "POST", f"{CERTIFY}?year=2030"))
    assert (done["certified_count"], set(done["no_parcel"])) == (1, numbers)
    for left in missing:
        stored = account(left["id"])
        assert (stored["previous_balance"], stored["tax_certified_year"], certified(left)) == (70, None, None)


def test_each_year_has_its_own_roll(admin_client):
    before, now = (make_account(admin_client, parcel_id=f"PAR-{n}") for n in (1, 2))
    for made, year in ((before, 2030), (now, 2031)):
        sql("UPDATE utility_accounts SET previous_balance_cents = 8000 WHERE id = %s", made["id"])
        assert ok(agree(admin_client, "POST", f"{CERTIFY}?year={year}"))["certified_count"] == 1
    for made, other, year in ((before, now, 2030), (now, before, 2031)):
        exported = admin_client.get(f"/api/utilities/tax-certification.csv?year={year}").text
        assert made["account_number"] in exported and other["account_number"] not in exported


def test_an_account_certified_for_a_year_is_not_listed_for_it_again(admin_client):
    made = make_account(admin_client, parcel_id="PAR-1", previous_balance=80)
    ok(agree(admin_client, "POST", f"{CERTIFY}?year=2030"))
    sql("UPDATE utility_accounts SET previous_balance_cents = 500 WHERE id = %s", made["id"])
    assert ok(admin_client.get("/api/utilities/tax-certification?year=2030"))["items"] == []
