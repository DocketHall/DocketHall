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
"""Whoever had a spot last season can have it again before anyone else."""

import pytest

from tests.support.accounts import make_user, sign_in
from tests.support.days import day
from tests.support.integrations import audits
from tests.support.payments import ok, sql
from tests.support.questions import agree, question

SPOTS = "/api/calendar/spots"


@pytest.fixture()
def dock(admin_client):
    """Three seasons of five slips, each renewing the one before. Returns the ids of the seasons and of the slips."""
    made = ok(admin_client.post(f"{SPOTS}/maps", json={"name": "Dock"}), 201)["id"]
    layout = ok(admin_client.post(f"{SPOTS}/maps/{made}/groups", json={"rows": 1, "cols": 5}), 201)
    seasons: list[int] = []
    for n, (first, last) in enumerate([(-800, -500), (-400, -100), (30, 200)]):
        renewing = {"renewals_from_id": seasons[-1], "renewals_until": f"{day(first + 20)}T00:00"} if seasons else {}
        seasons.append(ok(admin_client.post(f"{SPOTS}/periods", json={
            "name": f"Slips {n}", "sales_open_at": f"{day(first - 60)}T08:00", "starts_at": f"{day(first)}T00:00", "ends_at": f"{day(last)}T23:59",
            "price_cents": 4000, "map_ids": [made], "pay_later_days": 5, **renewing}), 201)["id"])
    return seasons, [s["id"] for s in layout["groups"][0]["spots"]], made


def sell(admin_client, season, spot, email, name="Pat"):
    ok(admin_client.post(f"{SPOTS}/orders", json={
        "period_id": season, "spot_ids": [spot], "name": name, "email": email, "phone": "651-555-0142", "payment_method": "cash",
        "application_received": True}), 201)


def resident(verified=True):
    user = make_user(email_verified=verified)
    client = sign_in(user["username"])
    client.email = user["email"]
    return client


def hold(client, season, spot):
    return client.post(f"{SPOTS}/public/orders", json={"period_id": season, "spot_ids": [spot], "name": "Pat", "email": "pat@example.com"})


def states(client, season, made):
    return [s["state"] for s in ok(client.get(f"{SPOTS}/public/periods/{season}/maps/{made}"))["groups"][0]["spots"]]


def change(admin_client, season, **changes):
    body = next(p for p in ok(admin_client.get(f"{SPOTS}/periods")) if p["id"] == season)
    return admin_client.put(f"{SPOTS}/periods/{season}", json={**body, **changes})


def test_a_spot_is_kept_for_whoever_had_it(admin_client, anon_client, dock):
    (_, last, now), slips, made = dock
    holder, other = resident(), resident()
    sell(admin_client, last, slips[0], holder.email.upper())
    assert states(anon_client, now, made) == ["kept", "open", "open", "open", "open"] == states(other, now, made)
    assert states(holder, now, made)[0] == "yours"
    for client in (anon_client, other):
        refused = hold(client, now, slips[0])
        assert (refused.status_code, "kept for whoever had it" in refused.json()["detail"]) == (409, True)
    ok(hold(other, now, slips[1]), 201)
    ok(hold(holder, now, slips[0]), 201)
    assert states(holder, now, made)[:2] == ["taken", "taken"]


def test_an_address_that_was_not_confirmed_proves_nothing(admin_client, dock):
    (_, last, now), slips, made = dock
    claims = resident(verified=False)
    sell(admin_client, last, slips[0], claims.email)
    assert states(claims, now, made)[0] == "kept"
    assert hold(claims, now, slips[0]).status_code == 409


def test_a_holder_without_an_address_keeps_the_spot_too(admin_client, dock):
    (_, last, now), slips, made = dock
    sell(admin_client, last, slips[0], "")
    nameless = resident()
    sql("UPDATE users SET email = '' WHERE email = %s RETURNING 1", nameless.email)
    assert states(nameless, now, made)[0] == "kept"
    sell(admin_client, now, slips[0], "")  # staff record the paper renewal


def test_after_the_last_day_the_spots_are_open_to_all(admin_client, anon_client, dock):
    (_, last, now), slips, made = dock
    sell(admin_client, last, slips[0], "pat@example.com")
    sql("UPDATE spot_periods SET renewals_until = now() - interval '1 minute' WHERE id = %s RETURNING 1", now)
    assert ok(anon_client.get(f"{SPOTS}/public"))["periods"][0]["renewals_open"] is False
    assert states(anon_client, now, made)[0] == "open"
    ok(hold(anon_client, now, slips[0]), 201)


def test_a_cancelled_spot_is_not_kept(admin_client, anon_client, dock):
    (_, last, now), slips, made = dock
    sell(admin_client, last, slips[0], "pat@example.com")
    sql("UPDATE spot_bookings SET status = 'cancelled' WHERE spot_id = %s RETURNING 1", slips[0])
    assert states(anon_client, now, made)[0] == "open"


def test_after_the_most_seasons_others_get_a_turn(admin_client, anon_client, dock):
    (first, last, now), slips, made = dock
    for season in (first, last):
        sell(admin_client, season, slips[0], "pat@example.com")
    sell(admin_client, first, slips[1], "lee@example.com")
    sell(admin_client, last, slips[1], "sam@example.com")
    ok(change(admin_client, now, renewals_most_seasons=3))
    assert states(anon_client, now, made)[:2] == ["kept", "kept"]
    assert [(r["spot_id"], r["seasons"]) for r in ok(admin_client.get(f"{SPOTS}/periods/{now}/renewals"))] == [(slips[0], 2), (slips[1], 1)]
    ok(change(admin_client, now, renewals_most_seasons=2))
    assert states(anon_client, now, made)[:2] == ["open", "kept"]


def test_staff_see_who_renewed_and_remind_the_others(admin_client, dock):
    (_, last, now), slips, _ = dock
    holder = resident()
    sell(admin_client, last, slips[0], holder.email, "Renewed")
    sell(admin_client, last, slips[1], "lee@example.com", "Lee")
    sell(admin_client, last, slips[2], "lee@example.com", "Lee")
    sell(admin_client, last, slips[3], "", "Paper")
    sell(admin_client, now, slips[0], holder.email, "Renewed")
    url = f"{SPOTS}/periods/{now}/renewals"
    assert [(r["buyer_name"], r["reserved"]) for r in ok(admin_client.get(url))] == [("Renewed", True), ("Lee", False), ("Lee", False), ("Paper", False)]
    assert "Email 1 person" in question(admin_client.post(f"{url}/remind"))["title"]
    assert ok(agree(admin_client, "POST", f"{url}/remind")) == {"emailed": 1}
    assert ("admin", "spot_period.renewals_reminded", "spot_periods", str(now)) in audits("spot_period.renewals")
    sell(admin_client, now, slips[1], "lee@example.com")
    sell(admin_client, now, slips[2], "lee@example.com")
    assert admin_client.post(f"{url}/remind").status_code == 409


def test_nobody_is_reminded_of_a_season_that_is_off_or_past_its_last_day(admin_client, dock):
    (_, last, now), slips, _ = dock
    sell(admin_client, last, slips[0], "pat@example.com")
    url = f"{SPOTS}/periods/{now}/renewals/remind"
    ok(change(admin_client, now, is_active=False))
    assert admin_client.post(url).status_code == 409
    ok(change(admin_client, now, is_active=True))
    sql("UPDATE spot_periods SET renewals_until = now() - interval '1 minute' WHERE id = %s RETURNING 1", now)
    assert admin_client.post(url).status_code == 409


@pytest.mark.parametrize("changes, said", [
    ({"renewals_from_id": None}, "Choose the season whose spots can be renewed"),
    ({"renewals_until": ""}, "The last day to renew must be a date and time"),
    ({"renewals_until": "2001-01-01T00:00"}, "must be after sales open"),
    ({"renewals_until": "2099-01-01T00:00"}, "before the season ends"),
])
def test_the_dates_must_make_sense(admin_client, dock, changes, said):
    (_, _, now), _, _ = dock
    refused = change(admin_client, now, **changes)
    assert refused.status_code == 400 and said in refused.text


def test_a_season_cannot_renew_itself_or_a_later_one(admin_client, dock):
    (first, last, now), _, _ = dock
    for season, source in ((now, now), (last, now), (first, 999999)):
        refused = change(admin_client, season, renewals_from_id=source, renewals_until=f"{day(40)}T00:00")
        assert refused.status_code == 400 and "starts before this one" in refused.text


def test_next_years_copy_keeps_the_spots_for_this_years_holders(admin_client, dock):
    (first, _, now), _, _ = dock
    source = next(p for p in ok(admin_client.get(f"{SPOTS}/periods")) if p["id"] == now)
    copy = ok(admin_client.post(f"{SPOTS}/periods/{now}/copy"), 201)
    assert copy["renewals_from_id"] == now
    assert int(copy["renewals_until"][:4]) == int(source["renewals_until"][:4]) + 1
    assert ok(admin_client.post(f"{SPOTS}/periods/{first}/copy"), 201)["renewals_from_id"] is None
