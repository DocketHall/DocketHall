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

"""Workflow steps, sending a permit for review, and prerequisite permits."""

from __future__ import annotations

import pytest

from tests.support.questions import agree


def test_permit_configurable_workflow_and_revision_loop(admin_client, applicant_client):
    """Permit types support configurable workflows with automatic handoffs and applicant revision loops."""
    for name in ("zoning_tech", "city_engineer", "permit_clerk"):
        made = admin_client.post("/api/users", json={"username": name, "role": "admin_staff", "email": f"{name}@example.com"})
        assert made.status_code == 201, made.text
    t_res = admin_client.post(
        "/api/permits/admin/types",
        json={
            "name": "Custom Site Plan",
            "kind": "construction",
            "sort_order": 99,
            "workflow_template": [
                {"step_name": "Zoning Tech Check", "department": "Zoning", "assigned_to": "zoning_tech"},
                {"step_name": "Planner / Engineer", "department": "Planning", "assigned_to": "city_engineer"},
                {"step_name": "Final Approval", "department": "Permits", "assigned_to": "permit_clerk"},
            ],
        },
    )
    assert t_res.status_code == 201, t_res.text
    ptype_id = t_res.json()["id"]
    assert len(t_res.json()["workflow_template"]) == 3

    u_res = admin_client.post(
        "/api/permits/admin/uses",
        json={"permit_type_id": ptype_id, "name": "Commercial Addition", "fee_amount": "$100", "sort_order": 1},
    )
    assert u_res.status_code == 201
    puse_id = u_res.json()["id"]

    # Applicant submits permit -> seeded with 3 steps, step 1 in_progress & assigned_to=zoning_tech
    sub = applicant_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype_id,
            "permit_use_id": puse_id,
            "applicant_name": "Pat Applicant",
            "applicant_email": "pat@example.com",
            "property_address": "500 Main St",
            "accepted_terms": True,
        },
    )
    assert sub.status_code == 201, sub.text
    permit = sub.json()
    pid = permit["id"]
    steps = permit["workflow_steps"]
    assert [s["step_name"] for s in steps] == ["Zoning Tech Check", "Planner / Engineer", "Final Approval"]
    assert [s["status"] for s in steps] == ["in_progress", "pending", "pending"]
    assert permit["assigned_to"] == ""  # staff assignments are not shown to the applicant
    assert admin_client.get(f"/api/permits/{pid}").json()["assigned_to"] == "zoning_tech"

    # Approving step 1 automatically advances step 2 -> in_progress, assigned_to -> city_engineer, permit -> under_review
    s1 = admin_client.patch(f"/api/permits/{pid}/workflow/{steps[0]['id']}", json={"status": "approved"})
    assert s1.status_code == 200, s1.text
    p1 = s1.json()
    assert p1["status"] == "under_review"
    assert p1["assigned_to"] == "city_engineer"
    assert [s["status"] for s in p1["workflow_steps"]] == ["approved", "in_progress", "pending"]

    # Step 2 requests revisions -> permit automatically moves to needs_info
    s2 = admin_client.patch(f"/api/permits/{pid}/workflow/{steps[1]['id']}", json={"status": "revisions_required", "notes": "Add drainage calcs"})
    assert s2.status_code == 200, s2.text
    p2 = s2.json()
    assert p2["status"] == "needs_info"
    assert p2["workflow_steps"][1]["status"] == "revisions_required"

    # Applicant sends it back -> permit moves back to under_review and step 2 resumes in_progress
    applicant_client.post(f"/api/permits/{pid}/messages", json={"body": "Drainage goes to the street"})
    sent = applicant_client.post(f"/api/permits/{pid}/resubmit")
    assert sent.status_code == 200, sent.text
    p3 = sent.json()
    assert p3["status"] == "under_review"
    assert p3["workflow_steps"][1]["status"] == "in_progress"


@pytest.mark.usefixtures("sample_city")
def test_user_title_and_send_permit_for_review(admin_client, applicant_client, monkeypatch):
    """Creating a staff user with a title and sending a permit for review logs message, workflow step, and emails link."""
    sent_emails = []
    monkeypatch.setattr(
        "app.modules.permits.review.reviewers.send_direct_email",
        lambda to, subject, body, link_path="", request=None, conn=None: sent_emails.append(
            {"to": to, "subject": subject, "body": body, "link_path": link_path}
        ),
    )

    u_res = admin_client.post(
        "/api/users",
        json={
            "username": "eng_rev_test",
            "role": "admin_staff",
            "email": "eng_rev_test@city.gov",
            "title": "City Engineer",
        },
    )
    assert u_res.status_code == 201, u_res.text
    eng_user = u_res.json()
    assert eng_user["title"] == "City Engineer"

    u_res2 = admin_client.post(
        "/api/users",
        json={
            "username": "plan_rev_test",
            "role": "admin_staff",
            "email": "plan_rev_test@city.gov",
            "title": "City Planner",
        },
    )
    assert u_res2.status_code == 201, u_res2.text
    plan_user = u_res2.json()

    staff_res = admin_client.get("/api/permits/staff-users")
    assert staff_res.status_code == 200, staff_res.text
    eng_entry = next(u for u in staff_res.json() if u["username"] == "eng_rev_test")
    assert eng_entry["title"] == "City Engineer"

    cat = admin_client.get("/api/permits/catalog").json()
    ptype_id = cat["types"][0]["id"]
    puse_id = next(u["id"] for u in cat["uses"] if u["permit_type_id"] == ptype_id)
    sub = applicant_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype_id,
            "permit_use_id": puse_id,
            "applicant_name": "Sam Builder",
            "applicant_email": "sam@example.com",
            "property_address": "123 Oak Ave",
            "accepted_terms": True,
        },
    )
    assert sub.status_code == 201, sub.text
    pid = sub.json()["id"]

    send_res = admin_client.post(
        f"/api/permits/{pid}/send-for-review",
        json={"user_ids": [eng_user["id"], plan_user["id"]], "message": "Please check driveway setback."},
    )
    assert send_res.status_code == 200, send_res.text
    updated = send_res.json()
    assert updated["status"] == "under_review"
    assert updated["assigned_to"] == "eng_rev_test, plan_rev_test"
    assert any(
        w["status"] == "in_progress" and w["department"] == "City Engineer" and w["assigned_to"] == "eng_rev_test"
        for w in updated["workflow_steps"]
    )
    assert any(
        w["status"] == "in_progress" and w["department"] == "City Planner" and w["assigned_to"] == "plan_rev_test"
        for w in updated["workflow_steps"]
    )
    assert any(
        m["is_internal"] and "City Engineer (eng_rev_test), City Planner (plan_rev_test)" in m["body"] and "Please check driveway setback." in m["body"]
        for m in updated["messages"]
    )
    assert any(
        e["to"] == ["eng_rev_test@city.gov"] and f"/app#permits-review/{pid}" in e["link_path"] and "Please check driveway setback." in e["body"]
        for e in sent_emails
    )
    assert any(
        e["to"] == ["plan_rev_test@city.gov"] and f"/app#permits-review/{pid}" in e["link_path"] and "Please check driveway setback." in e["body"]
        for e in sent_emails
    )


@pytest.mark.usefixtures("sample_city")
def test_issuance_blocked_by_unmet_prerequisite_unless_overridden(admin_client, applicant_client):
    cat = admin_client.get("/api/permits/catalog").json()
    ptype_id = cat["types"][0]["id"]
    puse_id = next(u["id"] for u in cat["uses"] if u["permit_type_id"] == ptype_id)

    prereq = applicant_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype_id,
            "permit_use_id": puse_id,
            "applicant_name": "Prereq Owner",
            "property_address": "10 Main St",
            "accepted_terms": True,
        },
    )
    assert prereq.status_code == 201
    prereq_id = prereq.json()["id"]

    child = applicant_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype_id,
            "permit_use_id": puse_id,
            "applicant_name": "Prereq Owner",
            "property_address": "10 Main St",
            "prerequisite_permit_id": prereq_id,
            "accepted_terms": True,
        },
    )
    assert child.status_code == 201
    child_id = child.json()["id"]

    blocked = admin_client.patch(f"/api/permits/{child_id}", json={"status": "issued"})
    assert blocked.status_code == 409
    assert "A permit that must come first is not approved" in blocked.json()["detail"]

    overridden = agree(admin_client, "PATCH", f"/api/permits/{child_id}", json={"status": "issued"}, reason="Variance heard last week")
    assert overridden.status_code == 200
    assert overridden.json()["status"] == "issued"
