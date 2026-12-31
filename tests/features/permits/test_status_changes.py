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

"""Every way to change a permit's status sends the same email and the same webhook, once."""

import pytest

from tests.support.mail import collect, to
from tests.support.payments import make_permit, ok, sql
from tests.support.permits import set_status, sign_up

HOLDER = "holder@example.com"


@pytest.fixture()
def permit(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE permits SET applicant_email = %s, applicant_email_set_by = 'admin' WHERE id = %s", HOLDER, permit["id"])
    sql("INSERT INTO outbound_webhooks (name, target_url, events) "
        "VALUES ('Hook', 'https://hooks.example.com/a', '[\"permit.status_changed\"]'::jsonb)")
    return permit


@pytest.fixture()
def sent(api_client, monkeypatch):
    return collect(monkeypatch)


def hooks():
    return sql("SELECT count(*) FROM core_outbox WHERE kind = 'webhook' AND label = 'permit.status_changed'")[0]


def audited(permit):
    return sql("SELECT summary FROM core_audit_log WHERE action = 'permit.status_changed' AND target_id = %s ORDER BY id DESC", permit["permit_number"])[0]


def step_of(permit):
    return sql("SELECT id FROM permit_workflow_steps WHERE permit_id = %s ORDER BY id", permit["id"])[0]


def by_menu(app, admin, applicant, permit):
    ok(admin.patch(f"/api/permits/{permit['id']}", json={"status": "under_review"}))


def by_step(app, admin, applicant, permit):
    ok(admin.patch(f"/api/permits/{permit['id']}/workflow/{step_of(permit)}", json={"status": "approved"}))


def by_starting_a_step(app, admin, applicant, permit):
    ok(admin.patch(f"/api/permits/{permit['id']}/workflow/{step_of(permit)}", json={"status": "in_progress"}))


def by_adding_a_step_in_progress(app, admin, applicant, permit):
    ok(admin.post(f"/api/permits/{permit['id']}/workflow", json={"step_name": "Fire", "status": "in_progress"}), 201)


def by_adding_a_finished_step(app, admin, applicant, permit):
    ok(admin.post(f"/api/permits/{permit['id']}/workflow", json={"step_name": "Fire", "status": "approved"}), 201)


def by_request(app, admin, applicant, permit):
    reviewer = sign_up(app, "non_admin_staff", "permits.manage").user["id"]
    ok(admin.post(f"/api/permits/{permit['id']}/send-for-review", json={"user_ids": [reviewer]}))


def by_resubmitting(app, admin, applicant, permit):
    set_status(permit, "needs_info")
    ok(applicant.patch(f"/api/permits/{permit['id']}/draft", json={"project_description": "Smaller shed"}))
    ok(applicant.post(f"/api/permits/{permit['id']}/resubmit"))


@pytest.mark.parametrize("way", [
    by_menu, by_step, by_starting_a_step, by_adding_a_step_in_progress, by_adding_a_finished_step, by_request, by_resubmitting,
])
def test_going_under_review_tells_the_applicant_and_the_webhooks(api_app, admin_client, applicant_client, permit, sent, way):
    way(api_app, admin_client, applicant_client, permit)
    (mail,) = [m for m in to(sent, HOLDER) if "Under Review" in m["subject"]]
    assert "is being reviewed by city staff" in mail["body"] and f"/app#my-permits/{permit['id']}" in mail["body"]
    assert hooks() == 1
    assert "-> under review" in audited(permit)


@pytest.mark.parametrize("status", ["approved", "na", "in_progress"])
def test_a_later_step_changes_no_status_and_sends_nothing_to_the_applicant(admin_client, permit, sent, status):
    set_status(permit, "under_review")
    ok(admin_client.patch(f"/api/permits/{permit['id']}/workflow/{step_of(permit)}", json={"status": status}))
    assert to(sent, HOLDER) == [] and hooks() == 0


@pytest.mark.parametrize("change", [{"status": "pending"}, {"notes": "Call the applicant"}])
def test_a_step_that_nobody_started_leaves_the_permit_waiting(admin_client, permit, sent, change):
    ok(admin_client.patch(f"/api/permits/{permit['id']}/workflow/{step_of(permit)}", json=change))
    ok(admin_client.post(f"/api/permits/{permit['id']}/workflow", json={"step_name": "Fire", "status": "pending"}), 201)
    assert sql("SELECT status FROM permits WHERE id = %s", permit["id"]) == ("submitted",)
    assert to(sent, HOLDER) == [] and hooks() == 0


def test_a_step_added_with_changes_required_sends_the_permit_back(admin_client, permit, sent):
    ok(admin_client.post(f"/api/permits/{permit['id']}/workflow", json={"step_name": "Fire", "status": "revisions_required"}), 201)
    (mail,) = to(sent, HOLDER)
    assert "requires revisions on step 'Fire'" in mail["body"] and "-> needs info" in audited(permit)


@pytest.mark.parametrize("message", ["Show the setback.", ""])
def test_a_step_that_asks_for_changes_sends_one_email_that_names_it(admin_client, applicant_client, permit, sent, message):
    other = make_permit(admin_client, applicant_client)
    url = f"/api/permits/{permit['id']}/workflow/{step_of(permit)}"
    ok(admin_client.patch(url, json={"status": "revisions_required", "applicant_message": message}))
    (mail,) = to(sent, HOLDER)
    assert "Revisions Required" in mail["subject"] and "requires revisions on step 'Staff Review & Approval'" in mail["body"]
    assert ("Notes from the city:\nShow the setback." in mail["body"]) == bool(message)
    assert "send it back" in mail["body"] and hooks() == 1
    seen = ok(admin_client.get(f"/api/permits/{permit['id']}"))
    assert (seen["status"], seen["review_notes"]) == ("needs_info", message)
    assert sql("SELECT review_notes FROM permits WHERE id = %s", other["id"]) == ("",)


def test_a_cancelled_purchase_tells_the_webhooks_once_and_leaves_the_email_to_the_seller(admin_client, applicant_client, permit, sent):
    from app.db import pool
    from app.modules.permits.status.sold_permits import revoke_sold_permit

    other = make_permit(admin_client, applicant_client)
    for each in (permit, other):
        set_status(each, "issued")
    for _ in range(2):
        with pool.connection() as conn, conn.transaction():
            revoke_sold_permit(conn, permit["id"], actor="pat", refund_cents=0, method="", reference="", source="Spot")
    assert hooks() == 1 and to(sent, HOLDER) == []
    assert "issued -> revoked" in audited(permit)
    assert sql("SELECT status, revocation_reason FROM permits WHERE id = %s", other["id"]) == ("issued", "")


def test_cancelling_a_purchase_goes_on_when_its_permit_was_deleted(admin_client, permit):
    from app.db import pool
    from app.modules.permits.status.sold_permits import revoke_sold_permit

    with pool.connection() as conn, conn.transaction():
        revoke_sold_permit(conn, permit["id"] + 1, actor="pat", refund_cents=500, method="", reference="", source="Spot")
    assert sql("SELECT (SELECT status FROM permits), (SELECT count(*) FROM permit_fee_entries WHERE entry_type = 'refund')") == ("submitted", 0)


def test_saving_the_status_a_permit_has_is_no_change_of_status(admin_client, permit, sent):
    before = sql("SELECT count(*) FROM permit_activity_log WHERE permit_id = %s", permit["id"])
    ok(admin_client.patch(f"/api/permits/{permit['id']}", json={"status": "submitted"}))
    assert hooks() == 0 and to(sent, HOLDER) == []
    assert sql("SELECT count(*) FROM permit_activity_log WHERE permit_id = %s", permit["id"]) == before


def test_staff_cannot_send_in_a_draft_or_make_one(admin_client, applicant_client):
    draft = make_permit(admin_client, applicant_client, save_as_draft=True)
    refused = admin_client.patch(f"/api/permits/{draft['id']}", json={"status": "issued"})
    assert (refused.status_code, refused.json()["detail"]) == (409, "The applicant has not submitted this application yet.")
    sent_in = make_permit(admin_client, applicant_client)
    assert admin_client.patch(f"/api/permits/{sent_in['id']}", json={"status": "draft"}).status_code == 400


def test_a_revoked_permit_only_goes_back_by_being_reinstated(admin_client, applicant_client):
    revoked = make_permit(admin_client, applicant_client)
    set_status(revoked, "revoked")
    refused = admin_client.patch(f"/api/permits/{revoked['id']}", json={"status": "issued"})
    assert refused.status_code == 409 and "only when it is reinstated" in refused.json()["detail"]


def test_a_status_the_table_does_not_allow_is_refused_whoever_asks():
    from fastapi import HTTPException

    from app.modules.permits.status.allowed import refuse_change

    refuse_change("draft", "submitted")
    for before, after in (("draft", "issued"), ("denied", "withdrawn"), ("revoked", "closed"), ("issued", "expired")):
        with pytest.raises(HTTPException) as refused:
            refuse_change(before, after)
        assert refused.value.status_code == 409


def test_sending_in_a_draft_is_in_the_audit_log(admin_client, applicant_client):
    draft = make_permit(admin_client, applicant_client, save_as_draft=True)
    ok(applicant_client.post(f"/api/permits/{draft['id']}/submit"))
    count, summary = sql("SELECT COUNT(*), MIN(summary) FROM core_audit_log WHERE action = 'permit.status_changed' AND target_id = %s", draft["permit_number"])
    assert (count, summary.lower()) == (1, f"{draft['permit_number']}: draft -> submitted".lower())
