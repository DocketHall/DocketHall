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

"""Bills, accounts, permits and reservations to pay for, staff to handle them, and a stand-in for Stripe."""

import hashlib
import hmac
import io
import json
import time
import urllib.error
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from tests.support.waiting import blocked_sessions, wait_until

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


def post_bill(client, body) -> dict:
    """Add a bill as staff do, and check that it was added.

    A citation needs a description. No bill can be entered already overdue: a past due date is set afterwards.
    """
    from app.civic_time import city_today

    past = ""
    if body.get("bill_type") == "citation":
        body = {"description": "Parking", **body}
    if body.get("due_date") and body["due_date"] < city_today().isoformat():
        body = dict(body)
        past = body.pop("due_date")
    made = ok(client.post("/api/payments/bills", json=body), 201)
    if past:
        sql("UPDATE municipal_bills SET due_date = %s WHERE id = %s", past, made["id"])
        made["due_date"] = past
    return made


def make_bill(admin, **over) -> dict:
    return post_bill(admin, {"bill_type": "citation", "payer_name": "Pat Payer", "amount_due": "$100.00", **over})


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
    number = f"RES-2026-0001-{uuid.uuid4().hex[:8].upper()}"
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


def clerk(*permissions):
    """A signed-in staff member who holds only `permissions`."""
    from app.main import app
    from fastapi.testclient import TestClient

    name = f"clerk_{uid().lower()}"
    client = TestClient(app, headers={"X-Requested-With": "test"})
    ok(client.post("/api/register", json={"first_name": "Pat", "username": name, "email": f"{name}@example.com", "password": "TestPassword123!"}), 201)
    sql("UPDATE users SET role = 'non_admin_staff', permissions = %s::jsonb WHERE username = %s", json.dumps(permissions), name)
    return client


def turn_off(module):
    sql("UPDATE core_modules SET enabled = FALSE WHERE module_id = %s", module)


def make_account(admin, number="", **over) -> dict:
    number = number or f"ACCT-{uid()}"
    return ok(admin.post("/api/utilities/accounts", json={
        "account_number": number, "customer_name": "Water Customer", "service_address": f"{number} Main St", **over}), 201)


def account(account_id) -> dict:
    """What is stored for a utility account."""
    row = sql("SELECT row_to_json(a) FROM utility_accounts a WHERE id = %s", account_id)
    return row and row[0]


def days_ago(days) -> str:
    """A day counted from today in the city, as the site does: UTC is already on tomorrow in the evening."""
    from app.civic_time import city_today

    return (city_today() - timedelta(days=days)).isoformat()


def upload(client, url, text, **form):
    return client.post(url, files={"file": ("rows.csv", text, "text/csv")}, data=form)


def upload_confirmed(client, url, text, **form):
    """Import bills and agree to the changes to existing ones, which the first try must ask about."""
    asked = upload(client, url, text, **form)
    assert asked.status_code == 409, asked.text
    return upload(client, url, text, confirm=asked.json()["detail"]["confirm"], **form)


def import_batch(admin, rows=1, **fields) -> dict:
    """Import `rows` utility statements that can be mailed."""
    columns = {"customer_name": "Pat Payer", "mailing_address_line1": "1 Main St", "mailing_address_line2": "Oakridge, MN 55000",
               "previous_balance": "10", **fields}
    lines = [",".join(["account_number", *(k for k in columns)])]
    lines += [",".join([f"B-{uid()}", *(f'"{v}"' for v in columns.values())]) for _ in range(rows)]
    return ok(upload(admin, "/api/utilities/import-csv", "\n".join(lines)), 201)


def meanwhile(change, params, request):
    """Run `request` while another session has made `change` but not saved it yet, then save it.

    The request is only let go once it waits for that session (or has finished without waiting),
    so the result does not depend on timing.
    """
    from app.db import pool

    with ThreadPoolExecutor(1) as thread:
        with pool.connection() as conn, conn.transaction():
            conn.execute(change, params)
            job = thread.submit(request)
            wait_until(lambda: blocked_sessions() or job.done(), "the request neither waited nor finished")
        return job.result()


class Endless(io.BytesIO):
    """An answer from another service that never ends. `limited` tells whether it was only read in bounded pieces."""

    status = 200
    limited = None

    def read(self, size=-1):
        self.limited = self.limited is not False and 0 <= size <= 8 * 1024 * 1024
        return b"{}".ljust(size) if self.limited else b"{}"

    readline = read


def http_error(body, status=400):
    return urllib.error.HTTPError("https://service.example", status, "refused", {}, body)
