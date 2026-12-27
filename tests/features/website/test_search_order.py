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

"""The public search puts the page that does the thing first, by any everyday word for it."""
from tests.platform.test_every_feature_switch import flip
from tests.platform.test_hidden_sections import hide
from tests.support.agendas import finalize, make_agenda
from tests.support.payments import ok, sql
from tests.support.questions import agree

SPOTS = "/api/calendar/spots"


def search(client, words):
    return ok(client.get("/api/public/search", params={"q": words}))["results"]


def titles(client, words):
    return [r["title"] for r in search(client, words)]


def page(admin, title, body="Text", summary=""):
    ok(agree(admin, "POST", "/api/pages", json={"title": title, "body": body, "summary": summary}), 201)


def meeting(admin, title, packet):
    number = make_agenda(admin, title=title)["id"]
    sql("UPDATE agendas SET uploaded_packet_text = %s WHERE id = %s", packet, number)
    finalize(admin, number)
    return number


def test_a_search_finds_the_page_that_uses_another_word(admin_client, anon_client):
    meeting(admin_client, "June meeting", "A garbage container was discussed")
    page(admin_client, "Trash", "Trash and garbage are picked up weekly")
    assert titles(anon_client, "Garbage") == ["Trash", "June meeting"]


def test_what_was_found_has_no_commas_put_around_it(admin_client, anon_client):
    meeting(admin_client, "June meeting", "Paid for the kayak rack rental")
    [found] = search(anon_client, "kayak")
    assert "kayak rack" in found["subtitle"] and ",kayak" not in found["subtitle"]


def test_pages_come_before_the_code_and_meetings(admin_client, anon_client):
    meeting(admin_client, "Zoning meeting", "")
    chapter = ok(admin_client.post("/api/codification/chapters", json={
        "code_prefix": "9", "title": "Land", "is_published": True}), 201)["id"]
    ok(agree(admin_client, "POST", "/api/codification/sections", json={
        "chapter_id": chapter, "section_number": "9.1", "title": "Zoning districts", "body": "Text", "is_published": True}), 201)
    ok(admin_client.post("/api/calendar/events", json={"title": "Zoning open house", "event_date": "2031-01-02"}), 201)
    ok(agree(admin_client, "POST", "/api/notices", json={"title": "Zoning notice", "category": "bid"}), 201)
    page(admin_client, "Zoning help")
    found = titles(anon_client, "zoning")
    assert found[:2] == ["Zoning help", "§ 9.1 — Zoning districts"]
    assert set(found[2:]) == {"Zoning meeting", "Zoning notice", "Zoning open house"}


def sale(admin, name, maps, **changes):
    body = {"name": name, "sales_open_at": "2020-03-01T08:00", "starts_at": "2031-04-01T00:00", "ends_at": "2031-10-31T23:59",
            "price_cents": 4000, "map_ids": maps, **changes}
    return ok(admin.post(f"{SPOTS}/periods", json=body), 201)["id"]


def spot_map(admin, name, description=""):
    made = ok(admin.post(f"{SPOTS}/maps", json={"name": name, "description": description}), 201)["id"]
    ok(admin.post(f"{SPOTS}/maps/{made}/groups", json={"rows": 1, "cols": 2}), 201)
    return made


def test_a_permit_and_an_event_open_at_their_own_address(admin_client, anon_client):
    kind = ok(admin_client.post("/api/permits/admin/types", json={"name": "Zebra permit"}), 201)["id"]
    use = ok(admin_client.post("/api/permits/admin/uses", json={"permit_type_id": kind, "name": "Stable"}), 201)["id"]
    ok(admin_client.post("/api/calendar/events", json={"title": "Zebra parade", "event_date": "2031-03-05"}), 201)
    found = {r["title"]: (r["tab"], r["slug"]) for r in search(anon_client, "zebra")}
    assert found == {"Zebra permit — Stable": ("permits", str(use)), "Zebra parade": ("calendar", "2031-03-05")}


def test_a_rental_is_found_by_the_words_of_its_name_and_comes_first(admin_client, anon_client):
    meeting(admin_client, "July meeting", "A kayak rack was bought")
    page(admin_client, "Fees", "The kayak rack fee")
    beach = spot_map(admin_client, "North beach", "Racks by the water")
    sale(admin_client, "Canoe and kayak rack season", [beach])
    first = search(anon_client, "Kayak rack")[0]
    assert (first["module_id"], first["title"], first["subtitle"], first["tab"], first["slug"]) == (
        "spots", "Canoe and kayak rack season", "Racks by the water", "reserve", "canoe-and-kayak-rack-season")
    assert titles(anon_client, "north beach")[0] == "Canoe and kayak rack season"
    assert "Canoe and kayak rack season" not in titles(anon_client, "kayak pavilion")
    sql("UPDATE spot_maps SET is_active = FALSE")
    assert [r for r in search(anon_client, "kayak rack") if r["module_id"] == "spots"] == []


def test_a_rental_page_is_listed_once_under_the_season_on_sale(admin_client, anon_client):
    beach = spot_map(admin_client, "Beach")
    sale(admin_client, "Rack season early", [beach], sales_open_at="2029-01-01T00:00",
         starts_at="2030-04-01T00:00", ends_at="2030-10-31T23:59", link_name="racks")
    sale(admin_client, "Rack season now", [beach], link_name="racks")
    assert [(r["title"], r["subtitle"]) for r in search(anon_client, "rack season")] == [("Rack season now", "Beach")]


def test_hiding_reservations_takes_rentals_out_of_the_search(admin_client, anon_client):
    sale(admin_client, "Rack season", [spot_map(admin_client, "Beach")])
    hide("reservations")
    assert search(anon_client, "rack season") == []


def test_facilities_and_programs_are_found_while_they_are_offered(admin_client, anon_client):
    hall = ok(admin_client.post("/api/calendar/facilities", json={"name": "Zebra Hall", "description": "For parties"}), 201)["id"]
    program = ok(admin_client.post("/api/calendar/programs", json={
        "title": "Zebra drawing", "start_date": "2099-06-01", "capacity": 5, "category": "Arts"}), 201)["id"]
    found = {r["title"]: (r["module_label"], r["subtitle"], r["tab"], r["slug"]) for r in search(anon_client, "zebra")}
    assert found == {"Zebra Hall": ("Rental", "For parties", "reserve", f"facility-{hall}"),
                     "Zebra drawing": ("Program", "Arts", "reserve", f"program-{program}")}
    assert titles(anon_client, "parties hall") == ["Zebra Hall"]
    assert titles(anon_client, "arts drawing") == ["Zebra drawing"]
    flip(False, "reservations.reservations")
    assert titles(anon_client, "zebra") == ["Zebra drawing"]
    flip(True, "reservations.reservations")
    flip(False, "reservations.programs")
    assert titles(anon_client, "zebra") == ["Zebra Hall"]


def test_only_so_many_rentals_are_listed(admin_client, anon_client):
    for number in range(9):
        ok(admin_client.post("/api/calendar/facilities", json={"name": f"Shelter {number}"}), 201)
    assert len(search(anon_client, "shelter")) == 8
