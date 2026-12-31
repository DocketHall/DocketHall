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
"""Accounts inside and outside the city are charged by two separate sets of rates."""

import pytest

from tests.support.questions import agree
from tests.support.backup import download_archive, restore
from tests.support.payments import account, clerk, make_account, ok, sql, upload_confirmed

SETTINGS = "/api/utilities/settings"
ACCOUNTS = "/api/utilities/accounts"
IMPORT = "/api/utilities/import-csv"
GENERATE = "/api/utilities/generate-bill"
CALCULATE = "/api/utilities/calculate"
NOT_ENTERED = "No rates are entered for accounts outside the city"

INSIDE_RATES = {"water_rate_per_unit": 2, "water_min_charge": 1, "sewer_rate_per_unit": 1, "sewer_min_charge": 3,
                "fixed_charges": [{"label": "Trash", "amount": 5}], "late_penalty_pct": 10}
# Water by tiers, in other units, no sewer, and its own fixed charge.
OUTSIDE_RATES = {"sewer_zero_ok": True, "water_unit_divisor": 100, "water_min_charge": 40, "water_tiers": [{"up_to": 1000, "rate": 1}, {"rate": 2}],
                 "fixed_charges": [{"label": "Outside access", "amount": 7.5}]}
INSIDE_LINES = {"WATER CONSUMPTION": "$6.00", "SEWER CONSUMPTION": "$3.00", "SEWER MIN CHARGE": "$3.00", "Trash": "$5.00"}  # for 3,000
OUTSIDE_LINES = {"WATER CONSUMPTION": "$50.00", "Outside access": "$7.50"}


@pytest.fixture
def both_sets(admin_client):
    ok(admin_client.put(SETTINGS, json={**INSIDE_RATES, "outside_rates": OUTSIDE_RATES}))
    return admin_client


def lines(bill):
    return {line["label"]: line["amount"] for line in bill["line_items"]}


def importing(admin, *rows, columns="account_number,customer_name,total_consumption"):
    return ok(upload_confirmed(admin, IMPORT, "\n".join([columns, *rows])), 201)


def audited(action):
    return sql("SELECT json_agg(summary ORDER BY id) FROM core_audit_log WHERE action = %s", action)[0]


@pytest.mark.parametrize(("outside", "charged", "total", "late"), [
    (False, INSIDE_LINES, "$17.00", "$18.70"), (True, OUTSIDE_LINES, "$57.50", "$63.25"),
])
def test_every_way_of_billing_uses_the_accounts_own_rates(both_sets, outside, charged, total, late):
    made = make_account(both_sets, "W-1", outside_city=outside)
    preview = ok(both_sets.post(CALCULATE, json={"water_consumption": 3000, "outside_city": outside}))
    by_id = ok(agree(both_sets, "POST", GENERATE, json={"account_id": made["id"], "total_consumption": 3000}), 201)
    sql("UPDATE utility_accounts SET previous_balance_cents = 0")
    by_number = ok(agree(both_sets, "POST", GENERATE, json={"account_number": "w-1", "customer_name": "Pat", "total_consumption": 3000}), 201)
    sql("UPDATE utility_accounts SET previous_balance_cents = 0")
    imported, = importing(both_sets, "w-1,Pat,3000")["bills"]
    assert [lines(bill) for bill in (preview, by_id, by_number, imported)] == [charged] * 4
    assert [preview["total_due_display"], by_id["amount_due"], by_number["amount_due"], imported["amount_due"]] == [total] * 4
    for bill in (by_id, by_number, imported):
        assert bill["statement_meta"]["after_due_date_amount"] == late  # the late fee rule is shared
        assert bill["statement_meta"].get("rates_applied") == ("Outside the city" if outside else None)
    assert account(made["id"])["outside_city"] is outside


def test_the_minimum_outside_is_its_own(both_sets):
    assert lines(ok(both_sets.post(CALCULATE, json={"outside_city": True})))["WATER CONSUMPTION"] == "$40.00"
    assert lines(ok(both_sets.post(CALCULATE, json={})))["WATER CONSUMPTION"] == "$1.00"


def test_the_printed_statement_names_the_outside_rates(both_sets):
    from app.modules.utilities.statement_pdfs import _utility_statement_section_html

    pages = {}
    for outside in (True, False):
        made = make_account(both_sets, outside_city=outside)
        pages[outside] = _utility_statement_section_html(ok(agree(both_sets, "POST", GENERATE, json={"account_id": made["id"]}), 201))
    assert "Rates Applied" in pages[True] and "Outside the city" in pages[True]
    assert "Rates Applied" not in pages[False]


def test_an_outside_account_is_not_billed_until_its_rates_are_entered(admin_client):
    ok(admin_client.put(SETTINGS, json=INSIDE_RATES))
    made = make_account(admin_client, "W-1", outside_city=True)
    make_account(admin_client, "W-2")
    for url, body in ((CALCULATE, {"outside_city": True}), (GENERATE, {"account_id": made["id"], "total_consumption": 3000}),
                      (GENERATE, {"account_number": "W-1", "customer_name": "Pat"})):
        refused = admin_client.post(url, json=body)
        assert refused.status_code == 400 and NOT_ENTERED in refused.json()["detail"]
    data = importing(admin_client, "W-1,Pat,3000", "W-2,Sam,3000")
    assert [b["account_number"] for b in data["bills"]] == ["W-2"]
    assert [(e["row"], e["account_number"]) for e in data["errors"]] == [(2, "W-1")] and NOT_ENTERED in data["errors"][0]["error"]
    assert sql("SELECT count(*) FROM municipal_bills WHERE account_number = 'W-1'")[0] == 0
    # Charges typed by hand need no rates.
    typed = ok(agree(admin_client, "POST", GENERATE, json={"account_id": made["id"], "line_items_override": [{"label": "Water", "amount": 20}]}), 201)
    assert typed["amount_due"] == "$20.00" and "rates_applied" not in typed["statement_meta"]


def test_rates_that_would_charge_nothing_are_refused(admin_client):
    nothing = {"water_tiers": [{"rate": 0}], "water_rate_per_unit": 4, "fixed_charges": [{"label": "Credit", "amount": -5}]}
    for rates in ({}, nothing, {"water_min_charge": -1}):
        refused = admin_client.put(SETTINGS, json={"outside_rates": rates})
        assert refused.status_code == 422 and refused.json()["detail"][0]["loc"][:2] == ["body", "outside_rates"]
    assert ok(admin_client.get(SETTINGS))["outside_rates"] is None


def test_the_two_sets_are_saved_apart(both_sets):
    saved = ok(both_sets.put(SETTINGS, json={"water_rate_per_unit": 3}))
    assert saved["water_rate_per_unit"] == 3
    assert saved["outside_rates"]["water_tiers"] == [{"label": "", "up_to": 1000, "rate": 1}, {"label": "", "rate": 2}]
    assert ok(both_sets.put(SETTINGS, json={"outside_rates": None}))["outside_rates"] is None
    assert ok(both_sets.get(SETTINGS))["water_rate_per_unit"] == 3


def test_accounts_are_inside_until_staff_say_otherwise_and_the_change_is_recorded(admin_client):
    made = make_account(admin_client, "W-1")
    assert made["outside_city"] is False
    url = f"{ACCOUNTS}/{made['id']}"
    assert ok(admin_client.patch(url, json={"outside_city": True}))["outside_city"] is True
    assert ok(admin_client.patch(url, json={"notes": "Gate code"}))["outside_city"] is True
    ok(admin_client.patch(url, json={"outside_city": False}))
    assert admin_client.patch(url, json={"outside_city": None}).status_code == 422
    assert admin_client.patch(f"{ACCOUNTS}/999999", json={"outside_city": True}).status_code == 404
    make_account(admin_client, "W-2", outside_city=True)
    assert audited("utilities.update_account") == [
        "Updated utility account W-1; now outside the city", "Updated utility account W-1", "Updated utility account W-1; now inside the city"]
    assert audited("utilities.create_account")[-1] == "Created utility account W-2, outside the city"
    assert [a["outside_city"] for a in ok(admin_client.get(ACCOUNTS))] == [False, True]


@pytest.mark.parametrize("outside", [True, False])
def test_the_side_stays_with_the_property_when_the_customer_changes(admin_client, outside):
    moved = make_account(admin_client, "W-1", outside_city=outside)
    new = ok(agree(admin_client, "POST", f"{ACCOUNTS}/{moved['id']}/transfer", json={"new_customer_name": "New Owner"}), 201)["new_account"]
    assert new["outside_city"] is outside

    make_account(admin_client, "W-2", service_address="2 Rural Rd", outside_city=outside)
    waiting = make_account(admin_client, "W-3", service_address="2 Rural Rd", status="pending")
    approved = ok(agree(admin_client, "POST", f"{ACCOUNTS}/{waiting['id']}/approve"))
    assert approved["outside_city"] is outside
    assert audited("utilities.approve_account")[0].endswith("; now outside the city") is outside


def test_an_import_changes_the_side_only_when_the_file_says_so(both_sets):
    made = make_account(both_sets, "W-1", outside_city=True)
    columns = "account_number,customer_name,total_consumption,previous_balance,outside_city"
    # The previous balance is left blank: typing less than the account owes is refused.
    data = importing(both_sets, "W-1,Pat,3000,,", "W-1,Pat,3000,,No", "W-1,Pat,3000,,", "W-9,New,3000,,yes", "W-8,New,3000,,",
                     "W-7,Bad,3000,,maybe", columns=columns)
    assert [lines(b) for b in data["bills"]] == [OUTSIDE_LINES, INSIDE_LINES, INSIDE_LINES, OUTSIDE_LINES, INSIDE_LINES]
    assert [(e["row"], e["error"]) for e in data["errors"]] == [(7, "Invalid outside_city; expected yes, no or blank")]
    assert account(made["id"])["outside_city"] is False
    assert sql("SELECT json_object_agg(account_number, outside_city) FROM utility_accounts")[0] == {"W-1": False, "W-9": True, "W-8": False}
    assert audited("utilities.update_account") == [
        f"Import {data['batch_id']}: utility account W-1 is now inside the city",
        f"Import {data['batch_id']}: utility account W-9 is now outside the city"]
    assert "outside_city" in both_sets.get("/api/utilities/csv-template").text.splitlines()[0]


def test_only_billing_staff_choose_the_side(admin_client, applicant_client):
    made = make_account(admin_client)
    url = f"{ACCOUNTS}/{made['id']}"
    for client in (applicant_client, clerk("permits.manage")):
        assert client.patch(url, json={"outside_city": True}).status_code == 403
        assert client.put(SETTINGS, json={"outside_rates": OUTSIDE_RATES}).status_code == 403
        assert client.post(CALCULATE, json={"outside_city": True}).status_code == 403
    assert ok(clerk("utilities.manage").patch(url, json={"outside_city": True}))["outside_city"] is True


def test_a_resident_who_applies_cannot_choose_the_side(applicant_client):
    applied = ok(applicant_client.post(f"{ACCOUNTS}/apply", json={
        "customer_name": "Pat", "customer_email": "pat@example.com", "service_address": "3 Rural Rd", "outside_city": True}), 201)
    assert applied["outside_city"] is False


def test_a_backup_keeps_the_side_and_both_sets(both_sets):
    made = make_account(both_sets, outside_city=True)
    saved = "SELECT outside_rates, water_rate_per_unit FROM utility_billing_settings"
    before = sql(saved)
    archive = download_archive(both_sets)
    ok(both_sets.put(SETTINGS, json={"outside_rates": None}))
    sql("UPDATE utility_accounts SET outside_city = FALSE")
    ok(restore(both_sets, archive))
    assert before[0] and sql(saved) == before
    assert account(made["id"])["outside_city"] is True
