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
"""The waiting list of a map, such as a dock where every slip is taken."""

import pytest

from tests.support.accounts import make_user, sign_in
from tests.support.days import day
from tests.support.integrations import audits, staff
from tests.support.payments import ok, sql
from tests.support.questions import agree, question

SPOTS = "/api/calendar/spots"


@pytest.fixture()
def dock(admin_client):
    """A map with a waiting list, its three slips and a season on sale."""
    made = ok(admin_client.post(f"{SPOTS}/maps", json={"name": "Dock", "waitlist": "everyone"}), 201)["id"]
    layout = ok(admin_client.post(f"{SPOTS}/maps/{made}/groups", json={"rows": 1, "cols": 3}), 201)
    season = ok(admin_client.post(f"{SPOTS}/periods", json={
        "name": "Slips", "sales_open_at": f"{day(-30)}T08:00", "starts_at": f"{day(30)}T00:00", "ends_at": f"{day(200)}T23:59",
        "price_cents": 4000, "map_ids": [made], "pay_later_days": 5}), 201)["id"]
    return made, season, [s["id"] for s in layout["groups"][0]["spots"]]


def resident(verified=True):
    user = make_user(email_verified=verified)
    client = sign_in(user["username"])
    client.email = user["email"]
    return client


def mine(client, made):
    return ok(client.get(f"{SPOTS}/public/maps/{made}/waitlist"))


def join(client, made, **more):
    return client.post(f"{SPOTS}/public/maps/{made}/waitlist", json={"name": "Pat Lee", **more})


def add(admin_client, made, **more):
    return ok(admin_client.post(f"{SPOTS}/maps/{made}/waitlist", json={"name": "Lee", **more}), 201)


def offer(admin_client, entry, season, spot, until=None):
    return agree(admin_client, "POST", f"{SPOTS}/waitlist/{entry}/offer", json={"period_id": season, "spot_id": spot, "until": until or f"{day(10)}T23:59"})


def states(client, season, made):
    return [s["state"] for s in ok(client.get(f"{SPOTS}/public/periods/{season}/maps/{made}"))["groups"][0]["spots"]]


def hold(client, season, spot, email="pat@example.com"):
    return client.post(f"{SPOTS}/public/orders", json={"period_id": season, "spot_ids": [spot], "name": "Pat", "email": email})


def sell(admin_client, season, spot, email):
    ok(admin_client.post(f"{SPOTS}/orders", json={
        "period_id": season, "spot_ids": [spot], "name": "Pat", "email": email, "phone": "651-555-0142", "payment_method": "cash",
        "application_received": True}), 201)


def fill(made):
    sql("UPDATE spots SET is_blocked = TRUE WHERE map_id = %s RETURNING 1", made)


def test_nobody_starts_a_list_while_spots_are_free(admin_client, dock):
    """One person on the list holds back every free spot from everyone else."""
    made, _, _ = dock
    person = resident()
    assert (mine(person, made)["may_join"], join(person, made).status_code) == ("spots_free", 403)
    add(admin_client, made)
    assert mine(person, made)["may_join"] == "yes"
    sql("DELETE FROM spot_waitlist RETURNING 1")
    fill(made)
    ok(join(person, made), 201)


def test_people_join_see_their_place_and_leave(admin_client, anon_client, dock):
    made, _, _ = dock
    fill(made)
    first, second = resident(), resident()
    assert (mine(first, made)["may_join"], mine(first, made)["mine"]) == ("yes", None)
    ok(join(first, made, note="18 foot boat"), 201)
    assert ok(join(second, made), 201)["mine"]["place"] == 2
    assert join(first, made).status_code == 409
    assert (mine(anon_client, made)["waiting"], mine(anon_client, made)["may_join"], mine(anon_client, made)["mine"]) == (2, "sign_in", None)
    url = f"{SPOTS}/public/maps/{made}/waitlist"
    assert "Leave the waiting list for Dock" in question(first.delete(url))["title"]
    ok(agree(first, "DELETE", url))
    assert first.delete(url).status_code == 404
    assert mine(second, made)["mine"]["place"] == 1


def test_who_may_join(admin_client, anon_client, dock):
    made, _, _ = dock
    assert join(anon_client, made).status_code == 401
    unconfirmed = resident(verified=False)
    assert mine(unconfirmed, made)["may_join"] == "confirm_email"
    assert join(unconfirmed, made).status_code == 403
    ok(admin_client.patch(f"{SPOTS}/maps/{made}", json={"waitlist": "staff"}))
    person = resident()
    assert (mine(person, made)["may_join"], join(person, made).status_code) == ("no", 403)
    refused = admin_client.patch(f"{SPOTS}/maps/{made}", json={"waitlist": "residents"})
    assert refused.status_code == 400 and "Turn on address verification" in refused.text
    ok(admin_client.put("/api/residency/settings", json={"enabled": True, "connections": ["owner"], "must_live_there": True, "owner_years": 3, "renter_years": 1}))
    ok(admin_client.patch(f"{SPOTS}/maps/{made}", json={"waitlist": "residents"}))
    assert (mine(person, made)["may_join"], join(person, made).status_code) == ("verify_address", 403)
    ok(admin_client.patch(f"{SPOTS}/maps/{made}", json={"waitlist": ""}))
    assert mine(person, made) == {"waitlist": "", "waiting": 0, "may_join": "no", "mine": None}


def test_a_hidden_map_shows_no_list(admin_client, anon_client, dock):
    made, _, _ = dock
    ok(admin_client.patch(f"{SPOTS}/maps/{made}", json={"is_active": False}))
    assert anon_client.get(f"{SPOTS}/public/maps/{made}/waitlist").status_code == 404
    assert join(resident(), made).status_code == 404


def test_a_paper_list_keeps_its_order(admin_client, dock):
    made, _, _ = dock
    add(admin_client, made, name="Late")
    add(admin_client, made, name="Early", joined_on="2024-05-01", staff_note="Deposit, check 1044")
    add(admin_client, made, name="Between", joined_on="2025-05-01")
    listed = ok(admin_client.get(f"{SPOTS}/maps/{made}/waitlist"))
    assert [(w["place"], w["name"]) for w in listed] == [(1, "Early"), (2, "Between"), (3, "Late")]
    assert admin_client.post(f"{SPOTS}/maps/{made}/waitlist", json={"name": "Lee", "joined_on": day(2)}).status_code == 400


def test_while_somebody_waits_free_spots_are_for_the_list(admin_client, anon_client, dock):
    made, season, slips = dock
    assert states(anon_client, season, made) == ["open"] * 3
    person = resident()
    entry = add(admin_client, made, email=person.email.upper())["id"]
    assert states(anon_client, season, made) == ["kept"] * 3 == states(person, season, made)
    assert hold(person, season, slips[0]).status_code == 409
    ok(offer(admin_client, entry, season, slips[0]))
    assert states(person, season, made) == ["yours", "kept", "kept"]
    assert mine(person, made)["mine"]["offered_spot"] == "1"
    assert hold(anon_client, season, slips[0]).status_code == 409 == hold(person, season, slips[1]).status_code
    ok(hold(person, season, slips[0], person.email), 201)
    ok(admin_client.patch(f"{SPOTS}/maps/{made}", json={"waitlist": ""}))
    assert states(anon_client, season, made) == ["taken", "open", "open"]


def test_whoever_gets_a_spot_leaves_the_list(admin_client, anon_client, dock):
    made, season, slips = dock
    entry = add(admin_client, made, email="lee@example.com")["id"]
    add(admin_client, made, name="Sam", email="sam@example.com")
    add(admin_client, made, name="Paper")
    sell(admin_client, season, slips[0], "Lee@example.com")
    sell(admin_client, season, slips[1], "")
    assert [w["name"] for w in ok(admin_client.get(f"{SPOTS}/maps/{made}/waitlist"))] == ["Sam", "Paper"]
    assert ("admin", "spot_waitlist.placed", "spot_waitlist", str(entry)) in audits("spot_waitlist.placed")


def test_an_offer_ends_on_its_last_day_or_when_staff_take_it_back(admin_client, dock):
    made, season, slips = dock
    person = resident()
    entry = add(admin_client, made, email=person.email)["id"]
    url = f"{SPOTS}/waitlist/{entry}/offer"
    ok(offer(admin_client, entry, season, slips[0]))
    assert admin_client.patch(f"{SPOTS}/waitlist/{entry}", json={"email": "new@example.com"}).status_code == 409
    sql("UPDATE spot_waitlist SET offered_until = now() - interval '1 minute' WHERE id = %s RETURNING 1", entry)
    assert states(person, season, made)[0] == "kept"
    assert mine(person, made)["mine"]["offered_until"] == ""
    assert ok(admin_client.get(f"{SPOTS}/maps/{made}/waitlist"))[0]["offer_open"] is False
    assert admin_client.delete(url).status_code == 409
    ok(offer(admin_client, entry, season, slips[0]))
    assert ok(agree(admin_client, "DELETE", url))["offered_until"] == ""
    assert states(person, season, made)[0] == "kept"


def test_a_spot_is_offered_to_one_person_and_only_when_it_is_free(admin_client, dock):
    made, season, slips = dock
    first, second = (add(admin_client, made, email=f"{n}@example.com")["id"] for n in ("one", "two"))
    ok(offer(admin_client, first, season, slips[0]))
    refused = offer(admin_client, second, season, slips[0])
    assert refused.status_code == 409 and "kept for somebody else" in refused.text
    ok(offer(admin_client, first, season, slips[0], f"{day(12)}T12:00"))  # a longer offer to the same person
    sell(admin_client, season, slips[1], "")
    ok(admin_client.patch(f"{SPOTS}/spots/{slips[2]}", json={"is_blocked": True}))
    for spot in slips[1:]:
        refused = offer(admin_client, second, season, spot)
        assert refused.status_code == 409 and "is not free" in refused.text


def test_what_an_offer_needs(admin_client, dock):
    made, season, slips = dock
    nobody = add(admin_client, made)["id"]
    refused = offer(admin_client, nobody, season, slips[0])
    assert refused.status_code == 400 and "gave no address" in refused.text
    entry = add(admin_client, made, email="lee@example.com")["id"]
    for until in (f"{day(-1)}T00:00", f"{day(300)}T00:00", "soon"):
        assert offer(admin_client, entry, season, slips[0], until).status_code == 400
    assert offer(admin_client, entry, season, 999999).status_code == 400
    sql("UPDATE spot_periods SET is_active = FALSE WHERE id = %s RETURNING 1", season)
    assert offer(admin_client, entry, season, slips[0]).status_code == 400


def test_last_seasons_holder_comes_before_the_list(admin_client, dock):
    made, season, slips = dock
    last = ok(admin_client.post(f"{SPOTS}/periods", json={
        "name": "Before", "sales_open_at": f"{day(-400)}T08:00", "starts_at": f"{day(-300)}T00:00", "ends_at": f"{day(-100)}T00:00",
        "price_cents": 4000, "map_ids": [made]}), 201)["id"]
    holder = resident()
    sell(admin_client, last, slips[0], holder.email)
    body = next(p for p in ok(admin_client.get(f"{SPOTS}/periods")) if p["id"] == season)
    ok(admin_client.put(f"{SPOTS}/periods/{season}", json={**body, "renewals_from_id": last, "renewals_until": f"{day(20)}T00:00"}))
    entry = add(admin_client, made, email="lee@example.com")["id"]
    assert states(holder, season, made) == ["yours", "kept", "kept"]
    assert "kept for somebody else" in offer(admin_client, entry, season, slips[0]).text
    ok(offer(admin_client, entry, season, slips[1]))


def test_staff_change_and_remove_people(admin_client, dock):
    made, _, _ = dock
    entry = add(admin_client, made, email="lee@example.com")["id"]
    add(admin_client, made, name="Sam", email="sam@example.com")
    url = f"{SPOTS}/waitlist/{entry}"
    assert ok(admin_client.patch(url, json={"phone": "651-555-0142", "joined_on": "2025-01-02"}))["joined_on"] == "2025-01-02"
    assert admin_client.patch(url, json={"email": "SAM@example.com"}).status_code == 409
    assert admin_client.delete(f"{SPOTS}/maps/{made}").status_code == 409
    ok(agree(admin_client, "DELETE", url))
    assert admin_client.patch(url, json={"phone": ""}).status_code == 404
    assert [w["name"] for w in ok(admin_client.get(f"{SPOTS}/maps/{made}/waitlist"))] == ["Sam"]


def test_the_lists_of_two_maps_are_apart(admin_client, dock):
    made, season, slips = dock
    lake = ok(admin_client.post(f"{SPOTS}/maps", json={"name": "Lake", "waitlist": "everyone"}), 201)["id"]
    person = resident()
    add(admin_client, lake, name="Sam", joined_on="2024-05-01")
    add(admin_client, lake, name="Pat", email=person.email)
    sell(admin_client, season, slips[2], "ann@example.com")
    add(admin_client, made, name="Ann", email="ann@example.com", joined_on="2024-05-01")  # waits for a second slip
    entry = add(admin_client, made, name="Pat", email=person.email)["id"]
    add(admin_client, made, name="Kim", email="kim@example.com")
    assert [(mine(person, m)["waiting"], mine(person, m)["mine"]["place"]) for m in (made, lake)] == [(3, 2), (2, 2)]
    ok(offer(admin_client, entry, season, slips[0]))

    def listed(of):
        return [(w["name"], w["offered_spot"]) for w in ok(admin_client.get(f"{SPOTS}/maps/{of}/waitlist"))]

    assert listed(made) == [("Ann", ""), ("Pat", "1"), ("Kim", "")]
    sell(admin_client, season, slips[0], person.email)
    assert (listed(made), listed(lake)) == ([("Ann", ""), ("Kim", "")], [("Sam", ""), ("Pat", "")])
    assert mine(person, made)["mine"] is None


def test_an_offer_is_for_one_season(admin_client, dock):
    made, season, slips = dock
    later = ok(admin_client.post(f"{SPOTS}/periods", json={
        "name": "Next", "sales_open_at": f"{day(-30)}T08:00", "starts_at": f"{day(230)}T00:00", "ends_at": f"{day(300)}T23:59",
        "price_cents": 4000, "map_ids": [made]}), 201)["id"]
    person = resident()
    ok(offer(admin_client, add(admin_client, made, email=person.email)["id"], season, slips[0]))
    assert states(person, season, made) == ["yours", "kept", "kept"]
    assert states(person, later, made) == ["kept"] * 3


def test_a_map_without_a_list_takes_nobody(admin_client, dock):
    made, _, _ = dock
    ok(admin_client.patch(f"{SPOTS}/maps/{made}", json={"waitlist": ""}))
    assert admin_client.post(f"{SPOTS}/maps/{made}/waitlist", json={"name": "Lee"}).status_code == 409
    assert staff("notices.manage").get(f"{SPOTS}/maps/{made}/waitlist").status_code == 403
