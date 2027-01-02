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

"""What a permit's inspections, status changes and messages must have before they are saved, and who is told."""

import pytest

from app.values.dates import in_words
from tests.support.assistant import ADMIN, act
from tests.support.days import day
from tests.support.mail import collect, to
from tests.support.payments import make_permit, ok, sql
from tests.support.permits import permit_with_status, set_status, sign_up
from tests.support.questions import agree


@pytest.fixture()
def sent(monkeypatch):
    return collect(monkeypatch)


def entered_by_staff(admin, email="alex@example.com"):
    """A permit staff entered at the counter for someone without an account."""
    return make_permit(admin, admin, applicant_email=email)


def visit(client, permit, kind="Framing", **body):
    return client.post(f"/api/permits/{permit['id']}/inspections", json={"inspection_type": kind, **body})


def change(client, permit, **body):
    return client.patch(f"/api/permits/{permit['id']}", json=body)


# ------------------------------------------------------------------ results


@pytest.mark.parametrize("result", ["failed", "partial"])
def test_a_visit_that_did_not_pass_says_what_must_be_corrected(admin_client, applicant_client, result):
    permit = permit_with_status(admin_client, applicant_client, "issued")
    refused = visit(admin_client, permit, result=result, notes="  ")
    assert refused.status_code == 400 and "what must be corrected" in refused.text and "notes" in refused.text
    planned = ok(visit(admin_client, permit), 201)["inspections"][-1]
    url = f"/api/permits/{permit['id']}/inspections/{planned['id']}"
    assert admin_client.patch(url, json={"result": result}).status_code == 400
    assert admin_client.patch(url, json={"result": result, "checklist": [{"item": "Ties", "status": "pass"}]}).status_code == 400
    ok(admin_client.patch(url, json={"checklist": [{"item": "Ties", "status": "fail"}]}))
    ok(admin_client.patch(url, json={"result": result}))  # the item marked Fail is the reason
    ok(admin_client.patch(url, json={"checklist": []}))  # the result itself did not change
    ok(visit(admin_client, permit, result=result, notes="Ties missing"), 201)


def test_notes_already_on_the_visit_are_its_reason(admin_client, applicant_client):
    permit = permit_with_status(admin_client, applicant_client, "issued")
    planned = ok(visit(admin_client, permit, notes="Ties missing"), 201)["inspections"][-1]
    url = f"/api/permits/{permit['id']}/inspections/{planned['id']}"
    assert admin_client.patch(url, json={"result": "failed", "notes": ""}).status_code == 400
    ok(admin_client.patch(url, json={"result": "failed"}))


def test_work_passes_only_on_a_permit_that_was_issued(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client)
    planned = ok(visit(admin_client, permit), 201)["inspections"][-1]
    url = f"/api/permits/{permit['id']}/inspections/{planned['id']}"
    for refused in (visit(admin_client, permit, result="passed"), admin_client.patch(url, json={"result": "passed"})):
        assert refused.status_code == 409 and "This permit is not issued, so Framing cannot pass yet" in refused.text
    ok(visit(admin_client, permit, "Setback Check", result="passed"), 201)  # a visit to the site may come first
    ok(visit(admin_client, permit, result="failed", notes="Work started without a permit"), 201)
    set_status(permit, "issued")
    ok(agree(admin_client, "PATCH", url, json={"result": "passed"}))
    set_status(permit, "under_review")
    ok(admin_client.patch(url, json={"result": "passed", "notes": "Ties seen"}))  # it had passed already


@pytest.mark.parametrize("status", ["issued", "closed", "expired"])
def test_the_result_of_a_finished_permit_can_still_be_written_down(admin_client, applicant_client, status):
    permit = permit_with_status(admin_client, applicant_client, "issued")
    planned = ok(visit(admin_client, permit), 201)["inspections"][-1]
    set_status(permit, status)
    ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}/inspections/{planned['id']}", json={"result": "passed"}))


def test_a_visit_without_a_day_is_not_called_scheduled(admin_client, sent):
    permit = entered_by_staff(admin_client)
    set_status(permit, "issued")
    sent.clear()
    planned = ok(visit(admin_client, permit), 201)["inspections"][-1]
    (mail,) = to(sent, "alex@example.com")
    assert "Inspection Planned" in mail["subject"] and "its day is not set yet" in mail["body"]
    assert "scheduled" not in (mail["subject"] + mail["body"]).lower()
    sent.clear()
    ok(admin_client.patch(f"/api/permits/{permit['id']}/inspections/{planned['id']}", json={"scheduled_date": day()}))
    (mail,) = to(sent, "alex@example.com")
    assert "Scheduled" in mail["subject"] and in_words(day()) in mail["body"] and "not set yet" not in mail["body"]


# ------------------------------------------------------------------ closing and withdrawing


@pytest.mark.parametrize(("visits", "issue"), [
    ([("Framing", "failed"), ("Final", "passed")], "Framing did not pass."),
    ([("Framing", "partial"), ("Final", "passed")], "Framing passed only in part."),
    ([("Framing", "passed"), ("Final", "scheduled")], "Final has not been made yet."),
    ([("Framing", "passed")], "No final inspection is recorded."),
    ([("Framing", "failed"), ("Framing", "passed"), ("Final Inspection", "passed")], ""),
    ([("Final", "cancelled")], "Final was cancelled and not done again."),
    ([("Final", "cancelled"), ("Final", "passed")], ""),
    ([], ""),
])
def test_a_permit_is_closed_over_unfinished_inspections_only_on_purpose(admin_client, applicant_client, visits, issue):
    permit = permit_with_status(admin_client, applicant_client, "issued")
    for kind, result in visits:
        ok(visit(admin_client, permit, kind, result=result, notes="Seen"), 201)
    issues = [issue] if issue else []
    assert ok(admin_client.get(f"/api/permits/{permit['id']}"))["closing_inspection_issues"] == issues
    assert ok(applicant_client.get(f"/api/permits/{permit['id']}"))["closing_inspection_issues"] == []
    sql("DELETE FROM permit_fee_entries WHERE permit_id = %s", permit["id"])
    sql("UPDATE permits SET fee_amount_cents = NULL WHERE id = %s", permit["id"])
    asked = change(admin_client, permit, status="closed")
    assert asked.status_code == (409 if issue else 200) and issue in asked.text, asked.text
    if issue:
        ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}", json={"status": "closed"}, reason="Seen from the road"))
        assert issue in sql("SELECT summary FROM core_audit_log WHERE action = 'permits.override'")[0]


def test_inspections_do_not_hold_a_closing_while_they_are_switched_off(admin_client, applicant_client):
    permit = permit_with_status(admin_client, applicant_client, "issued")
    ok(visit(admin_client, permit, result="failed", notes="Seen"), 201)
    ok(admin_client.patch("/api/modules/admin/permits", json={"features": {"inspections": False}}))
    asked = change(admin_client, permit, status="closed")
    assert "did not pass" not in asked.text


def test_a_denied_application_cannot_be_withdrawn(admin_client, applicant_client):
    denied, open_one = make_permit(admin_client, applicant_client), make_permit(admin_client, applicant_client)
    ok(agree(admin_client, "PATCH", f"/api/permits/{denied['id']}", json={"status": "denied", "review_notes": "Not allowed here."}))
    refused = change(admin_client, denied, status="withdrawn")
    assert refused.status_code == 409 and "nothing left to withdraw" in refused.text
    assert ok(admin_client.get(f"/api/permits/{denied['id']}"))["status"] == "denied"
    ok(change(admin_client, denied, status="under_review"))
    ok(agree(admin_client, "PATCH", f"/api/permits/{open_one['id']}", json={"status": "withdrawn"}))


# ------------------------------------------------------------------ what the applicant is emailed


def test_an_approval_brings_the_note_written_for_the_applicant(admin_client, sent):
    permit = entered_by_staff(admin_client)
    sent.clear()
    ok(change(admin_client, permit, status="approved", review_notes="Keep the oak tree."))
    (mail,) = to(sent, "alex@example.com")
    assert "Keep the oak tree." in mail["body"]


def test_an_approval_brings_a_note_saved_before_it_but_not_an_answered_request(admin_client, sent):
    noted, asked = entered_by_staff(admin_client), entered_by_staff(admin_client)
    ok(change(admin_client, noted, review_notes="Keep the oak tree."))
    ok(change(admin_client, asked, status="needs_info", review_notes="Send a survey."))
    sent.clear()
    ok(change(admin_client, noted, status="approved"))
    ok(change(admin_client, asked, status="approved"))
    first, second = to(sent, "alex@example.com")
    assert "Keep the oak tree." in first["body"] and "Send a survey." not in second["body"]


def test_a_message_reaches_the_applicant_of_a_permit_staff_entered(admin_client, sent):
    permit = entered_by_staff(admin_client)
    url = f"/api/permits/{permit['id']}/messages"
    sent.clear()
    assert ok(admin_client.post(url, json={"body": "Please call"}), 201)["told"] == "alex@example.com was emailed."
    (mail,) = to(sent, "alex@example.com")
    assert "Please call" in mail["body"]
    sent.clear()
    assert "told" not in ok(admin_client.post(url, json={"body": "Look again", "is_internal": True}), 201)
    assert to(sent, "alex@example.com") == []


def test_the_sender_learns_that_nobody_was_emailed(admin_client, api_app, sent):
    without = entered_by_staff(admin_client, "")
    set_address = "UPDATE permits SET applicant_email = '', applicant_phone = '555-010-0100' WHERE id = %s"
    sql(set_address, without["id"])
    assert ok(admin_client.post(f"/api/permits/{without['id']}/messages", json={"body": "Hello"}), 201)["told"] == "No email address was given or confirmed, so tell them yourself."
    told, _ = act("send_permit_message", {"permit_number": without["permit_number"], "body": "Hello"}, ADMIN)
    assert told["note"] == "No email address was given or confirmed, so tell them yourself."
    # Staff who apply for themselves are not emailed their own words.
    clerk = sign_up(api_app, "non_admin_staff", "permits.manage", "permits.submit")
    own = entered_by_staff(clerk, clerk.user["email"].upper())
    sent.clear()
    assert "told" not in ok(clerk.post(f"/api/permits/{own['id']}/messages", json={"body": "Mine"}), 201)
    assert not [m for m in sent if any(a.lower() == clerk.user["email"] for a in m["to"])]


def test_the_sender_learns_that_an_email_did_not_go_out(admin_client, monkeypatch):
    permit = entered_by_staff(admin_client)
    monkeypatch.setattr("app.modules.permits.messages.send_direct_email", lambda *_args, **_more: 0)
    assert ok(admin_client.post(f"/api/permits/{permit['id']}/messages", json={"body": "Hello"}), 201)["told"].startswith("No email was sent")


def test_an_applicant_is_not_told_about_email(admin_client, applicant_client, sent):
    permit = make_permit(admin_client, applicant_client)
    assert "told" not in ok(applicant_client.post(f"/api/permits/{permit['id']}/messages", json={"body": "Hi"}), 201)
