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
"""Fees worked out from a valuation, an area or a percentage. Half a cent is rounded up."""

import pytest

from app.modules.permits.fees.totals import normalize_valuation_brackets
from app.modules.permits.schema import DEFAULT_VALUATION_BRACKETS
from tests.support.payments import make_permit, ok, sql
from tests.support.questions import agree

BRACKETS = [{"max_valuation": None, "base_fee": 29.5, "excess_over": 500, "rate_per_unit": 3.05, "unit_size": 100}]


@pytest.fixture
def permit(admin_client, applicant_client):
    sql("INSERT INTO permit_portal_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
    return make_permit(admin_client, applicant_client, fee="")


def calculate(admin, permit, **body):
    return ok(agree(admin, "POST", f"/api/permits/{permit['id']}/fees/calculate", json=body))


# Each of these came to a cent less when the sum was made in binary and rounded to the even cent.
@pytest.mark.parametrize(("square_feet", "percent", "base", "review"), [
    (90, 65, 22.5, 14.63), (86, 65, 21.5, 13.98), (102, 65, 25.5, 16.58), (90, 5, 22.5, 1.13), (90, 0, 22.5, 0),
])
def test_plan_review_is_a_share_of_the_fee(admin_client, permit, square_feet, percent, base, review):
    body = {"square_feet": square_feet, "plan_review_pct": percent}
    quote = calculate(admin_client, permit, **body)
    assert (quote["base_fee_dollars"], quote["plan_review_fee_dollars"], quote["total_fee_dollars"]) == (base, review, round(base + review, 2))
    charged = calculate(admin_client, permit, **body, add_to_ledger=True)
    assert charged["fee_summary"]["fees_assessed_cents"] == round((base + review) * 100)


@pytest.mark.parametrize(("square_feet", "rate", "fee"), [(1, 1.005, 1.01), (50, 0.1025, 5.13), (3, 0.335, 1.01), (333, 0.25, 83.25)])
def test_an_area_is_charged_to_the_cent(admin_client, permit, square_feet, rate, fee):
    assert calculate(admin_client, permit, square_feet=square_feet, rate_per_sqft=rate)["base_fee_dollars"] == fee


@pytest.mark.parametrize(("valuation", "whole_units", "fee"), [
    (510, False, 29.81), (550, False, 31.03), (500, False, 29.5), (100, False, 29.5),
    (501, True, 32.55), (600, True, 32.55), (601, True, 35.6), (500, True, 29.5),
])
def test_a_valuation_is_charged_by_the_citys_table(valuation, whole_units, fee):
    from app.modules.permits.fees.totals import compute_valuation_fee

    assert compute_valuation_fee(valuation * 100, [{**BRACKETS[0], "round_up_fraction": whole_units}]) == round(fee * 100)


def test_the_top_of_a_bracket_belongs_to_it():
    from app.modules.permits.fees.totals import compute_valuation_fee

    table = [{"max_valuation": 2000, "base_fee": 75}, {"base_fee": 100, "excess_over": 2000, "rate_per_unit": 12}]
    assert [compute_valuation_fee(v, table) for v in (200000, 200001, 300000)] == [7500, 10000, 11200]


def test_the_shares_in_the_state_report_are_rounded_up_too(admin_client, permit):
    ok(admin_client.patch(f"/api/permits/{permit['id']}", json={"estimated_value": "$3,250"}))
    calculate(admin_client, permit, square_feet=90, plan_review_pct=100, add_to_ledger=True)  # $22.50 each
    ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}", json={"status": "issued"}, reason="Test"))
    row, = [r for r in ok(admin_client.get("/api/permits/reports/doli"))["rows"] if r["permit_number"] == permit["permit_number"]]
    assert (row["city_fee"], row["city_fee_75"]) == (22.5, 16.88)
    assert (row["plan_check_fee"], row["plan_check_fee_75"]) == (22.5, 16.88)
    assert row["surcharge"] == 1.63  # 0.0005 of the valuation


def test_nothing_is_calculated_without_a_valuation_or_an_area(admin_client, permit):
    charged = calculate(admin_client, permit, square_feet=90, add_to_ledger=True)["fee_summary"]
    url = f"/api/permits/{permit['id']}"
    assert agree(admin_client, "POST", f"{url}/fees/calculate", json={"valuation_dollars": 0, "square_feet": 0, "add_to_ledger": True}).status_code == 400
    assert ok(admin_client.get(url))["fee_summary"] == charged


def test_a_new_calculation_replaces_the_fees_of_that_permit_only(admin_client, applicant_client, permit):
    neighbor = make_permit(admin_client, applicant_client, fee="")
    for one in (permit, neighbor):
        calculate(admin_client, one, square_feet=90, plan_review_pct=0, add_to_ledger=True)
    again = calculate(admin_client, permit, square_feet=100, plan_review_pct=0, add_to_ledger=True)
    assert again["fee_summary"]["fees_assessed_cents"] == 2500
    assert [e["amount_cents"] for e in ok(admin_client.get(f"/api/permits/{neighbor['id']}"))["fee_entries"]] == [2250]


@pytest.mark.parametrize("saved", [None, []])
def test_the_standard_brackets_are_used_when_none_are_saved(saved):
    assert normalize_valuation_brackets(saved) == DEFAULT_VALUATION_BRACKETS
