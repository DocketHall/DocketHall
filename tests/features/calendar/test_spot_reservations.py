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

"""Spot reservations."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid

import pytest

from app import stripe_api
from tests.support.assistant import sql
from tests.support.mailbox import working_mail
from tests.support.pdf_files import small_pdf
from tests.support.questions import agree


def _setup(admin_client, **period_overrides):
    tag = uuid.uuid4().hex[:6]
    ptype = admin_client.post(
        "/api/permits/admin/types",
        json={"name": f"Storage {tag}", "kind": "annual_license", "expiration_rule": "calendar_year"},
    )
    assert ptype.status_code == 201, ptype.text
    created = admin_client.post(
        "/api/calendar/spots/maps", json={"name": f"Harbor {tag}", "permit_type_id": ptype.json()["id"]}
    )
    assert created.status_code == 201, created.text
    map_id = created.json()["id"]
    layout = admin_client.post(
        f"/api/calendar/spots/maps/{map_id}/groups", json={"label": "North", "rows": 2, "cols": 2}
    )
    assert layout.status_code == 201, layout.text
    spots = {s["label"]: s["id"] for s in layout.json()["groups"][0]["spots"]}
    body = {
        "name": f"2031 season {tag}",
        "sales_open_at": "2020-03-01T08:00",
        "starts_at": "2031-04-01T00:00",
        "ends_at": "2031-10-31T23:59",
        "price_cents": 4000,
        "map_ids": [map_id],
        "fields": [{"key": "color", "label": "Color", "required": True}],
        "waiver_text": "I accept the rules.",
        "address_required": True,
        "attachment_required": True,
        "attachment_label": "Proof of residency",
    }
    body.update(period_overrides)
    period = admin_client.post("/api/calendar/spots/periods", json=body)
    assert period.status_code == 201, period.text
    return map_id, period.json()["id"], spots

WEBHOOK_SECRET = "whsec_spots"

@pytest.fixture()
def stripe_calls(monkeypatch):
    """Turn online payments on and record what would have been sent to Stripe."""
    from app.payments import stripe_routes

    calls: list[tuple] = []

    def fake(method, path, secret_key, form_data=None, idempotency_key=""):
        calls.append((method, path, form_data or {}, idempotency_key))
        if method == "GET":
            return {"payment_intent": "pi_test_1"}
        if path == "/v1/refunds":
            return {"id": "re_test_1"}
        return {"id": "cs_test_abc", "url": "https://checkout.stripe.com/c/pay/cs_test_abc"}

    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", WEBHOOK_SECRET, "usd"))
    monkeypatch.setattr(stripe_api, "stripe_request", fake)
    monkeypatch.setattr(stripe_routes, "get_app_base_url", lambda *a, **k: "https://city.example")
    return calls

def _hold(client, period_id, spot_ids, email=None):
    return client.post(
        "/api/calendar/spots/public/orders",
        json={
            "period_id": period_id,
            "spot_ids": spot_ids,
            "name": "Pat Doe",
            "email": email or f"{uuid.uuid4().hex[:8]}@example.com",
        },
    )

def _details(client, order, *, file=True, color="red", accepted=True):
    payload = {
        "address": "1 Main St",
        "waiver_accepted": accepted,
        "answers": {str(b["id"]): {"color": color} for b in order["bookings"]},
    }
    return client.post(
        f"/api/calendar/spots/public/orders/{order['order_number']}/details",
        data={"payload": json.dumps(payload)},
        files={"file": ("proof.pdf", small_pdf("proof"), "application/pdf")} if file else None,
    )

def _pay(client, order, amount=None, session_id=None):
    payload = json.dumps(
        {
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "id": session_id or f"cs_test_{uuid.uuid4().hex}",
                    "payment_status": "paid",
                    "amount_total": amount if amount is not None else order["total_cents"],
                    "currency": "usd",
                    "metadata": {"item_type": "spot_order", "item_id": str(order["id"])},
                }
            },
        }
    ).encode()
    ts = str(int(time.time()))
    sig = hmac.new(WEBHOOK_SECRET.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
    return client.post("/api/payments/webhook", content=payload, headers={"stripe-signature": f"t={ts},v1={sig}"})

def _states(client, period_id, map_id):
    res = client.get(f"/api/calendar/spots/public/periods/{period_id}/maps/{map_id}")
    assert res.status_code == 200, res.text
    return {s["label"]: s["state"] for g in res.json()["groups"] for s in g["spots"]}

def _staff_orders(admin_client, period_id):
    return admin_client.get(f"/api/calendar/spots/orders?period_id={period_id}").json()


def test_staff_routes_require_the_calendar_permission(applicant_client, anon_client):
    for path in ("/api/calendar/spots/maps", "/api/calendar/spots/periods", "/api/calendar/spots/orders?period_id=1"):
        assert anon_client.get(path).status_code == 401
        assert applicant_client.get(path).status_code == 403
    assert applicant_client.get("/api/calendar/spots/orders/1/attachment").status_code == 403
    assert agree(applicant_client, "POST", "/api/calendar/spots/bookings/1/cancel", json={}).status_code == 403


def test_a_map_keeps_how_it_is_drawn(admin_client, anon_client):
    map_id, period_id, _spots = _setup(admin_client)
    url = f"/api/calendar/spots/public/periods/{period_id}/maps/{map_id}"
    keys = ("scene_above", "scene_below", "group_style")
    assert [anon_client.get(url).json()[k] for k in keys] == ["", "", ""]
    chosen = {"scene_above": "lake", "scene_below": "road", "group_style": "rack"}
    assert admin_client.patch(f"/api/calendar/spots/maps/{map_id}", json=chosen).status_code == 200
    assert [anon_client.get(url).json()[k] for k in keys] == ["lake", "road", "rack"]
    refused = admin_client.patch(f"/api/calendar/spots/maps/{map_id}", json={"scene_above": "volcano"})
    assert refused.status_code == 422


def test_layout_numbers_spots_and_rejects_duplicates(admin_client):
    map_id, _, spots = _setup(admin_client)
    assert list(spots) == ["1", "2", "3", "4"]
    clash = admin_client.post(f"/api/calendar/spots/maps/{map_id}/groups", json={"rows": 1, "cols": 2})
    assert clash.status_code == 409
    more = admin_client.post(f"/api/calendar/spots/maps/{map_id}/groups", json={"rows": 1, "cols": 2, "first_number": 5})
    assert more.status_code == 201


def test_hold_pay_and_permit_that_expires_with_the_season(admin_client, anon_client, stripe_calls):
    map_id, period_id, spots = _setup(admin_client)
    held = _hold(anon_client, period_id, [spots["1"], spots["2"]])
    assert held.status_code == 201, held.text
    order = held.json()
    assert order["total_cents"] == 8000
    assert _states(anon_client, period_id, map_id) == {"1": "taken", "2": "taken", "3": "open", "4": "open"}
    assert _hold(anon_client, period_id, [spots["2"], spots["3"]]).status_code == 409
    assert _states(anon_client, period_id, map_id)["3"] == "open", "a failed hold must not keep any spot"

    checkout = {"item_type": "spot_order", "item_id": order["id"], "reference_number": order["order_number"]}
    assert anon_client.post("/api/payments/checkout", json=checkout).status_code == 400
    assert _details(anon_client, order, file=False).status_code == 400
    assert _details(anon_client, order, accepted=False).status_code == 400
    assert _details(anon_client, order, color="").status_code == 400
    assert _details(anon_client, order).status_code == 200
    wrong = dict(checkout, reference_number="SPT-2031-WRONG")
    assert anon_client.post("/api/payments/checkout", json=wrong).status_code == 404
    started = anon_client.post("/api/payments/checkout", json=checkout)
    assert started.status_code == 200, started.text
    form = stripe_calls[-1][2]
    assert form["line_items[0][price_data][unit_amount]"] == "8000"
    assert 30 * 60 < int(form["expires_at"]) - time.time() <= 32 * 60

    session_id = f"cs_test_{uuid.uuid4().hex}"
    assert _pay(anon_client, order, session_id=session_id).status_code == 200
    assert _pay(anon_client, order, session_id=session_id).status_code == 200
    [saved] = _staff_orders(admin_client, period_id)
    assert (saved["status"], saved["payment_status"], saved["has_attachment"]) == ("confirmed", "paid", True)
    name, email, label = saved["buyer_name"], saved["buyer_email"], saved["bookings"][0]["spot_label"]
    for words, found in ((f"{email} {' '.join(reversed(name.split()))}", 1), (label, 1), (f"{name} nobody", 0), ("", 1)):
        listed = admin_client.get("/api/calendar/spots/orders", params={"period_id": period_id, "q": words}).json()
        assert len(listed) == found, words
    permit_ids = [b["permit_id"] for b in saved["bookings"]]
    assert all(permit_ids) and len(set(permit_ids)) == 2
    permit = admin_client.get(f"/api/permits/{permit_ids[0]}").json()
    assert permit["status"] == "issued"
    assert str(permit["expires_at"]).startswith("2031-10-31")
    proof = admin_client.get(f"/api/calendar/spots/orders/{saved['id']}/attachment")
    assert proof.status_code == 200 and proof.content == small_pdf("proof")
    public = anon_client.get(f"/api/calendar/spots/public/periods/{period_id}/maps/{map_id}").text
    assert "Pat Doe" not in public


def test_expired_hold_frees_the_spot_and_a_late_payment_is_held_for_staff(admin_client, anon_client, stripe_calls):
    from app.db import pool

    map_id, period_id, spots = _setup(admin_client)
    first = _hold(anon_client, period_id, [spots["1"]]).json()
    with pool.connection() as conn:
        conn.execute("UPDATE spot_orders SET hold_expires_at = now() - interval '1 minute' WHERE id = %s", (first["id"],))
    assert _states(anon_client, period_id, map_id)["1"] == "open"
    second = _hold(anon_client, period_id, [spots["1"]])
    assert second.status_code == 201
    assert _pay(anon_client, first).status_code == 200
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT reason FROM unapplied_payments WHERE item_type = 'spot_order' AND item_id = %s", (first["id"],)
        ).fetchone()
    assert row and "taken" in row[0]


def test_release_and_hold_limit(admin_client, anon_client, stripe_calls):
    map_id, period_id, spots = _setup(admin_client)
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    orders = [_hold(anon_client, period_id, [spots[n]], email).json() for n in ("1", "2", "3")]
    assert _hold(anon_client, period_id, [spots["4"]], email).status_code == 429
    released = anon_client.delete(f"/api/calendar/spots/public/orders/{orders[0]['order_number']}")
    assert released.status_code == 200
    assert _states(anon_client, period_id, map_id)["1"] == "open"


def test_sales_that_have_not_opened_refuse_holds(admin_client, anon_client, stripe_calls):
    _, period_id, spots = _setup(admin_client, sales_open_at="2030-03-01T08:00")
    assert _hold(anon_client, period_id, [spots["1"]]).status_code == 409


def test_after_sales_close_only_staff_can_reserve(admin_client, anon_client, stripe_calls):
    _, period_id, spots = _setup(admin_client, sales_close_at="2020-04-01T17:00")
    assert _hold(anon_client, period_id, [spots["1"]]).status_code == 409
    listed = anon_client.get("/api/calendar/spots/public").json()["periods"]
    [period] = [p for p in listed if p["id"] == period_id]
    assert (period["on_sale"], period["sales_closed"]) == (False, True)
    assert _counter_sale(admin_client, period_id, spots["1"]).status_code == 201


def test_staff_can_reserve_before_sales_open(admin_client):
    _, period_id, spots = _setup(admin_client, sales_open_at="2030-03-01T08:00")
    assert _counter_sale(admin_client, period_id, spots["1"]).status_code == 201


def test_sales_must_close_after_they_open(admin_client):
    map_id, period_id, _ = _setup(admin_client)
    body = {
        "name": "Backwards", "sales_open_at": "2030-03-01T08:00", "sales_close_at": "2030-03-01T08:00",
        "starts_at": "2031-04-01T00:00", "ends_at": "2031-10-31T23:59", "price_cents": 4000, "map_ids": [map_id],
    }
    refused = admin_client.post("/api/calendar/spots/periods", json=body)
    first, second = refused.json()["detail"]
    assert (refused.status_code, first["msg"]) == (400, "Sales must close after they open")
    assert (first["loc"][-1], second["loc"][-1]) == ("sales_close_at", "sales_open_at")


def test_a_hold_made_in_time_can_be_paid_after_sales_close(admin_client, anon_client, stripe_calls):
    _, period_id, spots = _setup(admin_client)
    order = _hold(anon_client, period_id, [spots["1"]]).json()
    sql("UPDATE spot_periods SET sales_close_at = now() - interval '1 minute' WHERE id = %s", period_id)
    assert _hold(anon_client, period_id, [spots["2"]]).status_code == 409
    assert _details(anon_client, order).status_code == 200
    checkout = {"item_type": "spot_order", "item_id": order["id"], "reference_number": order["order_number"]}
    assert anon_client.post("/api/payments/checkout", json=checkout).status_code == 200
    assert _pay(anon_client, order).status_code == 200
    [saved] = _staff_orders(admin_client, period_id)
    assert (saved["status"], saved["payment_status"]) == ("confirmed", "paid")


def test_copying_a_season_moves_when_its_sales_close(admin_client):
    for closes, moved in (("2031-06-30T17:00", "2032-06-30T17:00"), ("", "")):
        _, period_id, _ = _setup(admin_client, sales_close_at=closes)
        copied = admin_client.post(f"/api/calendar/spots/periods/{period_id}/copy")
        assert (copied.status_code, copied.json()["sales_close_at"]) == (201, moved)


def _counter_sale(client, period_id, spot_id):
    return client.post("/api/calendar/spots/orders", json={
        "period_id": period_id, "spot_ids": [spot_id], "name": "Walk In", "address": "2 Side St",
        "payment_method": "check", "payment_ref": "1042", "application_received": True,
        "answers": {str(spot_id): {"color": "blue"}},
    })


def test_my_account_lists_the_spots_reserved_with_a_confirmed_address(admin_client, anon_client):
    _, period_id, spots = _setup(admin_client)
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    sold = admin_client.post("/api/calendar/spots/orders", json={
        "period_id": period_id, "spot_ids": [spots["1"]], "name": "Walk In", "email": email, "address": "2 Side St",
        "payment_method": "check", "payment_ref": "1042", "application_received": True,
        "answers": {str(spots["1"]): {"color": "blue"}},
    })
    assert sold.status_code == 201, sold.text

    def listed():
        lists = admin_client.get("/api/my-account/summary").json()["module_lists"]
        return [item for found in lists if found["id"] == "spots" for item in found["items"]]

    [before] = sql("SELECT email, email_verified FROM users WHERE username = 'admin'")
    try:
        sql("UPDATE users SET email = %s, email_verified = FALSE WHERE username = 'admin'", email)
        assert listed() == []
        sql("UPDATE users SET email_verified = TRUE WHERE username = 'admin'")
        [item] = listed()
        assert item["status"] == "confirmed" and sold.json()["order_number"] in item["detail"]
    finally:
        sql("UPDATE users SET email = %s, email_verified = %s WHERE username = 'admin'", before[0], before[1])


def test_online_holds_are_refused_when_payments_are_off(admin_client, anon_client):
    _, period_id, spots = _setup(admin_client)
    assert _hold(anon_client, period_id, [spots["1"]]).status_code == 400


def test_counter_sale_then_cancel_with_refund(admin_client, anon_client):
    map_id, period_id, spots = _setup(admin_client)
    body = {
        "period_id": period_id,
        "spot_ids": [spots["4"]],
        "name": "Walk In",
        "address": "2 Side St",
        "payment_method": "check",
        "answers": {str(spots["4"]): {"color": "blue"}},
    }
    assert admin_client.post("/api/calendar/spots/orders", json=body).status_code == 400
    body["application_received"] = True
    assert admin_client.post("/api/calendar/spots/orders", json=body).status_code == 400
    body["payment_ref"] = "1042"
    sold = admin_client.post("/api/calendar/spots/orders", json=body)
    assert sold.status_code == 201, sold.text
    [booking] = sold.json()["bookings"]
    assert _states(anon_client, period_id, map_id)["4"] == "taken"

    tagged = admin_client.patch(f"/api/calendar/spots/bookings/{booking['id']}", json={"tag_number": "S-77"})
    assert tagged.status_code == 200
    assert agree(admin_client, "DELETE", f"/api/calendar/spots/maps/{map_id}").status_code == 409

    permit_url = f"/api/permits/{booking['permit_id']}"
    assert admin_client.get(permit_url).json()["purchased"] is True
    by_hand = admin_client.post(f"{permit_url}/revoke")
    assert by_hand.status_code == 409 and "Cancel the purchase" in by_hand.text

    url = f"/api/calendar/spots/bookings/{booking['id']}/cancel"
    assert agree(admin_client, "POST", url, json={"refund": True}).status_code == 400
    cancelled = agree(admin_client, "POST", url, json={"refund": True, "refund_ref": "2001"})
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["payment_status"] == "refunded"
    assert _states(anon_client, period_id, map_id)["4"] == "open"
    revoked = admin_client.get(permit_url).json()
    assert (revoked["status"], revoked["payment_status"]) == ("revoked", "refunded")
    assert (revoked["revocation_reason"], revoked["revoked_from_status"]) == ("The spot reservation was cancelled.", "")
    back = admin_client.post(f"{permit_url}/reinstate")
    assert back.status_code == 409
    assert agree(admin_client, "POST", url, json={}).status_code == 409


def test_card_refund_goes_to_stripe_once(admin_client, anon_client, stripe_calls):
    _, period_id, spots = _setup(admin_client)
    order = _hold(anon_client, period_id, [spots["1"], spots["2"]]).json()
    _details(anon_client, order)
    _pay(anon_client, order)
    [saved] = _staff_orders(admin_client, period_id)
    booking = saved["bookings"][0]
    done = agree(admin_client, "POST", f"/api/calendar/spots/bookings/{booking['id']}/cancel", json={"refund": True})
    assert done.status_code == 200, done.text
    assert (done.json()["status"], done.json()["payment_status"]) == ("confirmed", "partial_refund")
    refunds = [c for c in stripe_calls if c[1] == "/v1/refunds"]
    assert len(refunds) == 1
    assert refunds[0][2] == {"payment_intent": "pi_test_1", "amount": "4000", "metadata[started_in]": "dockethall"}
    assert refunds[0][3].endswith(f"-{booking['id']}")


@pytest.mark.parametrize("status", ["failed", "canceled"])
def test_a_card_refund_that_stripe_did_not_make_cancels_nothing(admin_client, anon_client, stripe_calls, monkeypatch, status):
    map_id, period_id, spots = _setup(admin_client)
    order = _hold(anon_client, period_id, [spots["1"]]).json()
    assert _details(anon_client, order).status_code == 200
    assert _pay(anon_client, order, session_id="cs_test_paid").status_code == 200
    [booking] = _staff_orders(admin_client, period_id)[0]["bookings"]

    accepted = stripe_api.stripe_request

    def refused(method, path, *args, **kwargs):
        answer = accepted(method, path, *args, **kwargs)
        return {**answer, "status": status} if path == "/v1/refunds" else answer

    monkeypatch.setattr(stripe_api, "stripe_request", refused)
    res = agree(admin_client, "POST", f"/api/calendar/spots/bookings/{booking['id']}/cancel", json={"refund": True})
    assert res.status_code == 409, res.text
    assert "Stripe could not refund the card" in res.json()["detail"]
    [kept] = _staff_orders(admin_client, period_id)
    assert (kept["status"], kept["payment_status"], kept["bookings"][0]["status"]) == ("confirmed", "paid", "confirmed")


def test_copy_moves_a_period_one_year_and_leaves_it_off(admin_client):
    _, period_id, _ = _setup(admin_client)
    copied = admin_client.post(f"/api/calendar/spots/periods/{period_id}/copy")
    assert copied.status_code == 201, copied.text
    body = copied.json()
    assert body["starts_at"] == "2032-04-01T00:00"
    assert body["name"].startswith("2032 season")
    assert body["is_active"] is False


def test_abandoned_holds_do_not_block_deletion(admin_client, anon_client, stripe_calls):
    map_id, period_id, spots = _setup(admin_client)
    held = _hold(anon_client, period_id, [next(iter(spots.values()))])
    assert held.status_code == 201, held.text
    order = held.json()
    assert agree(admin_client, "DELETE", f"/api/calendar/spots/maps/{map_id}").status_code == 409
    anon_client.delete(f"/api/calendar/spots/public/orders/{order['order_number']}")
    assert agree(admin_client, "DELETE", f"/api/calendar/spots/periods/{period_id}").status_code == 200
    assert agree(admin_client, "DELETE", f"/api/calendar/spots/maps/{map_id}").status_code == 200


def test_promise_to_pay_holds_the_spot_until_staff_record_the_check(admin_client, anon_client):
    map_id, period_id, spots = _setup(admin_client, pay_later_days=7, pay_later_instructions="Use the drop box.")
    held = _hold(anon_client, period_id, [spots["1"]])
    assert held.status_code == 201, held.text
    order = held.json()
    url = f"/api/calendar/spots/public/orders/{order['order_number']}/pay-later"
    assert anon_client.post(url).status_code == 400, "details come first"
    assert _details(anon_client, order).status_code == 200
    promised = anon_client.post(url)
    assert promised.status_code == 200, promised.text
    assert promised.json()["status"] == "awaiting_payment" and promised.json()["pay_by"]
    assert promised.json()["other_ways_to_pay"] == "Use the drop box."
    assert _states(anon_client, period_id, map_id)["1"] == "taken"
    [waiting] = _staff_orders(admin_client, period_id)
    assert waiting["bookings"][0]["permit_id"] is None, "no permit until the money arrives"

    pay = f"/api/calendar/spots/orders/{waiting['id']}/payment"
    assert anon_client.post(pay, json={"payment_ref": "1"}).status_code == 401
    assert admin_client.post(pay, json={}).status_code == 400
    paid = admin_client.post(pay, json={"payment_ref": "3001"})
    assert paid.status_code == 200, paid.text
    assert paid.json()["payment_status"] == "paid" and paid.json()["bookings"][0]["permit_id"]
    assert admin_client.post(pay, json={"payment_ref": "3001"}).status_code == 409


def test_an_unkept_promise_frees_the_spot_and_staff_can_release_one(admin_client, anon_client):
    from app.db import pool

    map_id, period_id, spots = _setup(admin_client, pay_later_days=7)
    orders = []
    for label in ("1", "2"):
        order = _hold(anon_client, period_id, [spots[label]]).json()
        _details(anon_client, order)
        assert anon_client.post(f"/api/calendar/spots/public/orders/{order['order_number']}/pay-later").status_code == 200
        orders.append(order)
    with pool.connection() as conn:
        conn.execute("UPDATE spot_orders SET hold_expires_at = now() - interval '1 minute' WHERE id = %s", (orders[0]["id"],))
    assert _states(anon_client, period_id, map_id)["1"] == "open"
    assert agree(admin_client, "POST", f"/api/calendar/spots/orders/{orders[1]['id']}/release").status_code == 200
    assert _states(anon_client, period_id, map_id)["2"] == "open"


def test_a_spot_permit_cannot_be_applied_for_or_renewed_without_a_spot(admin_client, anon_client, applicant_client):
    map_id, period_id, spots = _setup(admin_client)
    catalog = admin_client.get("/api/permits/catalog").json()
    type_id = next(m for m in admin_client.get("/api/calendar/spots/maps").json() if m["id"] == map_id)["permit_type_id"]
    assert next(t for t in catalog["types"] if t["id"] == type_id)["comes_with_purchase"] is True
    use = admin_client.post("/api/permits/admin/uses", json={"permit_type_id": type_id, "name": "Rack slot"})
    assert use.status_code == 201, use.text
    application = {
        "permit_type_id": type_id, "permit_use_id": use.json()["id"], "applicant_name": "Pat Doe",
        "applicant_email": "pat@example.com", "property_address": "1 Main St", "accepted_terms": True,
    }
    for client in (applicant_client, admin_client):
        refused = client.post("/api/permits", json=application)
        assert refused.status_code == 409, refused.text
        assert "reservation" in refused.json()["detail"]

    sold = admin_client.post("/api/calendar/spots/orders", json={
        "period_id": period_id, "spot_ids": [spots["1"]], "name": "Walk In", "payment_ref": "9",
        "application_received": True, "answers": {str(spots["1"]): {"color": "blue"}},
    })
    permit_id = sold.json()["bookings"][0]["permit_id"]
    assert agree(admin_client, "POST", f"/api/permits/{permit_id}/renew").status_code == 409

    # Turning the map off gives the ordinary application back.
    assert admin_client.patch(f"/api/calendar/spots/maps/{map_id}", json={"is_active": False}).status_code == 200
    assert admin_client.post("/api/permits", json=application).status_code == 201


def test_buyer_without_an_account_can_attach_a_large_file(admin_client, anon_client, stripe_calls):
    _, period_id, spots = _setup(admin_client)
    held = _hold(anon_client, period_id, [next(iter(spots.values()))])
    assert held.status_code == 201, held.text
    order = held.json()
    payload = {
        "address": "1 Main St", "waiver_accepted": True,
        "answers": {str(b["id"]): {"color": "red"} for b in order["bookings"]},
    }

    def send(size):
        return anon_client.post(
            f"/api/calendar/spots/public/orders/{order['order_number']}/details",
            data={"payload": json.dumps(payload)},
            files={"file": ("proof.pdf", small_pdf(size=size), "application/pdf")},
        )

    assert send(5 * 1024 * 1024).status_code == 200
    assert send(8 * 1024 * 1024 + 1).status_code == 413
    assert send(10 * 1024 * 1024).status_code == 413


def test_assistant_does_not_offer_a_permit_comes_with_purchase(admin_client):
    from app.modules.permits.handlers import find_permit_choice
    from app.db import pool
    from fastapi import HTTPException

    map_id, _, _ = _setup(admin_client)
    with pool.connection() as conn:
        name = conn.execute(
            "SELECT t.name FROM permit_types t JOIN spot_maps m ON m.permit_type_id = t.id WHERE m.id = %s", (map_id,)
        ).fetchone()[0]
    with pytest.raises(HTTPException) as refused:
        find_permit_choice({"permit_type_name": name})
    assert refused.value.status_code == 409


@pytest.mark.parametrize(("refund", "told"), [
    (True, "A refund of $40.00 was recorded, reference 2001."),
    (False, "No refund was made."),
])
def test_the_buyer_is_emailed_when_staff_cancel_a_spot(admin_client, monkeypatch, refund, told):
    waiting = working_mail(monkeypatch)
    map_id, period_id, spots = _setup(admin_client)
    sold = admin_client.post("/api/calendar/spots/orders", json={
        "period_id": period_id, "spot_ids": [spots["4"]], "name": "Walk In", "email": "walk@example.com", "address": "2 Side St",
        "payment_method": "check", "payment_ref": "1042", "application_received": True,
        "answers": {str(spots["4"]): {"color": "blue"}},
    })
    assert sold.status_code == 201, sold.text
    [booking] = sold.json()["bookings"]
    before = len(waiting())
    res = agree(admin_client, "POST", f"/api/calendar/spots/bookings/{booking['id']}/cancel", json={"refund": refund, "refund_ref": "2001" if refund else ""})
    assert res.status_code == 200, res.text
    [(to, subject, body)] = [m for m in waiting()[before:] if "Reservation cancelled" in m[1]]
    assert (to, subject) == ("walk@example.com", f"[DocketHall] Reservation cancelled: {sold.json()['order_number']}")
    assert told in body and "#4 (" in body and "The permit that came with this spot is revoked." in body


def test_a_refund_marks_only_the_cancelled_spots_permit(admin_client):
    from tests.support.payments import sql

    _, period_id, spots = _setup(admin_client)
    sold = [admin_client.post("/api/calendar/spots/orders", json={
        "period_id": period_id, "spot_ids": [spots[label]], "name": "Walk In", "address": "2 Side St", "payment_method": "check",
        "payment_ref": "1042", "application_received": True, "answers": {str(spots[label]): {"color": "blue"}},
    }) for label in ("1", "2")]
    [first, second] = [r.json()["bookings"][0] for r in sold]
    res = agree(admin_client, "POST", f"/api/calendar/spots/bookings/{first['id']}/cancel", json={"refund": True, "refund_ref": "2001"})
    assert res.status_code == 200, res.text
    paid = dict(sql("SELECT json_object_agg(b.id, p.payment_status) FROM spot_bookings b JOIN permits p ON p.id = b.permit_id")[0])
    assert (paid[str(first["id"])], paid[str(second["id"])]) == ("refunded", "paid")


def test_no_order_means_nothing_is_said_to_have_been_paid(admin_client):
    from app.db import pool
    from app.modules.spots.orders import paid_text

    _, period_id, spots = _setup(admin_client)
    sold = admin_client.post("/api/calendar/spots/orders", json={
        "period_id": period_id, "spot_ids": [spots["1"]], "name": "Walk In", "address": "2 Side St", "payment_method": "check",
        "payment_ref": "1042", "application_received": True, "answers": {str(spots["1"]): {"color": "blue"}},
    })
    assert sold.status_code == 201, sold.text
    with pool.connection() as conn:
        assert "Amount paid: $40.00" in paid_text(conn, sold.json()["id"])
        assert paid_text(conn, sold.json()["id"] + 1000) == ""
