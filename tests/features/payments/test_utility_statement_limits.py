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
"""Limits on the statements staff can generate, and the balance each one starts from."""

import pytest

from tests.support.payments import account, make_account, meanwhile, ok, sql
from tests.support.questions import agree

GENERATE = "/api/utilities/generate-bill"
WATER = [{"label": "Water", "amount": "20.00"}]


def generate(admin, made, **over):
    return agree(admin, "POST", GENERATE, json={"account_id": made["id"], **over})


@pytest.mark.parametrize("over", [{}, {"line_items_override": WATER}])
def test_a_statement_cannot_be_for_less_than_nothing(admin_client, over):
    made = make_account(admin_client)
    res = generate(admin_client, made, payments=500, **over)
    assert res.status_code == 400 and "cannot be negative" in res.json()["detail"]
    assert sql("SELECT count(*) FROM municipal_bills WHERE account_number = %s", made["account_number"])[0] == 0


def test_a_charge_made_at_the_same_moment_is_carried_over(admin_client):
    made = make_account(admin_client)
    res = meanwhile("UPDATE utility_accounts SET previous_balance_cents = 7500 WHERE id = %s", (made["id"],),
                    lambda: generate(admin_client, made, line_items_override=WATER))
    assert ok(res, 201)["amount_due"] == "$95.00"
    assert account(made["id"])["previous_balance"] == 95


@pytest.mark.parametrize(("field", "item", "most"), [
    ("meter_readings", {"cur_read": 0}, 20), ("line_items_override", {"label": "Water", "amount": 0}, 100),
])
def test_a_statement_has_a_limited_number_of_lines(admin_client, field, item, most):
    made = make_account(admin_client)
    assert generate(admin_client, made, **{field: [item] * (most + 1)}).status_code == 422
    ok(generate(admin_client, made, **{field: [item] * most}), 201)


@pytest.mark.parametrize(("field", "item"), [("water_tiers", {"rate": 1}), ("fixed_charges", {"label": "Fee", "amount": 1})])
def test_the_rate_schedule_has_a_limited_number_of_lines(admin_client, field, item):
    assert admin_client.put("/api/utilities/settings", json={field: [item] * 51}).status_code == 422
    assert len(ok(admin_client.put("/api/utilities/settings", json={field: [item] * 50}))[field]) == 50


def test_a_line_may_be_for_exactly_the_most_allowed():
    from app.modules.utilities.rates import LineItemOverrideIn

    assert LineItemOverrideIn(label="Water main", amount="1000000").amount == "$1,000,000.00"
