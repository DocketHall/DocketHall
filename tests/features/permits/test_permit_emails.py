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

"""What permit emails say, where they lead, and who is left out of them."""

import pytest

from app.values.dates import in_words
from tests.support.days import day
from tests.support.mail import SITE, collect, to
from tests.support.payments import make_permit, ok, sql
from tests.support.permits import set_status, sign_up


@pytest.fixture()
def sent(api_client, monkeypatch):
    return collect(monkeypatch)


@pytest.fixture()
def people(admin_client, applicant_client, api_app):
    """A permit, and two staff who both follow it."""
    permit = make_permit(admin_client, applicant_client)
    # Notices go only to an address the applicant has proved is theirs.
    sql("UPDATE users u SET email_verified = TRUE FROM permits p WHERE p.id = %s AND u.id = p.applicant_user_id", permit["id"])
    acting, watching = (sign_up(api_app, "non_admin_staff", "permits.manage") for _ in range(2))
    ids = [acting.user["id"], watching.user["id"]]
    ok(admin_client.put(f"/api/permits/{permit['id']}/watchers", json={"user_ids": ids}))
    ok(admin_client.put("/api/integrations/notifications/permits", json={"rules": {"permits_activity": {"user_ids": ids}}}))
    owner = sql("SELECT u.email FROM permits p JOIN users u ON u.id = p.applicant_user_id WHERE p.id = %s", permit["id"])[0]
    return permit, acting, watching.user, owner


def add_step(client, permit, **body):
    return ok(client.post(f"/api/permits/{permit['id']}/workflow", json={"step_name": "Plan check", **body}), 201)


def test_nobody_is_emailed_about_their_own_action(people, sent):
    permit, acting, watching, _ = people
    add_step(acting, permit, assigned_to=acting.user["username"], status="in_progress")
    assert to(sent, acting.user["email"]) == []
    (mail,) = to(sent, watching["email"])
    assert "(in progress)" in mail["body"]


def test_approving_the_last_step_and_the_permit_is_one_change_and_one_email(people, sent):
    permit, acting, watching, owner = people
    sql("DELETE FROM permit_workflow_steps WHERE permit_id = %s", permit["id"])
    add_step(acting, permit, assigned_to="admin", status="in_progress")
    step = sql("SELECT id FROM permit_workflow_steps WHERE permit_id = %s", permit["id"])[0]
    sent.clear()
    url = f"/api/permits/{permit['id']}"
    done = ok(acting.patch(url, json={"status": "approved", "approves_step": step}))
    assert (done["status"], [s["status"] for s in done["workflow_steps"]]) == ("approved", ["approved"])
    assert done["assigned_to"] == ""
    assert len(to(sent, watching["email"])) == 1 and "Approved" in to(sent, owner)[0]["subject"] and len(to(sent, owner)) == 1
    assert acting.patch(url, json={"approves_step": step + 1000}).status_code == 404


def test_a_question_answered_with_no_leaves_the_step_open(people):
    permit, acting, _, _ = people
    for name in ("Plan check", "Fire"):
        add_step(acting, permit, step_name=name, assigned_to="admin", status="in_progress")
    step = sql("SELECT min(id) FROM permit_workflow_steps WHERE permit_id = %s AND step_name = 'Plan check'", permit["id"])[0]
    assert acting.patch(f"/api/permits/{permit['id']}", json={"status": "approved", "approves_step": step}).status_code == 409
    assert sql("SELECT status FROM permit_workflow_steps WHERE id = %s", step)[0] == "in_progress"


def test_a_message_names_the_person_and_leads_to_the_permit(people, sent):
    permit, acting, _, owner = people
    sql("UPDATE users SET first_name = 'Morgan', last_name = 'Hale' WHERE id = %s", acting.user["id"])
    ok(acting.post(f"/api/permits/{permit['id']}/messages", json={"body": "Please call"}), 201)
    (mail,) = to(sent, owner)
    assert mail["body"].startswith("Morgan Hale sent a message about permit")
    assert acting.user["username"] not in mail["body"]
    assert f"{SITE}/app#my-permits/{permit['id']}" in mail["body"]


def test_a_nameless_member_of_staff_is_city_staff(people, sent):
    permit, acting, _, owner = people
    sql("UPDATE users SET first_name = '', last_name = '' WHERE id = %s", acting.user["id"])
    ok(acting.post(f"/api/permits/{permit['id']}/messages", json={"body": "Please call"}), 201)
    assert to(sent, owner)[0]["body"].startswith("City Staff sent a message")


def test_an_issued_permit_says_what_was_paid_and_what_comes_next(people, sent):
    from app.db import pool
    from app.modules.permits.fees.online_payments import PERMIT_PAYMENTS

    permit, acting, _, owner = people
    with pool.connection() as conn, conn.transaction():
        PERMIT_PAYMENTS.record_payment(conn, permit["id"], "cs_test_issue", 10000)
    set_status(permit, "approved")
    ok(acting.patch(f"/api/permits/{permit['id']}", json={"status": "issued"}))
    (mail,) = [m for m in to(sent, owner) if "Issued" in m["subject"]]
    for words in ("Paid: $100.00. Download your receipt", "print your permit", "schedule its inspections",
                  f"{SITE}/app#my-permits/{permit['id']}"):
        assert words in mail["body"]


def test_the_receipt_of_an_application_is_in_plain_words(admin_client, api_app, sent):
    applicant = sign_up(api_app)
    permit = make_permit(admin_client, applicant)
    (mail,) = [m for m in to(sent, applicant.user["email"]) if "Application Received" in m["subject"]]
    assert "waiting for review" in mail["body"] and "'submitted'" not in mail["body"]
    assert f"{SITE}/app#my-permits/{permit['id']}" in mail["body"]


def test_an_inspection_date_is_written_out(people, sent):
    permit, acting, _, owner = people
    set_status(permit, "issued")
    ok(acting.post(f"/api/permits/{permit['id']}/inspections", json={"inspection_type": "Framing", "scheduled_date": day()}), 201)
    (mail,) = to(sent, owner)
    assert in_words(day()) in mail["body"] and day() not in mail["body"]


@pytest.mark.parametrize(("role", "starts"), [("applicant", "pending"), ("admin", "active")])
def test_a_contractor_hears_of_their_registration(admin_client, api_app, sent, role, starts):
    contractor = sign_up(api_app)
    body = {"license_number": "LIC-ORCHARD-7", "business_name": "Orchard Builders"}
    if role == "applicant":
        sent.clear()
        ok(contractor.post("/api/permits/contractors/mine", json=body), 201)
        (mail,) = to(sent, contractor.user["email"])
        assert "We received your contractor registration" in mail["subject"]
        row = sql("SELECT id FROM contractor_licenses WHERE license_number = %s", body["license_number"])[0]
    else:
        row = ok(admin_client.post("/api/permits/contractors", json={**body, "email": contractor.user["email"], "status": starts}), 201)["id"]
    sent.clear()
    ok(admin_client.patch(f"/api/permits/contractors/{row}", json={"status": "active", "insurance_expires_at": "2099-01-01"}))
    assert [m["subject"] for m in to(sent, contractor.user["email"])] == (
        ["[DocketHall] Your contractor registration is approved"] if starts == "pending" else [])


def test_a_permit_that_cost_nothing_lists_no_payment(admin_client, applicant_client):
    from app.db import pool
    from app.modules.permits.status.changes import _issued_lines
    from tests.support.payments import make_permit

    permit = make_permit(admin_client, applicant_client, fee="Free")
    with pool.connection() as conn:
        assert not [line for line in _issued_lines(conn, permit["id"]) if line.startswith("Paid:")]
