"""Spots are still sold and cancelled in a city that has switched permits off."""

import uuid

import pytest

from tests.support.payments import ok, sql

SPOTS = "/api/calendar/spots"


def _switch_permits(on):
    sql("UPDATE core_modules SET enabled = %s WHERE module_id = 'permits'", on)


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


def test_a_spot_is_sold_without_a_permit_while_permits_are_off(admin_client, season):
    _, _, period, spot = season
    _switch_permits(False)
    assert _sell(admin_client, period, spot)["permit_id"] is None
    assert sql("SELECT count(*) FROM permits WHERE applicant_name = 'Pat Doe'") == (0,)


def test_cancelling_revokes_the_permit_even_while_permits_are_off(admin_client, season):
    _, _, period, spot = season
    booking = _sell(admin_client, period, spot)
    assert sql("SELECT status FROM permits WHERE id = %s", booking["permit_id"]) == ("issued",)
    _switch_permits(False)
    ok(admin_client.post(f"{SPOTS}/bookings/{booking['id']}/cancel", json={}))
    assert sql("SELECT status FROM permits WHERE id = %s", booking["permit_id"]) == ("revoked",)


def test_a_map_keeps_its_choice_of_permit_types_while_permits_are_off(admin_client, season):
    kind, made, _, _ = season
    _switch_permits(False)
    assert kind in [choice["id"] for choice in ok(admin_client.get(f"{SPOTS}/permit-types"))]
    ok(admin_client.patch(f"{SPOTS}/maps/{made}", json={"permit_type_id": kind}))
    assert admin_client.patch(f"{SPOTS}/maps/{made}", json={"permit_type_id": 999999}).status_code == 400
