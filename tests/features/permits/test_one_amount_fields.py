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

"""A work order's cost and a contractor's bond are one dollar amount, or nothing."""

import json

import pytest

from tests.support.paths import REPO
from tests.support.payments import ok, uid
from tests.support.permits import make_contractor

CASES = json.loads((REPO / "tests" / "fixtures" / "amount_texts.json").read_text(encoding="utf-8"))
WORK_ORDERS = "/api/complaints/work-orders"
CONTRACTORS = "/api/permits/contractors"


def refused(res, field):
    assert res.status_code == 422, res.text
    assert [(part["loc"][-1], "Enter one amount" in part["msg"]) for part in res.json()["detail"]] == [(field, True)]


@pytest.mark.parametrize("case", CASES, ids=[repr(c["text"]) for c in CASES])
def test_only_one_amount_is_read_as_one(case):
    from app.values.money import require_one_amount

    if case["one"]:
        assert require_one_amount(case["text"]) == case["text"]
    else:
        with pytest.raises(ValueError, match="Enter one amount"):
            require_one_amount(case["text"])


def test_a_work_order_cost_that_is_not_an_amount_is_refused(admin_client):
    body = {"description": "Fix sign"}
    refused(admin_client.post(WORK_ORDERS, json={**body, "estimated_cost": "abc"}), "estimated_cost")
    order = ok(admin_client.post(WORK_ORDERS, json={**body, "estimated_cost": " $1,500 "}), 201)
    assert order["estimated_cost"] == "$1,500.00"
    url = f"{WORK_ORDERS}/{order['id']}"
    refused(admin_client.patch(url, json={"estimated_cost": "abc"}), "estimated_cost")
    assert ok(admin_client.patch(url, json={"estimated_cost": ""}))["estimated_cost"] == ""


def test_a_bond_that_is_not_an_amount_is_refused(admin_client, applicant_client):
    body = {"license_number": f"LIC-{uid()}", "business_name": "Elm Builders"}
    refused(admin_client.post(CONTRACTORS, json={**body, "bond_amount": "abc"}), "bond_amount")
    contractor = make_contractor(admin_client, bond_amount="$10,000")
    refused(admin_client.patch(f"{CONTRACTORS}/{contractor['id']}", json={"bond_amount": "abc"}), "bond_amount")
    mine = f"{CONTRACTORS}/mine"
    refused(applicant_client.post(mine, json={**body, "bond_amount": "abc"}), "bond_amount")
    ok(applicant_client.post(mine, json={**body, "bond_amount": "25000"}), 201)
    refused(applicant_client.patch(mine, json={"bond_amount": "abc"}), "bond_amount")
