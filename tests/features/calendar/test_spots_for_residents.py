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

"""Spot sales for residents only, and the limit for each household."""

import pytest

from app.payments import stripe_api
from tests.support.accounts import make_user, sign_in, token_browser
from tests.support.payments import deliver, event, held as held_money, meanwhile, ok, sql
from tests.support.questions import agree

SPOTS = "/api/calendar/spots"
RULES = {"enabled": True, "connections": ["owner", "renter"], "must_live_there": True, "owner_years": 3, "renter_years": 1}


@pytest.fixture(autouse=True)
def _card_payments(monkeypatch):
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", "whsec_spots", "usd"))


@pytest.fixture()
def sale(admin_client):
    """Makes a residents-only sale of ten spots. Returns its body, with its id, and the ids of the spots."""
    ok(admin_client.put("/api/residency/settings", json=RULES))
    made = ok(admin_client.post(f"{SPOTS}/maps", json={"name": "Harbor"}), 201)["id"]
    layout = ok(admin_client.post(f"{SPOTS}/maps/{made}/groups", json={"rows": 1, "cols": 10}), 201)

    def put_on_sale(**changes):
        body = {"name": "Season", "sales_open_at": "2020-03-01T08:00", "starts_at": "2031-04-01T00:00", "ends_at": "2031-10-31T23:59",
                "price_cents": 4000, "map_ids": [made], "residents_only": True, **changes}
        return ok(admin_client.post(f"{SPOTS}/periods", json=body), 201)["id"], [s["id"] for s in layout["groups"][0]["spots"]]

    return put_on_sale


def neighbor(admin_client, line1="12 Oak Street", *, verified=True, connection="owner"):
    user = make_user()
    client = sign_in(user["username"])
    home = ok(client.post("/api/my-account/addresses", json={
        "label": "Home", "line1": line1, "city": "Oakridge", "state": "MN", "zip_code": "55000", "connection": connection}), 201)["addresses"][0]["id"]
    ok(client.post(f"/api/my-account/addresses/{home}/verification", data={"proof_kind": "photo_id", "lives_there": "true", "in_person": "true"}), 201)
    if verified:
        [request] = ok(admin_client.get("/api/residency/requests"))["requests"]
        ok(agree(admin_client, "POST", f"/api/residency/requests/{request['id']}/approve", json={"proof_kind": "photo_id"}))
    client.home, client.user = home, user
    return client


def hold(client, period, spots):
    return client.post(f"{SPOTS}/public/orders", json={"period_id": period, "spot_ids": spots, "name": "Pat", "phone": "651-555-0142"})


def held() -> int:
    return sql("SELECT count(*) FROM spot_bookings WHERE status = 'held'")[0]


def test_only_someone_with_a_verified_address_can_hold_a_spot(admin_client, anon_client, sale):
    period, spots = sale()
    assert ok(anon_client.get(f"{SPOTS}/public"))["periods"][0]["residents_only"] is True
    refused = hold(anon_client, period, spots[:1])
    assert (refused.status_code, "Sign in" in refused.json()["detail"]) == (403, True)
    asked = neighbor(admin_client, verified=False)
    refused = hold(asked, period, spots[:1])
    assert (refused.status_code, "verify your address" in refused.json()["detail"]) == (403, True)
    assert held() == 0
    [request] = ok(admin_client.get("/api/residency/requests"))["requests"]
    ok(agree(admin_client, "POST", f"/api/residency/requests/{request['id']}/approve", json={"proof_kind": "photo_id"}))
    ok(hold(asked, period, spots[:1]), 201)


def test_a_token_does_not_have_its_owners_address(admin_client, sale, monkeypatch):
    period, spots = sale()
    owner = neighbor(admin_client)
    monkeypatch.setenv("ENABLE_EXPERIMENTAL_FEATURES", "true")
    refused = hold(token_browser(owner.user, "agendas.view"), period, spots[:1])
    assert (refused.status_code, held()) == (403, 0)
    ok(hold(owner, period, spots[:1]), 201)


def test_an_approval_that_ended_does_not_count(admin_client, sale):
    period, spots = sale()
    expired, moved = neighbor(admin_client), neighbor(admin_client, "14 Oak Street")
    sql("UPDATE address_verifications SET expires_on = current_date - 2 WHERE address_id = %s", expired.home)
    ok(moved.delete(f"/api/my-account/addresses/{moved.home}"))
    assert [hold(c, period, spots[:1]).status_code for c in (expired, moved)] == [403, 403]


def test_other_sales_stay_open_to_everyone(anon_client, sale):
    period, spots = sale(residents_only=False)
    ok(hold(anon_client, period, spots[:1]), 201)


def test_staff_can_sell_to_anyone_at_the_counter(admin_client, sale):
    period, spots = sale(household_limit=1)
    sold = {"period_id": period, "spot_ids": spots[:3], "name": "Visitor", "phone": "651-555-0142", "payment_method": "cash", "application_received": True}
    ok(admin_client.post(f"{SPOTS}/orders", json=sold), 201)


def test_the_limit_counts_everyone_at_the_address(admin_client, sale):
    period, spots = sale(household_limit=2)
    one, other, next_door = neighbor(admin_client), neighbor(admin_client, "12 oak st."), neighbor(admin_client, "14 Oak St")
    assert hold(one, period, spots[:3]).status_code == 409
    order = ok(hold(one, period, spots[:1]), 201)
    refused = hold(other, period, spots[1:3])
    assert (refused.status_code, "reserve 1 more" in refused.json()["detail"]) == (409, True)
    ok(hold(other, period, spots[1:2]), 201)
    assert "has them already" in hold(one, period, spots[2:3]).json()["detail"]
    ok(hold(next_door, period, spots[2:4]), 201)
    ok(one.delete(f"{SPOTS}/public/orders/{order['order_number']}"))
    ok(hold(other, period, spots[:1]), 201)


def test_verifying_the_same_address_again_does_not_start_the_limit_over(admin_client, sale):
    period, spots = sale(household_limit=1)
    one = neighbor(admin_client)
    ok(hold(one, period, spots[:1]), 201)
    ok(one.delete(f"/api/my-account/addresses/{one.home}"))
    assert hold(neighbor(admin_client), period, spots[1:2]).status_code == 409


def test_two_people_at_one_address_cannot_both_take_the_last_one(admin_client, sale):
    from concurrent.futures import ThreadPoolExecutor

    period, spots = sale(household_limit=1)
    pair = [neighbor(admin_client), neighbor(admin_client)]
    with ThreadPoolExecutor(2) as both:
        answers = list(both.map(lambda n: hold(pair[n], period, [spots[n]]).status_code, range(2)))
    assert sorted(answers) == [201, 409]


def test_a_sale_for_residents_needs_addresses_to_be_verified(admin_client, sale):
    period, _ = sale(residents_only=False)
    body = next(p for p in ok(admin_client.get(f"{SPOTS}/periods")) if p["id"] == period)
    url = f"{SPOTS}/periods/{period}"
    refused = admin_client.put(url, json={**body, "household_limit": 2})
    assert refused.status_code == 400 and "residents only" in refused.text
    ok(admin_client.put("/api/residency/settings", json={**RULES, "enabled": False}))
    refused = admin_client.put(url, json={**body, "residents_only": True})
    assert refused.status_code == 400 and "Turn on address verification" in refused.text


def pays(admin_client, anon_client, order, cents=4000):
    """The state of the order after a card payment, and how many payments wait for staff."""
    body = event("spot_order", order["id"], cents)
    assert deliver(anon_client, body, secret="whsec_spots").status_code in (200, 400)
    return sql("SELECT status FROM spot_orders WHERE id = %s", order["id"])[0], len(held_money(admin_client, body["data"]["object"]["id"]))


def test_a_late_payment_cannot_take_a_household_past_its_limit(admin_client, anon_client, sale):
    period, spots = sale(household_limit=1)
    one = neighbor(admin_client)
    late = ok(hold(one, period, spots[:1]), 201)
    sql("UPDATE spot_orders SET hold_expires_at = now() - interval '1 minute' WHERE id = %s", late["id"])
    second = ok(hold(one, period, spots[1:2]), 201)

    assert pays(admin_client, anon_client, late) == ("expired", 1)  # the money waits for staff
    ok(one.delete(f"{SPOTS}/public/orders/{second['order_number']}"))
    assert pays(admin_client, anon_client, late) == ("confirmed", 0)


def test_a_hold_that_runs_out_during_its_payment_counts_as_run_out(admin_client, anon_client, sale):
    """Releasing holds does not wait for the household, so the payment must see what became of its order."""
    period, spots = sale(household_limit=1)
    one = neighbor(admin_client)
    late = ok(hold(one, period, spots[:1]), 201)
    sql("UPDATE spot_orders SET hold_expires_at = now() - interval '1 minute' WHERE id = %s", late["id"])
    ok(hold(one, period, spots[1:2]), 201)
    sql("UPDATE spot_orders SET status = 'held' WHERE id = %s", late["id"])
    runs_out = "UPDATE spot_orders SET status = 'expired' WHERE id = %s"
    assert meanwhile(runs_out, (late["id"],), lambda: pays(admin_client, anon_client, late)) == ("expired", 1)


def test_a_late_payment_does_not_count_the_spots_of_other_households(admin_client, anon_client, sale):
    period, spots = sale(household_limit=1)
    late, other = (ok(hold(neighbor(admin_client, f"{n} Oak Street"), period, [spot]), 201) for n, spot in ((12, spots[0]), (14, spots[1])))
    sql("UPDATE spot_orders SET hold_expires_at = now() - interval '1 minute' WHERE id IN (%s, %s)", late["id"], other["id"])
    ok(hold(neighbor(admin_client, "16 Oak Street"), period, spots[2:3]), 201)
    assert sql("SELECT count(*) FROM spot_bookings WHERE status = 'expired'")[0] == 2
    assert pays(admin_client, anon_client, late) == ("confirmed", 0)


def test_a_payment_must_cover_its_own_order(admin_client, anon_client, sale):
    period, spots = sale()
    one = neighbor(admin_client)
    small, large = ok(hold(one, period, spots[:1]), 201), ok(hold(one, period, spots[1:3]), 201)
    assert pays(admin_client, anon_client, large) == ("held", 1)
    assert pays(admin_client, anon_client, small) == ("confirmed", 0)


def test_a_payment_waits_for_other_orders_of_the_same_household_only(admin_client, sale, monkeypatch):
    from app.db import pool
    from app.modules.spots import queries

    period, spots = sale(household_limit=2)
    orders = [ok(hold(neighbor(admin_client, f"{n} Oak Street"), period, [spot]), 201)["id"] for n, spot in ((12, spots[0]), (14, spots[1]))]
    sold = {"period_id": period, "spot_ids": spots[2:3], "name": "Visitor", "phone": "651-555-0142", "payment_method": "cash", "application_received": True}
    ok(admin_client.post(f"{SPOTS}/orders", json=sold), 201)
    counter = sql("SELECT max(id) FROM spot_orders")[0]
    keys = [sql("SELECT household_key FROM spot_orders WHERE id = %s", n)[0] for n in (*orders, counter)]
    assert keys[0] != keys[1] and all(keys[:2]) and not keys[2]
    locked = []
    monkeypatch.setattr(queries, "lock_household", lambda _conn, *household: locked.append(household))
    with pool.connection() as conn:
        for number in (*orders, counter):
            queries.lock_household_of(conn, number)
    assert locked == [(period, keys[0]), (period, keys[1])]
