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

"""Card checkout returns the payer to the page of the thing they reserved."""

from __future__ import annotations

import uuid

import pytest

from app.payments import schema as payments_schema
from app.payments import stripe_routes
from tests.support.payments import sql


@pytest.fixture()
def checkout_form(anon_client, monkeypatch):
    """Start a checkout and return what would have been sent to Stripe."""
    sent: list[dict] = []

    def fake(method, path, secret_key, form_data=None, idempotency_key=""):
        sent.append(form_data or {})
        return {"id": "cs_test_1", "url": "https://checkout.stripe.com/c/pay/cs_test_1"}

    monkeypatch.setattr(payments_schema, "get_active_stripe_secrets", lambda: ("sk_test_1", "whsec_t", "usd"))
    monkeypatch.setattr(payments_schema, "stripe_request", fake)
    monkeypatch.setattr(stripe_routes, "get_app_base_url", lambda *a, **k: "https://city.example")

    def start(item_type, item_id, reference):
        res = anon_client.post(
            "/api/payments/checkout",
            json={"item_type": item_type, "item_id": item_id, "reference_number": reference},
        )
        assert res.status_code == 200, res.text
        return sent[-1]

    return start


def _returns_to(form, page):
    assert form["success_url"] == f"https://city.example{page}?payment=success&session_id={{CHECKOUT_SESSION_ID}}"
    assert form["cancel_url"] == f"https://city.example{page}?payment=cancelled"


def test_a_facility_fee_returns_to_the_facility(admin_client, checkout_form):
    facility = admin_client.post("/api/calendar/facilities", json={"name": "Town Hall"}).json()
    res_id = sql(
        "INSERT INTO facility_reservations "
        "(reservation_number, facility_id, facility_name, event_date, requester_name, status, fee_amount) "
        "VALUES ('RES-T-2', %s, 'Town Hall', CURRENT_DATE + 30, 'Pat', 'approved', '$25.00') RETURNING id",
        facility["id"],
    )[0]
    _returns_to(checkout_form("reservation", res_id, "RES-T-2"), f"/reserve/facility-{facility['id']}-town-hall")


def test_a_program_fee_returns_to_the_program(admin_client, anon_client, checkout_form):
    program = admin_client.post(
        "/api/calendar/programs", json={"title": "Day Camp", "start_date": "2099-06-01", "fee_amount": "$25.00"}
    ).json()["id"]
    reg = anon_client.post(
        f"/api/calendar/programs/{program}/register",
        json={"participant_name": "Kid", "contact_phone": "555-0100"},
    ).json()
    form = checkout_form("program_registration", reg["id"], reg["registration_number"])
    _returns_to(form, f"/reserve/program-{program}-day-camp")


def test_a_spot_payment_returns_to_the_spot_page(admin_client, anon_client, checkout_form):
    made = admin_client.post("/api/calendar/spots/maps", json={"name": f"Room {uuid.uuid4().hex[:6]}"}).json()
    layout = admin_client.post(
        f"/api/calendar/spots/maps/{made['id']}/groups", json={"label": "North", "rows": 1, "cols": 1}
    ).json()
    period = admin_client.post("/api/calendar/spots/periods", json={
        "name": "Lockers 2031", "sales_open_at": "2020-03-01T08:00", "starts_at": "2031-04-01T00:00",
        "ends_at": "2031-10-31T23:59", "price_cents": 4000, "map_ids": [made["id"]], "pay_later_days": 7,
    }).json()
    order = anon_client.post("/api/calendar/spots/public/orders", json={
        "period_id": period["id"], "spot_ids": [layout["groups"][0]["spots"][0]["id"]],
        "name": "Pat Doe", "email": "pat@example.com",
    }).json()
    details = anon_client.post(
        f"/api/calendar/spots/public/orders/{order['order_number']}/details",
        data={"payload": "{}"},
        headers={"X-Requested-With": "fetch"},
    )
    assert details.status_code == 200, details.text
    _returns_to(checkout_form("spot_order", order["id"], order["order_number"]), "/reserve/lockers")
