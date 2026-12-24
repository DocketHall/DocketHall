"""Every sale on a Pick-a-Spot map can issue a permit without a review, so choosing which one is up to permit staff."""

from tests.support.integrations import staff
from tests.support.payments import ok, uid

SPOTS = "/api/calendar/spots"


def test_only_staff_who_manage_permits_choose_the_permit_of_a_map(admin_client):
    kinds = [ok(admin_client.post("/api/permits/admin/types", json={"name": f"Slip {uid()}"}), 201)["id"] for _ in range(2)]
    clerk, permit_clerk = staff("calendar.manage"), staff("calendar.manage", "permits.manage")
    refused = clerk.post(f"{SPOTS}/maps", json={"name": "Pier", "permit_type_id": kinds[0]})
    assert (refused.status_code, "manage permits" in refused.json()["detail"]) == (403, True)
    pier = ok(clerk.post(f"{SPOTS}/maps", json={"name": "Pier"}), 201)["id"]
    url = f"{SPOTS}/maps/{pier}"
    assert clerk.patch(url, json={"permit_type_id": kinds[0]}).status_code == 403
    ok(permit_clerk.patch(url, json={"permit_type_id": kinds[0]}))
    for other in (kinds[1], None):
        assert clerk.patch(url, json={"permit_type_id": other}).status_code == 403
    # What was chosen stays, and the rest of the map can still be edited.
    changed = ok(clerk.patch(url, json={"permit_type_id": kinds[0], "description": "By the lake"}))
    assert (changed["permit_type_id"], changed["description"]) == (kinds[0], "By the lake")
    ok(permit_clerk.patch(url, json={"permit_type_id": None}))


def test_calendar_staff_sell_spots_whose_permit_was_chosen_for_them(admin_client):
    kind = ok(admin_client.post("/api/permits/admin/types", json={"name": f"Slip {uid()}"}), 201)["id"]
    pier = ok(admin_client.post(f"{SPOTS}/maps", json={"name": "Pier", "permit_type_id": kind}), 201)["id"]
    clerk = staff("calendar.manage")
    layout = ok(clerk.post(f"{SPOTS}/maps/{pier}/groups", json={"rows": 1, "cols": 1}), 201)
    period = ok(clerk.post(f"{SPOTS}/periods", json={
        "name": "Season", "sales_open_at": "2020-03-01T08:00", "starts_at": "2031-04-01T00:00", "ends_at": "2031-10-31T23:59",
        "price_cents": 4000, "map_ids": [pier]}), 201)["id"]
    sold = ok(clerk.post(f"{SPOTS}/orders", json={
        "period_id": period, "spot_ids": [layout["groups"][0]["spots"][0]["id"]], "name": "Pat", "payment_method": "cash",
        "application_received": True}), 201)
    assert sold["bookings"][0]["permit_id"]
