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

"""Requests that need a utility account and its bills take the account first, so they cannot block each other forever."""
"""Staff change the places residents can reserve."""

import pytest

from app.payments import stripe_api
from tests.support.payments import ok, uid
from tests.support.questions import agree

SPOTS = "/api/calendar/spots"


@pytest.fixture()
def harbor(admin_client):
    kind = ok(admin_client.post("/api/permits/admin/types", json={
        "name": f"Slips {uid()}", "kind": "annual_license", "expiration_rule": "calendar_year"}), 201)
    made = ok(admin_client.post(f"{SPOTS}/maps", json={"name": "Harbor", "permit_type_id": kind["id"]}), 201)
    return ok(admin_client.post(f"{SPOTS}/maps/{made['id']}/groups", json={"label": "North", "rows": 1, "cols": 2}), 201)


def _period(harbor, **over):
    return {"name": "Summer", "sales_open_at": "2020-03-01T08:00", "starts_at": "2031-04-01T00:00", "ends_at": "2031-10-31T23:59",
            "price_cents": 4000, "map_ids": [harbor["id"]], **over}


def _open_places(client, period, harbor):
    shown = ok(client.get(f"{SPOTS}/public/periods/{period}/maps/{harbor['id']}"))
    return {s["label"]: s for g in shown["groups"] for s in g["spots"]}


@pytest.fixture(autouse=True)
def _card_payments(monkeypatch):

    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", "whsec_spots", "usd"))


def _hold(client, period, spot):
    return client.post(f"{SPOTS}/public/orders", json={"period_id": period, "spot_ids": [spot], "name": "Pat", "email": "pat@example.com"})


def test_a_group_can_be_renamed_priced_and_removed(admin_client, harbor):
    group = harbor["groups"][0]
    url = f"{SPOTS}/groups/{group['id']}"
    changed = ok(admin_client.patch(url, json={"label": "West", "price_cents": 7500}))["groups"][0]
    assert (changed["label"], changed["price_cents"], changed["pos_row"]) == ("West", 7500, group["pos_row"])
    assert ok(admin_client.patch(url, json={"price_cents": None, "label": None}))["groups"][0]["label"] == "West"
    assert ok(agree(admin_client, "DELETE", url))["groups"] == []
    assert admin_client.delete(url).status_code == admin_client.patch(url, json={"label": "X"}).status_code == 404


def test_the_price_of_a_group_is_what_a_resident_pays_until_it_is_cleared(admin_client, anon_client, harbor):
    period = ok(admin_client.post(f"{SPOTS}/periods", json=_period(harbor)), 201)["id"]
    url = f"{SPOTS}/groups/{harbor['groups'][0]['id']}"
    prices = []
    for cents, spot in ((7500, 0), (None, 1)):
        ok(admin_client.patch(url, json={"price_cents": cents}))
        order = ok(_hold(anon_client, period, harbor["groups"][0]["spots"][spot]["id"]), 201)
        prices.append(order["total_cents"])
    assert prices == [7500, 4000]


def test_a_group_with_a_reservation_stays(admin_client, anon_client, harbor):
    period = ok(admin_client.post(f"{SPOTS}/periods", json=_period(harbor)), 201)["id"]
    ok(_hold(anon_client, period, harbor["groups"][0]["spots"][0]["id"]), 201)
    assert admin_client.delete(f"{SPOTS}/groups/{harbor['groups'][0]['id']}").status_code == 409


def test_a_place_can_be_renumbered_and_blocked(admin_client, anon_client, harbor):
    period = ok(admin_client.post(f"{SPOTS}/periods", json=_period(harbor)), 201)["id"]
    first, second = harbor["groups"][0]["spots"]
    url = f"{SPOTS}/spots/{first['id']}"
    assert admin_client.patch(url, json={"label": second["label"]}).status_code == 409
    ok(admin_client.patch(url, json={"label": " A1 "}))
    assert set(_open_places(anon_client, period, harbor)) == {"A1", second["label"]}
    ok(admin_client.patch(url, json={"is_blocked": True}))
    assert _hold(anon_client, period, first["id"]).status_code == 409
    ok(admin_client.patch(url, json={"is_blocked": False}))
    ok(_hold(anon_client, period, first["id"]), 201)
    assert admin_client.patch(f"{SPOTS}/spots/999999", json={"is_blocked": True}).status_code == 404


def test_a_changed_period_replaces_the_old_one(admin_client, anon_client, harbor):
    url = f"{SPOTS}/periods"
    period = ok(admin_client.post(url, json=_period(harbor, waiver_text="Old rules")), 201)["id"]
    changed = ok(admin_client.put(f"{url}/{period}", json=_period(harbor, name="Late summer", price_cents=5000)))
    assert (changed["id"], changed["name"], changed["price_cents"], changed["waiver_text"]) == (period, "Late summer", 5000, "")
    order = ok(_hold(anon_client, period, harbor["groups"][0]["spots"][0]["id"]), 201)
    assert order["total_cents"] == 5000
    assert admin_client.put(f"{url}/999999", json=_period(harbor)).status_code == 404


def test_a_new_group_is_never_drawn_on_another(admin_client, harbor):
    url = f"{SPOTS}/maps/{harbor['id']}/groups"
    add = lambda **at: ok(admin_client.post(url, json={"rows": 1, "cols": 1, "prefix": uid(), **at}), 201)["groups"]  # noqa: E731
    places = lambda groups: sorted((g["pos_row"], g["pos_col"]) for g in groups)  # noqa: E731
    assert places(add()) == [(1, 1), (1, 2)]
    assert places(add()) == [(1, 1), (1, 2), (1, 3)]
    assert places(add(pos_row=2, pos_col=12)) == [(1, 1), (1, 2), (1, 3), (2, 12)]
    assert places(add(pos_row=2, pos_col=12)) == [(1, 1), (1, 2), (1, 3), (2, 12), (3, 1)]
