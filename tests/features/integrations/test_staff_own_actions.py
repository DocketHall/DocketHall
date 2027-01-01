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

"""The mail a request leads to, collected as a mail server would receive it."""
"""Staff who are chosen for a notice do not get it about something they did themselves. The others still do."""

import json
from datetime import timedelta

import pytest

from tests.support.assistant import done
from tests.support.agendas import COMING, finalize, make_agenda
from tests.support.mail import collect, to
from tests.support.pdf_files import small_pdf
from tests.support.payments import make_permit, ok, sql, uid
from tests.support.permits import sign_up
from tests.support.questions import agree

EVENTS = ("agendas_public_comment", "agendas_council_submission", "agendas_finalized", "notices_published", "blog_published",
          "blog_comment_pending", "complaints_submitted", "complaints_escalated", "permits_submitted", "permits_documents",
          "permits_activity", "complaints_work_order", "records_foia", "calendar_reservation_requested", "calendar_program_registration")


@pytest.fixture()
def pair(api_app, monkeypatch):
    """Two administrators who are both chosen for every notice, and the mail that is sent."""
    acting, other = (sign_up(api_app, "admin") for _ in range(2))
    rule = {"user_ids": [acting.user["id"], other.user["id"]]}
    sql("INSERT INTO core_integrations (provider, enabled, config) VALUES ('email_routing', TRUE, %s::jsonb) "
        "ON CONFLICT (provider) DO UPDATE SET config = EXCLUDED.config", json.dumps(dict.fromkeys(EVENTS, rule)))
    return acting, other, collect(monkeypatch)


def comment_on_an_agenda(client, admin, resident):
    agenda = make_agenda(admin, meeting_date=COMING)["id"]
    finalize(admin, agenda)
    ok(client.post(f"/api/agendas/public/{agenda}/comments", json={"body": "Well done"}), 201)
    return "New Public Comment"


def propose_an_item(client, admin, resident):
    ok(client.post("/api/agendas/council/submissions", json={"title": "Crosswalk"}), 201)
    return "New Council Submission"


def finalize_an_agenda(client, admin, resident):
    finalize(client, make_agenda(admin)["id"])
    return "Agenda Published"


def publish_a_notice(client, admin, resident):
    ok(agree(client, "POST", "/api/notices", json={"title": "Paving", "category": "news"}), 201)
    return "Paving"


def publish_a_draft_notice(client, admin, resident):
    draft = ok(admin.post("/api/notices", json={"title": "Mowing", "category": "news", "is_published": False}), 201)["id"]
    ok(agree(client, "PATCH", f"/api/notices/{draft}", json={"is_published": True}))
    return "Mowing"


def _category(admin, policy="open"):
    return ok(admin.post("/api/blog/categories", json={"name": f"News {uid()}", "comment_policy": policy}), 201)["id"]


def publish_a_post(client, admin, resident):
    ok(agree(client, "POST", "/api/blog/posts", json={"category_id": _category(admin), "title": "Parks", "body": "Text", "is_published": True}), 201)
    return "New Blog Post"


def publish_a_draft_post(client, admin, resident):
    draft = ok(admin.post("/api/blog/posts", json={"category_id": _category(admin), "title": "Trails", "body": "Text", "is_published": False}), 201)
    ok(agree(client, "PATCH", f"/api/blog/posts/{draft['id']}", json={"is_published": True}))
    return "New Blog Post"


def comment_on_a_post(client, admin, resident):
    post = ok(agree(admin, "POST", "/api/blog/posts", json={
        "category_id": _category(admin, "moderated"), "title": "Parks", "body": "Text", "is_published": True}), 201)["id"]
    ok(client.post(f"/api/blog/public/posts/{post}/comments", json={"author_name": "Sam", "body": "Good news"}), 201)
    return "Awaiting Moderation"


def file_a_complaint(client, admin, resident):
    ok(client.post("/api/complaints", json={"conduct_description": "Debris"}))
    return "New Complaint"


def issue_a_notice_of_violation(client, admin, resident):
    from datetime import timedelta

    from app.values.civic_time import city_today

    case = ok(admin.post("/api/complaints", json={
        "subject_property_address": "12 Elm St", "ordinance_section": "Sec. 4-2", "conduct_description": "Debris"}))["id"]
    ok(agree(client, "POST", f"/api/complaints/{case}/nov", json={
        "issuing_official": "Code Officer", "required_action": "Remove it", "observed_violation": "Boards", "violation_datetime": "2026-01-05",
        "compliance_deadline": (city_today() + timedelta(days=14)).isoformat()}))
    return "Notice of Violation Issued"


def _register(client):
    ok(client.post("/api/permits/contractors/mine", json={"license_number": f"LIC-{uid()}", "business_name": "Oakridge Builders"}), 201)


def register_as_a_contractor(client, admin, resident):
    _register(client)
    return "New Contractor Registration"


def change_a_registration(client, admin, resident):
    _register(client)
    ok(client.patch("/api/permits/contractors/mine", json={"insurance_expires_at": "2099-01-01"}))
    return "Contractor Registration Updated"


def renew_a_permit(client, admin, resident):
    permit = make_permit(admin, resident)["id"]
    sql("UPDATE permits SET status = 'approved' WHERE id = %s", permit)
    ok(agree(client, "POST", f"/api/permits/{permit}/renew"), 201)
    return "Renewal Application"


def upload_an_insurance_certificate(client, admin, resident):
    _register(client)
    ok(agree(client, "POST", "/api/permits/contractors/mine/coi", files={"file": ("coi.pdf", small_pdf(), "application/pdf")}), 201)
    return "Contractor COI Uploaded"


def report_a_pothole(client, admin, resident):
    ok(client.post("/api/complaints/work-orders/public", json={"category": "Pothole", "description": "Please fix it"}), 201)
    return "New 311 Request"


def ask_for_records(client, admin, resident):
    ok(client.post("/api/records/requests/public", json={
        "subject": "Budget", "requester_name": "Sam", "requester_email": "sam@example.com"}), 201)
    return "New FOIA Request"


def ask_for_a_hall(client, admin, resident):
    from app.values.civic_time import city_today

    hall = sql("INSERT INTO reservable_facilities (name) VALUES (%s) RETURNING id", f"Hall {uid()}")[0]
    ok(client.post("/api/calendar/reservations/public", json={
        "facility_id": hall, "event_date": (city_today() + timedelta(days=30)).isoformat(), "requester_name": "Sam", "requester_phone": "555-0100", "event_title": "Party",
        "accepted_terms": True}), 201)
    return "New Facility Reservation Request"


def enter_a_reservation_through_the_assistant(client, admin, resident):
    from app.values.civic_time import city_today

    hall = f"Hall {uid()}"
    sql("INSERT INTO reservable_facilities (name) VALUES (%s)", hall)
    done("create_facility_reservation", {**client.user, "role": "admin", "permissions": ["*"]}, facility_name=hall, requester_name="Sam",
        requester_phone="555-0100", event_date=(city_today() + timedelta(days=30)).isoformat())
    ok(client.get("/api/me"))  # queued mail goes out after a request
    return "New Facility Reservation Request"


def register_a_child(client, admin, resident):
    program = ok(admin.post("/api/calendar/programs", json={"title": f"Camp {uid()}", "start_date": "2099-06-01", "capacity": 5}), 201)["id"]
    ok(client.post(f"/api/calendar/programs/{program}/register", json={"participant_name": "Kid", "contact_phone": "555-0100"}), 201)
    return "New Program Registration"


@pytest.mark.parametrize("act", [
    comment_on_an_agenda, propose_an_item, finalize_an_agenda, publish_a_notice, publish_a_draft_notice, publish_a_post,
    publish_a_draft_post, comment_on_a_post, file_a_complaint, issue_a_notice_of_violation, register_as_a_contractor,
    change_a_registration, renew_a_permit, upload_an_insurance_certificate, report_a_pothole, ask_for_records, ask_for_a_hall,
    enter_a_reservation_through_the_assistant, register_a_child])
def test_only_the_others_are_told(pair, admin_client, applicant_client, act):
    acting, other, sent = pair
    subject = act(acting, admin_client, applicant_client)

    def told(person):
        return sum(subject in message["subject"] and "Received" not in message["subject"] for message in to(sent, person.user["email"]))

    assert (told(acting), told(other)) == (0, 1)


def test_a_visitor_comment_is_told_to_everyone_chosen(pair, admin_client, anon_client):
    acting, other, sent = pair
    post = ok(agree(admin_client, "POST", "/api/blog/posts", json={
        "category_id": _category(admin_client, "moderated"), "title": "Parks", "body": "Text", "is_published": True}), 201)["id"]
    ok(anon_client.post(f"/api/blog/public/posts/{post}/comments", json={"author_name": "Sam", "body": "Good news"}), 201)
    assert [sum("Awaiting Moderation" in m["subject"] for m in to(sent, p.user["email"])) for p in (acting, other)] == [1, 1]


def test_a_file_added_to_an_accepted_proposal_is_not_told_to_the_member_who_added_it(pair, admin_client, api_app):
    _, other, sent = pair
    member = sign_up(api_app, "council_member", "agendas.submit")
    sql("UPDATE core_integrations SET config = jsonb_set(config, '{agendas_council_submission,user_ids}', %s::jsonb) WHERE provider = 'email_routing'",
        json.dumps([member.user["id"], other.user["id"]]))
    url = "/api/agendas/council/submissions"
    proposal = ok(member.post(url, json={"title": "Crosswalk"}), 201)["id"]
    ok(admin_client.post(f"{url}/{proposal}/accept", json={"agenda_id": make_agenda(admin_client)["id"]}))
    sent.clear()
    ok(member.post(f"{url}/{proposal}/documents", files={"file": ("map.txt", b"Map")}), 201)
    assert to(sent, member.user["email"]) == []
    assert [m["subject"] for m in to(sent, other.user["email"])] == ["[DocketHall] File Waiting for Approval: Crosswalk"]


def add_a_step(admin, permit, person):
    ok(admin.post(f"/api/permits/{permit['id']}/workflow", json={
        "step_name": "Plan check", "status": "in_progress", "assigned_to": person.user["username"]}), 201)
    return "Review Requested"


def start_a_step(admin, permit, person):
    step = sql("INSERT INTO permit_workflow_steps (permit_id, step_name, assigned_to, status) VALUES (%s, 'Plan check', %s, 'pending') RETURNING id",
               permit["id"], person.user["username"])[0]
    ok(admin.patch(f"/api/permits/{permit['id']}/workflow/{step}", json={"status": "in_progress"}))
    return "Review Requested"


def upload_an_as_built_drawing(admin, permit, person):
    sql("UPDATE permit_types SET requires_as_built = TRUE, as_built_approver_role = 'city_engineer' WHERE id = %s", permit["permit_type_id"])
    sql("UPDATE permits SET status = 'issued', as_built_status = 'pending_submission' WHERE id = %s", permit["id"])
    sql("UPDATE users SET title = 'City Engineer' WHERE id = %s", person.user["id"])
    ok(admin.post(f"/api/permits/{permit['id']}/documents", data={"doc_category": "As-Built"},
                  files={"file": ("plan.pdf", small_pdf(), "application/pdf")}), 201)
    return "As-Built Drawing Submitted"


@pytest.mark.parametrize("watches", [False, True])
@pytest.mark.parametrize("act", [add_a_step, start_a_step, upload_an_as_built_drawing])
def test_one_person_gets_one_message_about_one_event(pair, admin_client, applicant_client, act, watches):
    """Whoever is asked to look at something was also told, as one of the group or a watcher, that it had changed."""
    acting, other, sent = pair
    permit = make_permit(admin_client, applicant_client)
    if watches:
        sql("DELETE FROM core_integrations WHERE provider = 'email_routing'")
        ok(admin_client.put(f"/api/permits/{permit['id']}/watchers", json={"user_ids": [other.user["id"]]}))
    sent.clear()
    subject = act(acting, permit, other)
    (message,) = to(sent, other.user["email"])
    assert subject in message["subject"]
    assert to(sent, acting.user["email"]) == []
