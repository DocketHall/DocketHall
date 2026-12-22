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

"""Bills, permits and reservations to pay for, and a stand-in for Stripe."""

import hashlib
import hmac
import json
import time
import uuid

WEBHOOK_SECRET = "whsec_test"


def uid() -> str:
    return uuid.uuid4().hex[:8].upper()


def ok(res, status=200):
    assert res.status_code == status, res.text
    return res.json()


def sql(query, *params):
    from app.db import pool

    with pool.connection() as conn:
        cur = conn.execute(query, params)
        return cur.fetchone() if cur.description else None


def make_bill(admin, **over) -> dict:
    body = {"bill_type": "citation", "payer_name": "Pat Payer", "amount_due": "$100.00", **over}
    return ok(admin.post("/api/payments/bills", json=body), 201)


def make_permit(admin, applicant, fee="$100.00", **over) -> dict:
    tag = uid()
    kind = ok(admin.post("/api/permits/admin/types", json={"name": f"Type {tag}"}), 201)
    use = ok(admin.post("/api/permits/admin/uses", json={"permit_type_id": kind["id"], "name": f"Use {tag}", "fee_amount": fee}), 201)
    return ok(applicant.post("/api/permits", json={
        "permit_type_id": kind["id"], "permit_use_id": use["id"], "applicant_name": "Alex Applicant",
        "property_address": f"{uuid.uuid4().int % 90000 + 10000} Pay St", "accepted_terms": True, **over,
    }), 201)


def make_reservation(fee="$80.00", status="approved", payment_status="unpaid", email="pat@example.com") -> dict:
    hall = sql("INSERT INTO reservable_facilities (name) VALUES (%s) RETURNING id", f"Hall {uid()}")[0]
    number = f"RES-{uid()}"
    row = sql(
        "INSERT INTO facility_reservations (facility_id, reservation_number, facility_name, event_date, requester_name, "
        "requester_email, fee_amount, payment_status, status) "
        "VALUES (%s, %s, 'Hall', CURRENT_DATE, 'Pat', %s, %s, %s, %s) RETURNING id",
        hall, number, email, fee, payment_status, status,
    )
    return {"id": row[0], "number": number}


def make_registration(admin, anon, fee="$50.00", status="confirmed", payment_status="unpaid") -> dict:
    program = ok(admin.post("/api/calendar/programs", json={
        "title": f"Camp {uid()}", "start_date": "2099-06-01", "capacity": 5, "fee_amount": fee}), 201)
    reg = ok(anon.post(f"/api/calendar/programs/{program['id']}/register", json={
        "participant_name": "Kid", "contact_email": "", "contact_phone": "555-0100"}), 201)
    row = sql("UPDATE program_registrations SET status = %s, payment_status = %s WHERE registration_number = %s RETURNING id",
              status, payment_status, reg["registration_number"])
    return {"id": row[0], "number": reg["registration_number"]}


def event(item_type, item_id, cents, *, session_id="", currency="usd", kind="checkout.session.completed",
          payment_status="paid", tenant="default") -> dict:
    return {"type": kind, "data": {"object": {
        "id": session_id or f"cs_test_{uuid.uuid4().hex}", "currency": currency, "amount_total": cents,
        "payment_status": payment_status,
        "metadata": {"item_type": item_type, "item_id": str(item_id), "tenant_slug": tenant},
    }}}


def deliver(client, body, *, secret=WEBHOOK_SECRET, age=0):
    """Post a webhook the way Stripe does, signed with `secret` and `age` seconds old."""
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    ts = str(int(time.time()) - age)
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + raw, hashlib.sha256).hexdigest()
    return client.post("/api/payments/webhook", content=raw, headers={"stripe-signature": f"t={ts},v1={sig}"})


def held(admin, session_id) -> list[dict]:
    return [p for p in ok(admin.get("/api/payments/unapplied")) if p["session_id"] == session_id]
