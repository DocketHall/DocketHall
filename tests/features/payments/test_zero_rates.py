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

"""Usage is never billed at a rate of $0 unless the city says that it is free."""

import pytest

from tests.support.payments import make_account, ok, sql, upload_confirmed
from tests.support.questions import agree

SETTINGS = "/api/utilities/settings"
GENERATE = "/api/utilities/generate-bill"
CALCULATE = "/api/utilities/calculate"
IMPORT = "/api/utilities/import-csv"
SURCHARGE = {"fixed_charges": [{"label": "Surcharge", "amount": 25}]}
HEADER = "account_number,customer_name,total_consumption\n"


def rates(admin, **settings):
    ok(admin.put(SETTINGS, json={**SURCHARGE, **settings}))


def count(table):
    return sql(f"SELECT count(*) FROM {table}")[0]


def test_a_file_with_usage_and_no_rate_bills_nobody(admin_client):
    rates(admin_client)
    before = count("utility_accounts")
    # The first row uses nothing and could be billed, but it is not billed on its own.
    res = upload_confirmed(admin_client, IMPORT, HEADER + "Z-1,Ann,0\nZ-2,Bo,5400\n")
    assert res.status_code == 400
    assert res.json()["detail"] == (
        "Nothing was billed. The water rate is $0, so 5,400 units used would not be charged. Enter the rate on the "
        "Rates & City Rules screen, or, if this is free, check “A $0 water charge is correct” there. Then upload the file again."
    )
    assert (count("municipal_bills"), count("utility_accounts")) == (0, before)


def test_the_same_file_is_billed_once_the_rates_are_there(admin_client):
    rates(admin_client, water_rate_per_unit=10, sewer_rate_per_unit=5)
    bill, = ok(upload_confirmed(admin_client, IMPORT, HEADER + "Z-2,Bo,5400\n"), 201)["bills"]
    assert bill["amount_due"] == "$106.00"


@pytest.mark.parametrize(("settings", "usage", "missing"), [
    ({}, {"total_consumption": 0.5}, "water"),
    ({"water_rate_per_unit": 1}, {"total_consumption": 5}, "sewer"),
    ({"water_zero_ok": True}, {"total_consumption": 5}, "sewer"),
    ({"sewer_zero_ok": True}, {"total_consumption": 5}, "water"),
    ({"water_tiers": [{"up_to": 1000, "rate": 0}, {"rate": 0}], "water_rate_per_unit": 9}, {"total_consumption": 5}, "water"),
    ({"water_tiers": [{"up_to": 1000, "rate": 0}, {"rate": 2}], "sewer_zero_ok": True}, {"total_consumption": 5}, None),
    ({"water_min_charge": 10, "sewer_min_charge": 10}, {"total_consumption": 5}, None),
    ({"water_zero_ok": True, "sewer_zero_ok": True}, {"total_consumption": 5}, None),
    ({"water_rate_per_unit": 1}, {"total_consumption": 5, "sewer_consumption": 0}, None),
    ({}, {"total_consumption": 0}, None),
])
def test_one_statement_and_its_preview_need_a_rate_for_what_was_used(admin_client, settings, usage, missing):
    rates(admin_client, **settings)
    made = make_account(admin_client)
    water = {"water_consumption": usage["total_consumption"], **{k: v for k, v in usage.items() if k == "sewer_consumption"}}
    bill = agree(admin_client, "POST", GENERATE, json={"account_id": made["id"], **usage})
    preview = admin_client.post(CALCULATE, json=water)
    assert (bill.status_code, preview.status_code) == ((400, 400) if missing else (201, 200)), bill.text
    assert count("municipal_bills") == (0 if missing else 1)
    if missing:
        for res in (bill, preview):
            assert res.json()["detail"].startswith(f"The {missing} rate is $0, so ")


def test_typed_charges_need_no_rate(admin_client):
    rates(admin_client)
    made = make_account(admin_client)
    typed = {"account_id": made["id"], "total_consumption": 5400, "line_items_override": [{"label": "Water", "amount": 20}]}
    assert ok(agree(admin_client, "POST", GENERATE, json=typed), 201)["amount_due"] == "$20.00"


def test_the_outside_rates_are_checked_and_marked_free_on_their_own(admin_client):
    outside = {**SURCHARGE, "water_rate_per_unit": 3}
    rates(admin_client, water_rate_per_unit=1, sewer_zero_ok=True, outside_rates=outside)
    res = upload_confirmed(admin_client, IMPORT, HEADER.replace("\n", ",outside_city\n") + "Z-1,Ann,1000,yes\n")
    assert res.status_code == 400 and "The sewer rate for accounts outside the city is $0" in res.json()["detail"]
    saved = ok(admin_client.put(SETTINGS, json={"outside_rates": {**outside, "sewer_zero_ok": True}}))
    assert (saved["sewer_zero_ok"], saved["water_zero_ok"], saved["outside_rates"]["sewer_zero_ok"]) == (True, False, True)
    bill, = ok(upload_confirmed(admin_client, IMPORT, HEADER.replace("\n", ",outside_city\n") + "Z-1,Ann,1000,yes\n"), 201)["bills"]
    assert bill["amount_due"] == "$28.00"
