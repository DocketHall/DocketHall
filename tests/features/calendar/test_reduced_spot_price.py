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
"""Staff can sell a spot for less than its price, such as under a rule of the city for low incomes."""

import pytest

from tests.support.integrations import audits
from tests.support.payments import ok
from tests.support.questions import agree

SPOTS = "/api/calendar/spots"


@pytest.fixture()
def sell(admin_client):
    made = ok(admin_client.post(f"{SPOTS}/maps", json={"name": "Rack"}), 201)["id"]
    layout = ok(admin_client.post(f"{SPOTS}/maps/{made}/groups", json={"rows": 1, "cols": 3}), 201)
    spots = [s["id"] for s in layout["groups"][0]["spots"]]
    season = ok(admin_client.post(f"{SPOTS}/periods", json={
        "name": "Season", "sales_open_at": "2020-03-01T08:00", "starts_at": "2041-04-01T00:00", "ends_at": "2041-10-31T23:59",
        "price_cents": 4000, "map_ids": [made]}), 201)["id"]
    return lambda count=1, **more: admin_client.post(f"{SPOTS}/orders", json={
        "period_id": season, "spot_ids": spots[:count], "name": "Pat", "phone": "651-555-0142", "payment_method": "check", "payment_ref": "10",
        "application_received": True, **more})


def test_each_spot_costs_the_reduced_price(sell):
    order = ok(sell(2, reduced_price_cents=1500, price_reason="Resolution 2026-4"), 201)
    assert (order["total_cents"], [b["price_cents"] for b in order["bookings"]], order["price_reason"]) == (3000, [1500, 1500], "Resolution 2026-4")
    [entry] = audits("spot_order.counter_sale")
    assert entry[1] == "spot_order.counter_sale"


def test_without_one_the_usual_price_counts(sell):
    order = ok(sell(), 201)
    assert (order["total_cents"], order["price_reason"]) == (4000, "")


def test_a_free_spot_needs_no_check_number_and_has_nothing_to_refund(admin_client, sell):
    order = ok(sell(reduced_price_cents=0, price_reason="Resolution 2026-4", payment_ref=""), 201)
    assert (order["total_cents"], order["status"]) == (0, "confirmed")
    url = f"{SPOTS}/bookings/{order['bookings'][0]['id']}/cancel"
    refused = admin_client.post(url, json={"refund": True, "refund_ref": "1"})
    assert refused.status_code == 409 and "Nothing was paid" in refused.text
    ok(agree(admin_client, "POST", url, json={"refund": False}))


@pytest.mark.parametrize("sent, said", [
    ({"reduced_price_cents": 1500}, "Write why the price is reduced"),
    ({"price_reason": "Resolution 2026-4"}, "Enter the reduced price"),
    ({"reduced_price_cents": 4000, "price_reason": "Resolution 2026-4"}, "must be lower than the price"),
    ({"reduced_price_cents": 1500, "price_reason": "Resolution 2026-4", "payment_ref": ""}, "Enter the check number"),
])
def test_what_a_reduced_price_needs(sell, sent, said):
    refused = sell(**sent)
    assert refused.status_code == 400 and said in refused.text
