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

"""Turning parts of the site on and off is for administrators, and each change is in the audit log."""
"""What a Notice of Violation says: who sent it, what was found and when, and how to ask for a hearing."""

import io
from datetime import date, datetime, timedelta

import pytest
from pypdf import PdfReader

from tests.support.outbox import mail_settings
from tests.support.payments import ok, sql
from tests.support.questions import agree, question


@pytest.fixture()
def case(admin_client):
    """The address of a new complaint, in a city five or six hours behind UTC."""
    ok(admin_client.put("/api/branding", json={"city_timezone": "America/Chicago"}))
    made = ok(admin_client.post("/api/complaints", json={"subject_property_address": "12 Elm St", "ordinance_section": "Sec. 4-2", "conduct_description": "Debris"}))
    return f"/api/complaints/{made['id']}"


def issue(client, case, happened="2026-01-05", **over):
    from app.values.civic_time import city_today

    return agree(client, "POST", f"{case}/nov", json={
        "issuing_official": "Code Officer", "required_action": "Remove debris", "violation_datetime": happened,
        "observed_violation": "Boards and tires by the garage",
        "compliance_deadline": (city_today() + timedelta(days=14)).isoformat(), **over})


def printed(client, case) -> str:
    res = client.get(f"{case}/nov-pdf")
    assert res.status_code == 200, res.text
    return " ".join(" ".join(p.extract_text() for p in PdfReader(io.BytesIO(res.content)).pages).split())


@pytest.mark.parametrize(("happened", "shown"), [("2026-01-05T14:30", "5 Jan 2026, 2:30 PM"), ("2026-01-05", "5 Jan 2026")])
def test_the_notice_says_when_the_violation_happened(admin_client, case, happened, shown):
    assert ok(issue(admin_client, case, happened))["nov_violation_datetime"] == happened
    assert f"Date of Violation {shown}" in printed(admin_client, case)


@pytest.mark.parametrize("happened", ["", "yesterday", "01/05/2026", "2026-02-30", "2026-01-05T25:00", "2026-01-05T14:30Z"])
def test_a_notice_needs_a_real_date(admin_client, case, happened):
    assert issue(admin_client, case, happened).status_code == 400
    assert ok(admin_client.get(case))["nov_issued_at"] in (None, "")


def test_the_violation_cannot_be_later_than_now_in_the_city(admin_client, case):
    from app.values.civic_time import city_now

    now = city_now().replace(tzinfo=None)
    for ahead in (timedelta(minutes=2), timedelta(days=1)):
        assert issue(admin_client, case, (now + ahead).isoformat(timespec="minutes")).status_code == 400
    ok(issue(admin_client, case, now.isoformat(timespec="minutes")))


def test_a_notice_printed_again_keeps_the_day_it_was_issued(admin_client, case):
    """The time to ask for a hearing runs from that day."""
    ok(issue(admin_client, case, "2026-01-05"))
    # An evening in the city, which is already the next day in UTC.
    sql("UPDATE complaints SET nov_issued_at = %s", datetime.fromisoformat("2026-02-11T03:00:00+00:00"))
    assert "Date Issued: 10 Feb 2026" in printed(admin_client, case)


def test_a_notice_cannot_be_printed_before_it_is_issued(admin_client, case):
    refused = admin_client.get(f"{case}/nov-pdf")
    assert (refused.status_code, refused.json()["detail"]) == (409, "Issue the Notice of Violation before printing it")


def test_the_notice_says_what_the_city_saw_and_not_what_the_complaint_said(admin_client, case):
    sql("UPDATE complaints SET conduct_description = 'I see it from my kitchen window next door'")
    for blank in ("", "  "):
        assert issue(admin_client, case, observed_violation=blank).status_code == 422
    ok(issue(admin_client, case))
    text = printed(admin_client, case)
    assert "Boards and tires by the garage" in text and "kitchen window" not in text


def test_an_older_notice_is_printed_once_staff_add_what_the_city_saw(admin_client, case):
    add = {"nov_observed_violation": "Tires by the garage"}
    assert admin_client.patch(case, json=add).status_code == 409  # nothing was issued yet
    ok(issue(admin_client, case))
    sql("UPDATE complaints SET nov_observed_violation = ''")
    refused = admin_client.get(f"{case}/nov-pdf")
    assert refused.status_code == 409 and "Add the observed violation" in refused.json()["detail"]
    assert ok(admin_client.patch(case, json=add))["nov_observed_violation"] == "Tires by the garage"
    assert "Tires by the garage" in printed(admin_client, case)
    # It may have been delivered by now.
    assert admin_client.patch(case, json={"nov_observed_violation": "Something else"}).status_code == 409


def test_what_the_city_saw_is_only_for_staff(admin_client, anon_client, case):
    number = ok(issue(admin_client, case))["complaint_number"]
    found = ok(anon_client.get("/api/complaints/public-lookup", params={"number": number}))
    assert found["nov_required_action"] == "Remove debris" and "nov_observed_violation" not in found


def test_the_notice_names_the_city_and_leaves_out_the_stage(admin_client, case):
    ok(admin_client.put("/api/branding", json={"city_title": "City of Oakridge"}))
    ok(issue(admin_client, case))
    text = printed(admin_client, case)
    assert "City of Oakridge" in text and "Formal Nov" not in text and "Enforcement Stage" not in text


def test_the_last_day_to_ask_for_a_hearing_is_counted_in_the_city(admin_client, case):
    ok(issue(admin_client, case))
    # An evening in the city, which is already the next day in UTC.
    sql("UPDATE complaints SET nov_issued_at = %s", datetime.fromisoformat("2026-02-11T03:00:00+00:00"))
    text = printed(admin_client, case)
    assert "before the City Council within 10 days of this Notice. The last day to ask is 20 Feb 2026." in text
    assert "To ask for a hearing, contact the city." in text


def test_the_city_sets_the_hearing_terms_and_an_issued_notice_keeps_its_days(admin_client, case):
    url = "/api/complaints/settings"
    ok(admin_client.put(url, json={
        "hearing_body": "Board of Appeals", "hearing_request_days": 21, "hearing_instructions": "Write to the clerk."}))
    noted = ok(issue(admin_client, case))["activity"]
    assert any("21-day public hearing request window" in a["note"] for a in noted)
    ok(admin_client.put(url, json={"hearing_request_days": 5}))
    text = printed(admin_client, case)
    assert "before the Board of Appeals within 21 days" in text and "Write to the clerk." in text
    for days in (0, 366):
        assert admin_client.put(url, json={"hearing_request_days": days}).status_code == 422
    assert ok(admin_client.put(url, json={"hearing_body": " "}))["hearing_body"] == "City Council"


def test_line_breaks_in_the_corrective_action_are_kept(admin_client, case):
    ok(issue(admin_client, case, required_action="Remove the tires\nMow the lawn"))
    pages = PdfReader(io.BytesIO(admin_client.get(f"{case}/nov-pdf").content)).pages
    lines = [line.strip() for page in pages for line in page.extract_text().splitlines()]
    assert "Remove the tires" in lines and "Mow the lawn" in lines


@pytest.mark.parametrize(("fine", "title", "row"), [
    ("$0.00", "Notice of Municipal Code Violation", "Administrative Citation None assessed"),
    ("$150.00", "Administrative Citation & Notice of Violation", "Administrative Citation $150.00"),
])
def test_only_a_notice_with_a_fine_is_called_a_citation(admin_client, case, fine, title, row):
    ok(issue(admin_client, case))
    ok(admin_client.patch(case, json={"citation_amount": fine}))
    made = PdfReader(io.BytesIO(admin_client.get(f"{case}/nov-pdf").content))
    assert made.metadata.title.startswith(f"{title} — ")
    assert row in printed(admin_client, case)


def a_case(client, **fields) -> str:
    made = ok(client.post("/api/complaints", json={"conduct_description": "Debris", **fields}))
    return f"/api/complaints/{made['id']}"


@pytest.mark.parametrize(("fields", "refusal"), [
    ({"subject_property_address": "12 Elm St"}, "Record the ordinance cited"),
    ({"subject_property_address": "12 Elm St", "ordinance_section": "  "}, "Record the ordinance cited"),
    ({"ordinance_section": "Sec. 4-2"}, "Record the property address or the person named"),
])
def test_a_notice_is_not_issued_nearly_blank(admin_client, fields, refusal):
    case = a_case(admin_client, **fields)
    refused = issue(admin_client, case)
    assert refused.status_code == 409 and refused.json()["detail"].startswith(refusal)
    after = ok(admin_client.get(case))
    assert after["nov_issued_at"] in (None, "") and after["status"] == "submitted"


@pytest.mark.parametrize(("fields", "shown", "left_off"), [
    ({"subject_property_address": "12 Elm St"}, "Property / Location 12 Elm St", "Subject / Owner"),
    ({"subject_person_name": "Lee Owner"}, "Subject / Owner Lee Owner", "Property / Location"),
])
def test_a_notice_names_a_property_or_a_person(admin_client, fields, shown, left_off):
    case = a_case(admin_client, ordinance_section="Sec. 4-2", **fields)
    ok(issue(admin_client, case))
    text = printed(admin_client, case)
    assert shown in text and left_off not in text and "Not recorded" not in text and "Sec. 4-2" in text


def test_a_linked_code_section_counts_as_the_ordinance_cited(admin_client):
    case = a_case(admin_client, subject_property_address="12 Elm St")
    chapter = ok(admin_client.post("/api/codification/chapters", json={"code_prefix": "4", "title": "Nuisances"}), 201)
    section = ok(agree(admin_client, "POST", "/api/codification/sections", json={
        "chapter_id": chapter["id"], "section_number": "4-2", "title": "Weeds"}), 201)
    ok(admin_client.patch(case, json={"code_section_id": section["id"]}))
    ok(issue(admin_client, case))
    assert "Ordinance Cited § 4-2 Weeds" in printed(admin_client, case)


@pytest.mark.parametrize(("title", "shown"), [("Code Officer", "Dana Reed, Code Officer"), ("", "Dana Reed")])
@pytest.mark.parametrize("typed", ["admin", "ADMIN", "Dana Reed"])
def test_the_official_is_printed_by_name_and_title_and_not_by_sign_in_name(admin_client, case, typed, title, shown):
    sql("UPDATE users SET first_name = 'Dana', last_name = 'Reed', title = %s WHERE username = 'admin'", title)
    assert ok(issue(admin_client, case, issuing_official=typed))["nov_issuing_official"] == shown
    assert f"Issuing Official {shown}" in printed(admin_client, case)


def test_each_official_gets_the_name_on_their_own_account(admin_client):
    from app.db import pool
    from app.modules.complaints.violation_notices import _official

    accounts = {}
    for username, first in (("first.officer", "Dana"), ("second.officer", "Sam")):
        accounts[first] = sql("INSERT INTO users (username, password_hash, role, first_name, last_name) "
                                "VALUES (%s, 'x', 'non_admin_staff', %s, 'Reed') RETURNING id", username, first)[0]
    with pool.connection() as conn:
        for (first, user_id), username in zip(accounts.items(), ("first.officer", "second.officer"), strict=True):
            assert _official(conn, username, {"id": user_id, "username": username}) == f"{first} Reed"


@pytest.mark.parametrize("typed", ["admin", "officer@example.com"])
def test_an_email_address_or_a_nameless_account_is_no_official(admin_client, case, typed):
    sql("UPDATE users SET first_name = '', last_name = '' WHERE username = 'admin'")
    refused = issue(admin_client, case, issuing_official=typed)
    assert refused.status_code == 400 and refused.json()["detail"][0]["loc"][-1] == "issuing_official"
    assert ok(admin_client.get(case))["nov_issued_at"] in (None, "")


def test_someone_else_can_be_named_as_the_official(admin_client, case):
    sql("UPDATE users SET first_name = 'Dana', last_name = 'Reed' WHERE username = 'admin'")
    assert ok(issue(admin_client, case, issuing_official="Sam Ortiz, Inspector"))["nov_issuing_official"] == "Sam Ortiz, Inspector"


@pytest.mark.parametrize(("email", "told"), [("robin@example.com", [["robin@example.com"]]), ("", [])])
def test_the_person_who_complained_is_told_of_a_notice(admin_client, monkeypatch, email, told):
    case = a_case(admin_client, subject_property_address="12 Elm St", ordinance_section="Sec. 4-2", complainant_email=email)
    sent = []
    monkeypatch.setattr("app.messages.mail.send_direct_email", lambda to, subject, body, **_: sent.append((to, subject, body)))
    ok(issue(admin_client, case))
    assert [to for to, _, _ in sent] == told
    for _, subject, body in sent:
        assert subject.endswith(": Notice of Violation Issued") and "has issued a Notice of Violation about your complaint" in body


@pytest.mark.parametrize(("change", "told"), [
    ({"hearing_requested": True}, "Hearing Requested"), ({"internal_notes": "Called"}, ""),
])
def test_the_person_who_complained_is_told_only_of_a_new_status(admin_client, monkeypatch, change, told):
    case = a_case(admin_client, complainant_email="robin@example.com")
    sent = []
    monkeypatch.setattr("app.messages.mail.send_direct_email", lambda to, subject, *_, **__: sent.append(subject))
    ok(admin_client.patch(case, json=change))
    assert [subject.split(": ")[-1] for subject in sent] == ([told] if told else [])


def test_a_visit_that_closes_the_case_says_why_and_tells_the_person_who_complained(admin_client, monkeypatch):
    case = a_case(admin_client, complainant_email="robin@example.com")
    sent = []
    monkeypatch.setattr("app.messages.mail.send_direct_email", lambda to, subject, body, **_: sent.append(body))
    visit = {"outcome": "in_compliance", "resolve_if_compliant": True, "inspect_date": "2026-03-04", "notes": "Gate code 4411"}
    closed = ok(admin_client.post(f"{case}/reinspections", json=visit), 201)
    assert closed["final_resolution"] == "Found in compliance at the reinspection on 4 Mar 2026."
    assert len(sent) == 1 and closed["final_resolution"] in sent[0] and "4411" not in sent[0]
    ok(admin_client.post(f"{case}/reinspections", json=visit), 201)
    assert len(sent) == 1


def test_a_visit_keeps_the_resolution_already_written(admin_client):
    case = a_case(admin_client)
    ok(admin_client.patch(case, json={"final_resolution": "Owner cleared the lot"}))
    closed = ok(admin_client.post(f"{case}/reinspections", json={"outcome": "in_compliance", "resolve_if_compliant": True}), 201)
    assert closed["final_resolution"] == "Owner cleared the lot"


def test_the_enforcement_stage_follows_the_status(admin_client, case):
    assert ok(issue(admin_client, case))["enforcement_stage"] == "formal_nov"
    closed = ok(admin_client.patch(case, json={"status": "resolved", "final_resolution": "Cleared"}))
    assert closed["enforcement_stage"] == "closed"
    assert ok(admin_client.patch(case, json={"status": "investigating"}))["enforcement_stage"] == "intake"


def test_a_notice_on_a_closed_case_opens_it_again_everywhere(admin_client, anon_client, case):
    ok(admin_client.patch(case, json={"status": "resolved", "final_resolution": "Owner cleared the lot"}))
    ok(issue(admin_client, case))
    (shown,) = ok(anon_client.get("/api/complaints/public-log"))["items"]
    assert (shown["status"], shown["enforcement_stage"], shown["final_resolution"], shown["resolved_at"]) == (
        "notice_of_violation", "formal_nov", "", "")
    assert "Case reopened. It was resolved before: Owner cleared the lot" in [a["note"] for a in shown["activity"]]


def test_a_notice_keeps_what_was_written_on_an_open_case(admin_client, case):
    ok(admin_client.patch(case, json={"final_resolution": "Owner agreed to clear it"}))
    issued = ok(issue(admin_client, case))
    assert issued["final_resolution"] == "Owner agreed to clear it"
    assert not any("reopened" in a["note"] for a in issued["activity"])


def test_a_notice_needs_a_case(admin_client):
    assert issue(admin_client, "/api/complaints/999999").status_code == 404


@pytest.mark.parametrize(("days", "status"), [(-1, 400), (0, 200)])
def test_a_deadline_is_today_or_later(admin_client, case, days, status):
    from app.values.civic_time import city_today

    assert issue(admin_client, case, compliance_deadline=(city_today() + timedelta(days=days)).isoformat()).status_code == status


def test_a_notice_asks_first_and_says_when_it_replaces_one(admin_client, case):
    mail_settings()
    sql("UPDATE complaints SET complainant_email = 'robin@example.com'")
    body = {"issuing_official": "Code Officer", "required_action": "Mow", "observed_violation": "Tall grass",
            "violation_datetime": "2026-01-05", "compliance_deadline": (date.today() + timedelta(days=14)).isoformat()}
    first = question(admin_client.post(f"{case}/nov", json=body))
    assert first["title"].startswith("Issue a Notice of Violation for complaint ")
    assert first["because"][1:] == [
        "The person who complained is emailed that a notice was issued.", "A notice cannot be withdrawn here. You can only issue a corrected one."]
    assert sql("SELECT nov_issued_at FROM complaints") == (None,)
    assert ok(agree(admin_client, "POST", f"{case}/nov", json=body))["told"] == "The person who complained was emailed."
    sql("UPDATE complaints SET nov_issued_at = '2026-01-06T18:00:00Z', complainant_email = ''")
    again = question(admin_client.post(f"{case}/nov", json=body))
    assert again["because"][1:] == ["It replaces the notice issued on 6 Jan 2026."]
