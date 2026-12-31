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
"""Bills for licenses, registrations and inspections that are up for renewal."""

"""Renewing one permit: what the new application copies, what it locks and what the applicant is told."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from tests.support.mail import collect, to
from tests.support.payments import make_permit, ok, sql
from tests.support.permits import catch_mail, permit_with_status, sign_up
from tests.support.waiting import blocked_sessions, wait_until
from tests.support.questions import agree


def renew(admin, permit):
    return agree(admin, "POST", f"/api/permits/{permit['id']}/renew")


def add_use(admin, permit):
    return ok(admin.post("/api/permits/admin/uses", json={
        "permit_type_id": permit["permit_type_id"], "name": "Second use", "fee_amount": "$5.00"}), 201)["id"]


def test_a_renewal_keeps_the_type_and_use_of_the_permit(admin_client, applicant_client):
    make_permit(admin_client, applicant_client)
    permit = permit_with_status(admin_client, applicant_client, "approved")
    second = add_use(admin_client, permit)
    sql("UPDATE permits SET permit_use_id = %s WHERE id = %s", second, permit["id"])
    new = ok(renew(admin_client, permit), 201)
    assert (new["permit_type_id"], new["permit_use_id"]) == (permit["permit_type_id"], second)


@pytest.mark.parametrize(("table", "column", "detail"), [
    ("permit_types", "permit_type_id", "Selected permit type is no longer active"),
    ("permit_uses", "permit_use_id", "Selected permit use is no longer active"),
])
def test_a_retired_type_or_use_is_not_swapped_for_another(admin_client, applicant_client, table, column, detail):
    make_permit(admin_client, applicant_client)
    permit = permit_with_status(admin_client, applicant_client, "approved")
    add_use(admin_client, permit)
    sql(f"UPDATE {table} SET is_active = FALSE WHERE id = %s", permit[column])
    res = renew(admin_client, permit)
    assert (res.status_code, res.json()["detail"]) == (400, detail)


def test_a_renewal_copies_who_checked_this_permit(admin_client, applicant_client):
    permit = permit_with_status(admin_client, applicant_client, "approved")
    make_permit(admin_client, applicant_client)
    # Saved after the other permit, which has neither name.
    sql("UPDATE permits SET parcel_verified_by = 'clerk', applicant_email_set_by = 'clerk' WHERE id = %s", permit["id"])
    new = ok(renew(admin_client, permit), 201)
    assert sql("SELECT parcel_verified_by, applicant_email_set_by FROM permits WHERE id = %s", new["id"]) == ("clerk", "clerk")


def test_a_renewal_does_not_wait_for_an_unrelated_permit(admin_client, applicant_client):
    from app.db import pool

    permit = permit_with_status(admin_client, applicant_client, "approved")
    other = make_permit(admin_client, applicant_client)
    with ThreadPoolExecutor(1) as thread:
        with pool.connection() as conn, conn.transaction():
            conn.execute("SELECT 1 FROM permits WHERE id = %s FOR UPDATE", (other["id"],))
            job = thread.submit(renew, admin_client, permit)
            wait_until(lambda: blocked_sessions() or job.done(), "the renewal neither waited nor finished")
            waited = not job.done()
        assert job.result().status_code == 201
    assert not waited


def received(mail):
    return [body for _, subject, body in mail if "Renewal Application Received" in subject]


def approved_with_email(admin, applicant):
    permit = permit_with_status(admin, applicant, "approved")
    sql("UPDATE permits SET applicant_email = 'alex@example.com', applicant_email_set_by = 'admin' WHERE id = %s", permit["id"])
    return permit


def test_the_applicant_is_told_the_fee_without_an_empty_payment_link(admin_client, applicant_client, monkeypatch):
    permit = approved_with_email(admin_client, applicant_client)
    mail = catch_mail(monkeypatch)
    ok(renew(admin_client, permit), 201)
    body, = received(mail)
    assert "Fee Amount: $100.00" in body
    assert "Pay online" not in body


def test_the_reviewer_of_a_renewal_gets_one_message(admin_client, applicant_client, api_app, monkeypatch):
    reviewer, clerk = (sign_up(api_app, "admin_staff").user for _ in range(2))
    ok(admin_client.put("/api/integrations/notifications/permits", json={"rules": {"permits_submitted": {"user_ids": [reviewer["id"], clerk["id"]]}}}))
    permit = permit_with_status(admin_client, applicant_client, "approved")
    sql("UPDATE permit_types SET workflow_template = %s::jsonb WHERE id = %s",
        json.dumps([{"step_name": "Check", "department": "", "assigned_to": reviewer["username"]}]), permit["permit_type_id"])
    sent = collect(monkeypatch)
    ok(renew(admin_client, permit), 201)
    assert [["Review Requested" in m["subject"] for m in to(sent, person["email"])] for person in (reviewer, clerk)] == [[True], [False]]


def test_an_address_over_its_notice_limit_gets_no_more_mail(admin_client, applicant_client, monkeypatch):
    from app.modules.permits.renewals import renewing as renewals

    permit = approved_with_email(admin_client, applicant_client)
    mail = catch_mail(monkeypatch)
    monkeypatch.setattr(renewals, "applicant_notice_allowed", lambda email: False)
    ok(renew(admin_client, permit), 201)
    assert received(mail) == []


@pytest.mark.parametrize(("status", "kind", "expires", "offered"), [
    ("submitted", "annual_license", "2030-12-31", False),
    ("approved", "annual_license", "2030-12-31", True),  # its holder is emailed to renew it, and had no button
    ("issued", "annual_license", None, True),
    ("expired", "annual_license", "2020-12-31", True),
    ("revoked", "annual_license", "2030-12-31", False),
    ("issued", "construction", None, False),
    ("closed", "construction", "2030-12-31", True),
])
def test_a_renewal_is_offered_when_the_server_would_accept_it(admin_client, applicant_client, status, kind, expires, offered):
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE permits SET status = %s, permit_kind = %s, expires_at = %s WHERE id = %s", status, kind, expires, permit["id"])
    assert ok(applicant_client.get(f"/api/permits/{permit['id']}"))["renewable"] is offered
    if offered:
        ok(renew(applicant_client, permit), 201)


def test_a_permit_that_comes_with_a_reservation_is_not_renewed_by_itself(admin_client, applicant_client, monkeypatch):
    permit = permit_with_status(admin_client, applicant_client, "issued")
    monkeypatch.setattr("app.modules.permits.status.sold_permits.permit_types_sold_by_modules", lambda conn: {permit["permit_type_id"]})
    refused = renew(admin_client, permit)
    assert refused.status_code == 409 and "comes with a reservation" in refused.json()["detail"]
