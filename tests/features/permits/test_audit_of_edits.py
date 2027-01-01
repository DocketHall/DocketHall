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

"""The audit log says which stored permit fields changed, and every change of status."""
from datetime import date

import pytest

from app.db import pool
from app.modules.permits.status.sold_permits import issue_sold_permit, revoke_sold_permit
from app.registry.offers import SoldPermit
from app.payments import stripe_api
from tests.support.payments import WEBHOOK_SECRET, deliver, event, make_permit, ok, sql, uid
from tests.support.permits import catch_mail, make_contractor
from tests.support.questions import agree


def summaries(action):
    row = sql("SELECT array_agg(summary ORDER BY id) FROM core_audit_log WHERE action = %s", action)
    return row[0] or []


def actors(action):
    row = sql("SELECT array_agg(actor_username ORDER BY id) FROM core_audit_log WHERE action = %s", action)
    return row[0] or []


def edit(client, permit, **body):
    return ok(agree(client, "PATCH", f"/api/permits/{permit['id']}", json=body))


@pytest.fixture
def permit(admin_client, applicant_client):
    return make_permit(admin_client, applicant_client, fee="")


@pytest.mark.parametrize("body, what", [
    ({"expires_at": "2099-05-01"}, "Expiration Date -> 1 May 2099"),
    ({"custom_data": {"fence_height": "6 feet"}}, "Custom Fields Updated (fence height)"),
    ({"planning_data": {"complete_date": "2026-01-02"}}, "Planning Data Updated (complete date)"),
])
def test_an_edit_is_recorded_once_and_only_when_it_changes_something(admin_client, permit, body, what):
    edit(admin_client, permit, **body)
    edit(admin_client, permit, **body)  # the same again changes nothing
    assert summaries("permit.updated") == [f"{permit['permit_number']}: {what}"]


def test_a_form_sent_back_with_nothing_filled_in_is_not_recorded(admin_client, permit):
    edit(admin_client, permit, expires_at="", custom_data={"notes": ""},
         planning_data={"complete_date": "", "extended_60_days": False, "abutting_owners": []})
    assert summaries("permit.updated") == []


def test_choosing_a_contractor_by_id_alone_is_recorded(admin_client, permit):
    contractor = make_contractor(admin_client)
    edit(admin_client, permit, contractor_id=contractor["id"])
    edit(admin_client, permit, contractor_id=contractor["id"])
    [entry] = summaries("permit.updated")
    assert entry.startswith(f"{permit['permit_number']}: Application Details Updated (contractor, ")


def fixed_fee_permit(admin, applicant):
    """A submitted permit that is issued as soon as its $40 is paid."""
    kind = ok(admin.post("/api/permits/admin/types", json={
        "name": f"Instant {uid()}", "pricing_mode": "fixed_instant", "base_fee_cents": 4000, "auto_issue_on_payment": True,
    }), 201)
    use = ok(admin.post("/api/permits/admin/uses", json={"permit_type_id": kind["id"], "name": "Any", "fee_amount": "$40.00"}), 201)
    return ok(applicant.post("/api/permits", json={
        "permit_type_id": kind["id"], "permit_use_id": use["id"], "applicant_name": "Alex Applicant",
        "property_address": "4 Instant Way", "accepted_terms": True,
    }), 201)


@pytest.mark.parametrize("how", ["ledger", "marked paid"])
def test_issuing_on_a_payment_staff_record_is_recorded_once(admin_client, applicant_client, how):
    permit = fixed_fee_permit(admin_client, applicant_client)
    if how == "ledger":
        ok(admin_client.post(f"/api/permits/{permit['id']}/fees",
                             json={"entry_type": "payment", "description": "Check", "amount_dollars": 40}), 201)
    else:
        fee = permit["fee_entries"][0]["id"]
        ok(admin_client.patch(f"/api/permits/{permit['id']}/fees/{fee}", json={"status": "paid", "amount_paid_dollars": 40}))
    assert summaries("permit.status_changed") == [
        f"{permit['permit_number']}: submitted -> issued (automatically, on payment)"
    ]
    assert actors("permit.status_changed") == ["admin"]


def test_issuing_on_an_online_payment_names_the_payment_service(admin_client, applicant_client, anon_client, monkeypatch):
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", WEBHOOK_SECRET, "usd"))
    permit = fixed_fee_permit(admin_client, applicant_client)
    ok(deliver(anon_client, event("permit", permit["id"], 4000)))
    assert len(summaries("permit.status_changed")) == 1
    assert actors("permit.status_changed") == ["stripe"]


def test_review_requests_revisions_and_replies_record_the_status(admin_client, applicant_client, permit):
    number = permit["permit_number"]
    reviewer = sql("SELECT id FROM users WHERE username = 'admin'")[0]
    routed = ok(admin_client.post(f"/api/permits/{permit['id']}/send-for-review", json={"user_ids": [reviewer]}))
    step = next(s for s in routed["workflow_steps"] if s["status"] == "in_progress")
    ok(admin_client.patch(f"/api/permits/{permit['id']}/workflow/{step['id']}", json={"status": "revisions_required"}))
    ok(applicant_client.patch(f"/api/permits/{permit['id']}/draft", json={"project_description": "Corrected"}))
    ok(applicant_client.post(f"/api/permits/{permit['id']}/resubmit"))
    assert summaries("permit.status_changed") == [
        f"{number}: submitted -> under review",
        f"{number}: under review -> needs info",
        f"{number}: needs info -> under review (applicant sent it back)",
    ]


def test_staff_edits_to_an_applicants_draft_are_recorded(admin_client, applicant_client):
    draft = make_permit(admin_client, applicant_client, save_as_draft=True)
    url = f"/api/permits/{draft['id']}/draft"
    ok(applicant_client.patch(url, json={"project_name": "Mine"}))
    ok(admin_client.patch(url, json={"project_name": "Mine"}))
    assert summaries("permit.updated") == []
    ok(admin_client.patch(url, json={"owner_name": "Sam Owner", "custom_data": {"fence_height": "6"}}))
    assert summaries("permit.updated") == [
        f"{draft['permit_number']}: Application Details Updated (owner name), Custom Fields Updated (fence height)"
    ]


def test_revoking_a_sold_permit_records_the_status(permit):
    for _ in range(2):
        with pool.connection() as conn, conn.transaction():
            revoke_sold_permit(conn, permit["id"], actor="pat", refund_cents=0, method="", reference="", source="Spot")
    assert summaries("permit.status_changed") == [f"{permit['permit_number']}: submitted -> revoked"]
    assert actors("permit.status_changed") == ["pat"]


def test_a_sold_permit_is_recorded_when_it_is_issued(admin_client, permit):
    kind = ok(admin_client.post("/api/permits/admin/types", json={"name": f"Slot {uid()}"}), 201)["id"]
    sold = SoldPermit(
        permit_type_id=kind, use_name="Rack", holder_name="Pat Doe", holder_email="pat@example.com", holder_phone="",
        address="1 Pier Rd", description="Rack 1", accepted_terms=True, price_cents=4000, payment_method="cash",
        payment_ref="", source="Spot", answers={}, expires_on=date(2031, 10, 31),
    )
    with pool.connection() as conn, conn.transaction():
        permit_id = issue_sold_permit(conn, sold, actor="pat")
    number = sql("SELECT permit_number FROM permits WHERE id = %s", permit_id)[0]
    assert sql("SELECT permit_number FROM permits WHERE id = %s", permit["id"]) == (permit["permit_number"],)
    assert summaries("permit.created") == [f"{number}: issued for a paid spot"]
    assert actors("permit.created") == ["pat"]
    assert sql("SELECT target_type, target_id FROM core_audit_log WHERE action = 'permit.created'") == ("permits", number)


def test_a_workflow_step_is_recorded_only_when_it_changes_and_without_the_note(admin_client, applicant_client, permit):
    url = f"/api/permits/{permit['id']}/workflow"
    added = ok(admin_client.post(url, json={"step_name": "Plan check"}), 201)
    step_id = added["workflow_steps"][-1]["id"]
    step = f"{url}/{step_id}"
    other_step = ok(admin_client.post(url, json={"step_name": "Final"}), 201)["workflow_steps"][-1]["id"]
    elsewhere = make_permit(admin_client, applicant_client)
    assert admin_client.patch(f"/api/permits/{elsewhere['id']}/workflow/{step_id}", json={"notes": "x"}).status_code == 404
    for body in (
        {"notes": "Secret worry"}, {"assigned_to": "admin"}, {"status": "in_progress"}, {"assigned_to": ""},
    ):
        ok(admin_client.patch(step, json=body))
        ok(admin_client.patch(step, json=body))  # the same again changes nothing
    assert summaries("permits.workflow_step_updated") == [
        "Plan check -> pending; notes changed",
        "Plan check -> pending; assigned to admin",
        "Plan check -> in progress",
        "Plan check -> in progress; assigned to (nobody)",
    ]
    assert sql("SELECT status, assigned_to, notes FROM permit_workflow_steps WHERE id = %s", other_step) == ("pending", "", "")
    assert admin_client.patch(f"{url}/999999", json={"notes": "x"}).status_code == 404


def test_staff_are_told_only_of_what_really_changed(admin_client, permit, monkeypatch):
    mail = catch_mail(monkeypatch)

    def told():
        return [body for to, _, body in mail if to == "permits_updated"]

    form = {"expires_at": "2099-05-01", "custom_data": {"fence_height": "6"}, "planning_data": {"complete_date": "2026-01-02"}}
    lines = ("Expiration Date: 1 May 2099", "Custom Application Fields updated", "Planning & Zoning Data updated")
    edit(admin_client, permit, **form)
    [first] = told()
    assert all(line in first for line in lines)
    edit(admin_client, permit, **form)  # the whole form sent back unchanged tells nobody
    assert len(told()) == 1
    edit(admin_client, permit, **form, owner_name="Sam Owner")
    assert "owner name" in told()[1] and not any(line in told()[1] for line in lines)
    edit(admin_client, permit, expires_at="")
    assert "Expiration Date: (cleared)" in told()[2]


def test_a_link_between_permits_is_recorded_in_words(admin_client, applicant_client):
    permit, other = (make_permit(admin_client, applicant_client) for _ in range(2))
    ok(admin_client.post(f"/api/permits/{permit['id']}/links", json={"related_permit_id": other["id"], "relationship": "related"}))
    assert summaries("permits.link_added") == [f"Related Project Permit -> {other['permit_number']}"]
