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


"""People, files and overlapping requests for permit and licensing tests."""

import json
from concurrent.futures import ThreadPoolExecutor

from tests.support.payments import make_permit, ok, sql, uid
from tests.support.pdf_files import small_pdf
from tests.support.waiting import blocked_sessions, wait_until

PDF = small_pdf()


def sign_up(app, role="applicant", *permissions, title=""):
    """A signed-in user with this role and these extra permissions. `client.user` has the id, name and email."""
    from fastapi.testclient import TestClient

    client = TestClient(app, headers={"X-Requested-With": "test"})
    name = f"user_{uid().lower()}"
    ok(client.post("/api/register", json={"first_name": "Pat", "username": name, "email": f"{name}@example.com", "password": "TestPassword123!"}), 201)
    row = sql("UPDATE users SET role = %s, permissions = %s::jsonb, title = %s, email_verified = TRUE WHERE username = %s RETURNING id",
              role, json.dumps(permissions), title, name)
    client.user = {"id": row[0], "username": name, "email": f"{name}@example.com"}
    return client


def set_status(permit, status):
    sql("UPDATE permits SET status = %s WHERE id = %s", status, permit["id"])


def permit_with_status(admin, applicant, status, **over):
    permit = make_permit(admin, applicant, **over)
    set_status(permit, status)
    return permit


def make_expiring_license(admin, applicant):
    """An annual license that is due for renewal, with an address staff entered. Returns its id and year."""
    permit = permit_with_status(admin, applicant, "issued")
    return sql("UPDATE permits SET permit_kind = 'annual_license', expires_at = CURRENT_DATE + 10, applicant_email = 'alex@example.com', "
               "applicant_email_set_by = 'admin' WHERE id = %s RETURNING id, extract(year FROM expires_at)::int", permit["id"])


def attach(client, permit, category="Plans", name="plan.pdf", **data):
    return client.post(f"/api/permits/{permit['id']}/documents", data={"doc_category": category, **data},
                       files={"file": (name, PDF, "application/pdf")})


def make_contractor(admin, **over):
    body = {"license_number": f"LIC-{uid()}", "business_name": "Oakridge Builders", "insurance_expires_at": "2099-12-31", **over}
    return ok(admin.post("/api/permits/contractors", json=body), 201)


def stored_files(part=""):
    from app.storage import document_bucket, document_storage

    return {o.object_name for o in document_storage().list_objects(document_bucket(), prefix="", recursive=True) if part in o.object_name}


def catch_mail(monkeypatch):
    """Collect the mail permit code sends: [(addresses, subject, body)]. Mail to staff groups has the event as its address."""
    import importlib

    sent = []
    for name in ("routes", "notices", "status_changes", "documents", "reviewers", "inspections", "messages", "renewals", "compliance", "parcels", "spreadsheet_imports", "contractor_changes",
                 "contractor_self_routes", "operational_report", "reminder_routes", "credit_notices"):
        module = importlib.import_module(f"app.modules.permits.{name}")
        for sender in ("send_direct_email", "send_notification_email"):
            if hasattr(module, sender):
                monkeypatch.setattr(module, sender, lambda to, subject, body, **_: sent.append((to, subject, body)) or 1)
    return sent


def limit_rates(monkeypatch):
    """Turn rate limits on, with nothing counted yet."""
    from app.limits import rate_limit

    monkeypatch.setattr(rate_limit, "is_rate_limiting_enabled", lambda: True)
    monkeypatch.setattr(rate_limit, "rate_limiter", rate_limit.SlidingWindowLimiter())


def pdf_text(data):
    import fitz

    with fitz.open(stream=data, filetype="pdf") as doc:
        return "".join("".join(page.get_text().split()) for page in doc)


def during(change, params, *calls):
    """Start every call while `change` is not yet committed, then commit it and return the responses."""
    from app.db import pool

    with ThreadPoolExecutor(len(calls)) as threads:
        with pool.connection() as conn, conn.transaction():
            conn.execute(change, params)
            jobs = [threads.submit(call) for call in calls]
            wait_until(lambda: blocked_sessions() + sum(j.done() for j in jobs) >= len(jobs),
                       "the requests neither finished nor waited")
        return [j.result() for j in jobs]


def together(permit, *calls):
    """Run calls about one permit so that all have begun before any can finish."""
    return during("SELECT 1 FROM permits WHERE id = %s FOR UPDATE", (permit["id"],), *calls)
