"""Spots are still sold and cancelled in a city that has switched permits off."""

import uuid

import pytest

from tests.support.modules import leave_out, switch_off
from tests.support.payments import ok, sql, turn_off
from tests.support.questions import agree

SPOTS = "/api/calendar/spots"


@pytest.fixture()
def season(admin_client):
    """A map whose spots come with a permit, on sale for a season: (permit type, map, period, a spot)."""
    tag = uuid.uuid4().hex[:6]
    kind = ok(admin_client.post("/api/permits/admin/types", json={
        "name": f"Storage {tag}", "kind": "annual_license", "expiration_rule": "calendar_year",
    }), 201)["id"]
    made = ok(admin_client.post(f"{SPOTS}/maps", json={"name": f"Harbor {tag}", "permit_type_id": kind}), 201)["id"]
    layout = ok(admin_client.post(f"{SPOTS}/maps/{made}/groups", json={"label": "North", "rows": 1, "cols": 1}), 201)
    period = ok(admin_client.post(f"{SPOTS}/periods", json={
        "name": f"2031 season {tag}", "sales_open_at": "2020-03-01T08:00", "starts_at": "2031-04-01T00:00",
        "ends_at": "2031-10-31T23:59", "price_cents": 4000, "map_ids": [made],
    }), 201)["id"]
    return kind, made, period, layout["groups"][0]["spots"][0]["id"]


def _sell(client, period, spot):
    """Sell the spot at the counter. Returns its booking."""
    sold = ok(client.post(f"{SPOTS}/orders", json={
        "period_id": period, "spot_ids": [spot], "name": "Pat Doe", "payment_method": "cash", "application_received": True,
    }), 201)
    assert sold["payment_status"] == "paid"
    return sold["bookings"][0]


@pytest.mark.parametrize("take_away", [switch_off, leave_out])
def test_a_spot_is_sold_without_a_permit_while_permits_are_off_or_gone(admin_client, season, monkeypatch, take_away):
    _, _, period, spot = season
    take_away(monkeypatch, "permits")
    assert _sell(admin_client, period, spot)["permit_id"] is None
    assert sql("SELECT count(*) FROM permits WHERE applicant_name = 'Pat Doe'") == (0,)


def test_cancelling_revokes_the_permit_even_while_permits_are_off(admin_client, season):
    _, _, period, spot = season
    booking = _sell(admin_client, period, spot)
    assert sql("SELECT status FROM permits WHERE id = %s", booking["permit_id"]) == ("issued",)
    turn_off("permits")
    ok(agree(admin_client, "POST", f"{SPOTS}/bookings/{booking['id']}/cancel", json={}))
    assert sql("SELECT status FROM permits WHERE id = %s", booking["permit_id"]) == ("revoked",)


def test_a_map_keeps_its_choice_of_permit_types_while_permits_are_off(admin_client, season):
    kind, made, _, _ = season
    turn_off("permits")
    assert kind in [choice["id"] for choice in ok(admin_client.get(f"{SPOTS}/permit-types"))]
    ok(admin_client.patch(f"{SPOTS}/maps/{made}", json={"permit_type_id": kind}))
    assert admin_client.patch(f"{SPOTS}/maps/{made}", json={"permit_type_id": 999999}).status_code == 400


def test_a_city_without_permits_still_cancels_a_spot_and_draws_a_map(admin_client, season, monkeypatch):
    kind, made, period, spot = season
    booking = _sell(admin_client, period, spot)
    leave_out(monkeypatch, "permits")
    ok(agree(admin_client, "POST", f"{SPOTS}/bookings/{booking['id']}/cancel", json={}))
    assert ok(admin_client.get(f"{SPOTS}/permit-types")) == []
    assert admin_client.patch(f"{SPOTS}/maps/{made}", json={"permit_type_id": kind}).status_code == 400
    ok(admin_client.patch(f"{SPOTS}/maps/{made}", json={"description": "By the pier"}))


@pytest.mark.parametrize("field", ["sales_open_at", "starts_at", "ends_at"])
def test_a_season_needs_its_times(admin_client, season, field):
    times = {"sales_open_at": "2020-03-01T08:00", "starts_at": "2032-04-01T00:00", "ends_at": "2032-10-31T23:59"}
    res = admin_client.post(f"{SPOTS}/periods", json={"name": "2032", "price_cents": 4000, "map_ids": [season[1]], **times, field: " "})
    assert (res.status_code, [problem["loc"][-1] for problem in res.json()["detail"]]) == (400, [field])
