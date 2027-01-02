"""Somebody outside city hall, such as a dock association, can run the spots and nothing else of the calendar."""

from tests.support.integrations import staff
from tests.support.payments import ok

SPOTS = "/api/calendar/spots"


def test_the_spots_permission_opens_the_spots_only(admin_client):
    harbor = ok(admin_client.post(f"{SPOTS}/maps", json={"name": "Harbor"}), 201)
    association = staff("spots.manage")
    assert [m["id"] for m in ok(association.get(f"{SPOTS}/maps"))] == [harbor["id"]]
    ok(association.post(f"{SPOTS}/maps/{harbor['id']}/groups", json={"rows": 1, "cols": 2}), 201)
    for address in ("/api/calendar/events", "/api/calendar/facilities", "/api/calendar/reservations", "/api/calendar/programs"):
        assert association.get(address).status_code == 403, address


def test_whoever_manages_all_reservations_manages_the_spots_too(admin_client):
    ok(staff("calendar.manage").get(f"{SPOTS}/periods"))
    assert staff("notices.manage").get(f"{SPOTS}/periods").status_code == 403


def test_the_menu_has_the_spots_for_them_and_no_calendar(admin_client):
    shown = {item["section"] for m in ok(staff("spots.manage").get("/api/modules"))["modules"] for g in m["nav_groups"] for item in g["items"]}
    assert "spots" in shown and "calendar-manage/events" not in shown
