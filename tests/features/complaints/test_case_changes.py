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


"""What staff change on a case: its fields, stage, visits and link to the City Code, and what the history says."""

import io
from datetime import timedelta

import pytest
from pypdf import PdfReader

from app.civic_time import city_today
from app.dates import in_words
from app.words import in_sentence
from tests.support.complaints import audits, file_complaint
from tests.support.modules import leave_out, switch_off
from tests.support.payments import ok, sql
from tests.support.questions import agree, question

URL = "/api/complaints"


@pytest.fixture()
def case(anon_client):
    """The address of a new complaint."""
    return f"{URL}/{file_complaint(anon_client, subject_property_address='12 Elm St')['id']}"


def day(offset):
    return (city_today() + timedelta(days=offset)).isoformat()


def change(admin, case, **fields):
    return ok(admin.patch(case, json=fields))


def code_section():
    chapter = sql("INSERT INTO code_chapters (code_prefix, title) VALUES ('N91', 'Nuisances') RETURNING id")[0]
    return sql("INSERT INTO code_sections (chapter_id, section_number, title, summary) "
               "VALUES (%s, '91.04', 'Tall grass', 'Mow it.') RETURNING id", chapter)[0]


def test_a_case_can_be_linked_to_a_section_of_the_city_code(admin_client, case):
    number = code_section()
    linked = change(admin_client, case, code_section_id=number)
    assert linked["code_section_id"] == number
    assert linked["linked_code_section"] == {
        "id": number, "section_number": "91.04", "title": "Tall grass", "summary": "Mow it.",
        "chapter_number": "N91", "chapter_title": "Nuisances"}
    assert ok(admin_client.get(URL))["items"][0]["linked_code_section"] == linked["linked_code_section"]
    sql("UPDATE complaints SET nov_issued_at = now(), nov_observed_violation = 'Tall grass'")
    pages = PdfReader(io.BytesIO(admin_client.get(f"{case}/nov-pdf").content)).pages
    notice = " ".join(" ".join(p.extract_text() for p in pages).split())
    assert "91.04 Tall grass" in notice and "Mow it." in notice

    assert admin_client.patch(case, json={"code_section_id": 999999}).status_code == 400
    assert ok(admin_client.get(case))["code_section_id"] == number
    cleared = change(admin_client, case, code_section_id=0)
    assert (cleared["code_section_id"], cleared["linked_code_section"]) == (None, None)


@pytest.mark.parametrize(("take_away", "still_read"), [(switch_off, True), (leave_out, False)])
def test_a_case_keeps_its_section_while_the_city_code_is_off_or_gone(admin_client, case, monkeypatch, take_away, still_read):
    number = code_section()
    section = change(admin_client, case, code_section_id=number)["linked_code_section"]
    take_away(monkeypatch, "codification")
    shown = section if still_read else None
    read = ok(admin_client.get(case))
    assert (read["code_section_id"], read["linked_code_section"]) == (number, shown)
    assert ok(admin_client.get(URL))["items"][0]["linked_code_section"] == shown
    sql("UPDATE complaints SET nov_issued_at = now(), nov_observed_violation = 'Tall grass'")
    assert admin_client.get(f"{case}/nov-pdf").status_code == 200

    linked = admin_client.patch(case, json={"code_section_id": number})
    assert linked.status_code == (200 if still_read else 400)
    if not still_read:
        assert linked.json()["detail"] == "Code section not found"
    assert change(admin_client, case, code_section_id=0)["code_section_id"] is None


@pytest.mark.parametrize("fields", [{"status": "lost"}, {"enforcement_stage": "lost"}])
def test_an_unknown_status_or_stage_is_refused(admin_client, case, fields):
    assert admin_client.patch(case, json=fields).status_code == 400


def test_closing_a_case_records_when_and_why(admin_client, case):
    number = case.rsplit("/", 1)[1]
    closed = change(admin_client, case, status="resolved", final_resolution=" Mowed ", investigation_report="Visited")
    assert (closed["status"], closed["final_resolution"], bool(closed["resolved_at"])) == ("resolved", "Mowed", True)
    assert closed["activity"][0]["note"] == "Status set to resolved; Final resolution updated; Investigation report updated"
    assert audits("complaints.updated") == [("admin", "complaints.updated", "complaints", number)]
    assert change(admin_client, case, status="dismissed")["resolved_at"] == closed["resolved_at"]


def test_asking_for_a_hearing_moves_the_case_unless_staff_choose_a_status(admin_client, case):
    asked = change(admin_client, case, hearing_requested=True)
    assert (asked["status"], bool(asked["hearing_requested_at"])) == ("hearing_requested", True)
    assert asked["activity"][0]["note"] == "Status set to hearing requested; Public hearing requested"
    assert change(admin_client, case, hearing_requested=True, status="council_review")["status"] == "council_review"


def test_the_citation_stage_records_when_it_was_issued(admin_client, case):
    cited = change(admin_client, case, enforcement_stage=" Citation ")
    assert cited["enforcement_stage"] == "citation"
    assert cited["citation_issued_at"]


def test_the_citation_stage_and_its_fine_can_be_saved_together(admin_client, case):
    cited = change(admin_client, case, enforcement_stage="citation", citation_amount="$150.00")
    assert (cited["enforcement_stage"], cited["citation_amount"]) == ("citation", "$150.00")
    assert cited["citation_issued_at"]
    again = change(admin_client, case, enforcement_stage="citation", citation_amount="$175.00")
    assert (again["citation_amount"], again["citation_issued_at"]) == ("$175.00", cited["citation_issued_at"])


@pytest.mark.parametrize("fine", ["lots", "-5", "$1,000,000.01"])
def test_a_fine_that_is_not_an_amount_is_refused_in_plain_words(admin_client, case, fine):
    refused = admin_client.patch(case, json={"citation_amount": fine})
    assert refused.status_code == 400
    [problem] = refused.json()["detail"]
    assert problem["loc"][-1] == "citation_amount"
    assert problem["msg"] == "Enter an amount such as $150.00, up to $1,000,000"


@pytest.mark.parametrize(("visit", "status", "stage"), [
    ({"outcome": "scheduled"}, "submitted", "reinspection"),
    ({"outcome": "non_compliant"}, "submitted", "reinspection"),
    ({"outcome": "in_compliance"}, "submitted", "intake"),
    ({"outcome": "in_compliance", "resolve_if_compliant": True}, "resolved", "closed"),
])
def test_what_a_visit_does_to_the_case(admin_client, case, visit, status, stage):
    # Only a visit still to come has a later date.
    when = day(3) if visit["outcome"] == "scheduled" else day(0)
    after = ok(admin_client.post(f"{case}/reinspections", json={**visit, "inspect_date": when}), 201)
    assert (after["status"], after["enforcement_stage"]) == (status, stage)
    assert after["reinspection_date"] == (when if visit["outcome"] == "scheduled" else "")
    assert bool(after["resolved_at"]) == (status == "resolved")
    assert [(r["inspect_date"], r["inspector"]) for r in after["reinspections"]] == [(when, "admin")]
    assert after["activity"][0]["note"] == f"Reinspection ({in_words(when)}): {in_sentence('reinspection_outcome', visit['outcome'])}"


@pytest.mark.parametrize("outcome", ["in_compliance", "non_compliant"])
def test_a_visit_has_no_result_before_it_is_made(admin_client, case, outcome):
    for typed, message in ((day(1), "The result of a visit cannot be dated in the future"), ("soon", "Enter the date of the visit")):
        res = admin_client.post(f"{case}/reinspections", json={"outcome": outcome, "inspect_date": typed, "resolve_if_compliant": True})
        assert (res.status_code, res.json()["detail"][0]["msg"]) == (400, message)
    after = ok(admin_client.get(case))
    assert (after["status"], after["reinspections"]) == ("submitted", [])
    made = ok(admin_client.post(f"{case}/reinspections", json={"outcome": outcome, "inspect_date": day(-1)}), 201)
    assert made["reinspections"][0]["inspect_date"] == day(-1)


def close(admin, case, status="resolved"):
    return change(admin, case, status=status, final_resolution="Owner mowed")


@pytest.mark.parametrize("status", ["resolved", "dismissed"])
@pytest.mark.parametrize("resent", [{}, {"final_resolution": "Owner mowed "}])
def test_reopening_a_case_takes_back_how_it_ended_but_keeps_it_in_the_history(admin_client, case, status, resent):
    close(admin_client, case, status)
    reopened = change(admin_client, case, status="investigating", **resent)
    assert (reopened["final_resolution"], reopened["resolved_at"]) == ("", "")
    assert [a["note"] for a in reopened["activity"]][:2] == [
        "Status set to investigating", f"Case reopened. It was {in_sentence('complaint_status', status)} before: Owner mowed"]


def test_new_words_typed_while_reopening_a_case_are_kept(admin_client, case):
    close(admin_client, case)
    reopened = change(admin_client, case, status="investigating", final_resolution="Grass is back")
    assert (reopened["final_resolution"], reopened["resolved_at"]) == ("Grass is back", "")


def test_asking_for_a_hearing_reopens_a_closed_case(admin_client, case):
    sql("UPDATE complaints SET status = 'dismissed', resolved_at = now()")
    asked = change(admin_client, case, hearing_requested=True)
    assert (asked["status"], asked["resolved_at"]) == ("hearing_requested", "")
    assert asked["activity"][1]["note"] == "Case reopened. It was dismissed / no violation before"


def test_a_closed_case_that_stays_closed_keeps_how_it_ended(admin_client, case):
    closed = close(admin_client, case)
    after = change(admin_client, case, internal_notes="Called")
    assert (after["final_resolution"], after["resolved_at"]) == ("Owner mowed", closed["resolved_at"])
    assert not any("reopened" in a["note"] for a in after["activity"])


def test_words_saved_early_on_an_open_case_stay(admin_client, case):
    change(admin_client, case, final_resolution="Will mow by Friday")
    assert change(admin_client, case, status="investigating")["final_resolution"] == "Will mow by Friday"


def test_a_visit_needs_a_known_outcome_and_can_be_deleted(admin_client, case):
    assert admin_client.post(f"{case}/reinspections", json={"outcome": "lost"}).status_code == 400
    assert admin_client.post(f"{URL}/999999/reinspections", json={"outcome": "scheduled"}).status_code == 404
    visit = ok(admin_client.post(f"{case}/reinspections", json={"outcome": "scheduled"}), 201)["reinspections"][0]
    assert visit["inspect_date"] == day(0)
    assert ok(agree(admin_client, "DELETE", f"{case}/reinspections/{visit['id']}"))["reinspections"] == []
    ok(agree(admin_client, "DELETE", f"{case}/reinspections/{visit['id']}"))
    assert audits("complaints.reinspection_deleted") == [
        ("admin", "complaints.reinspection_deleted", "complaint_reinspections", str(visit["id"]))]


def test_the_visit_queue_puts_the_earliest_date_first_and_leaves_out_closed_cases(admin_client, anon_client):
    ids = [file_complaint(anon_client)["id"] for _ in range(4)]
    late, soon, closed, _ = ids
    for number, offset in ((late, -2), (soon, 5), (closed, -9)):
        change(admin_client, f"{URL}/{number}", reinspection_date=day(offset))
    change(admin_client, f"{URL}/{closed}", status="resolved", final_resolution="Cleared")
    queue = ok(admin_client.get(f"{URL}/reinspections/queue"))
    assert [(q["id"], q["is_overdue"]) for q in queue] == [(late, True), (soon, False)]


def test_the_case_list_counts_every_case_whatever_the_filter(admin_client, anon_client):
    first, second = (file_complaint(anon_client, complainant_name=name) for name in ("Pat Payer", "Sam Neighbor"))
    change(admin_client, f"{URL}/{first['id']}", status="resolved", final_resolution="Cleared")
    sql("UPDATE complaints SET status = 'notice_of_violation', nov_compliance_deadline = '2020-01-01' WHERE id = %s", second["id"])
    found = ok(admin_client.get(URL, params={"q": "pat payer"}))
    assert [i["id"] for i in found["items"]] == [first["id"]]
    assert found["stats"] == {"total": 2, "open_count": 1, "overdue_nov_count": 1, "avg_resolution_days": 0.0}
    assert [i["id"] for i in ok(admin_client.get(URL, params={"status": "notice_of_violation"}))["items"]] == [second["id"]]


def test_a_case_is_found_by_its_number_in_any_case(anon_client):
    made = file_complaint(anon_client)
    shown = ok(anon_client.get(f"{URL}/public-lookup", params={"number": f" {made['complaint_number'].lower()} "}))
    assert shown["id"] == made["id"]
    assert anon_client.get(f"{URL}/public-lookup", params={"number": "CMP-0"}).status_code == 404


def test_settings_are_kept_within_bounds(admin_client):
    saved = ok(admin_client.put(f"{URL}/settings", json={"max_compliance_days": 9999, "ordinance_presets": [" Signs ", " "]}))
    assert (saved["max_compliance_days"], saved["ordinance_presets"]) == (3650, ["Signs"])
    assert len(ok(admin_client.put(f"{URL}/settings", json={"ordinance_presets": []}))["ordinance_presets"]) == 5


@pytest.mark.parametrize("status", ["resolved", "dismissed"])
@pytest.mark.parametrize("sent", [{}, {"final_resolution": "  "}])
def test_a_case_is_not_closed_without_saying_how_it_ended(admin_client, case, status, sent):
    refused = admin_client.patch(case, json={"status": status, **sent})
    assert refused.status_code == 400
    [problem] = refused.json()["detail"]
    assert problem["loc"][-1] == "final_resolution"
    assert problem["msg"] == f"Say in Final Resolution how the case ended before marking it {in_sentence('complaint_status', status)}"
    after = ok(admin_client.get(case))
    assert (after["status"], after["resolved_at"]) == ("submitted", "")


def test_the_resolution_of_a_closed_case_is_not_removed(admin_client, case):
    change(admin_client, case, status="resolved", final_resolution="Mowed")
    assert admin_client.patch(case, json={"final_resolution": ""}).status_code == 400
    assert ok(admin_client.get(case))["final_resolution"] == "Mowed"


def test_a_case_closed_with_no_resolution_can_still_be_edited(admin_client, case):
    number = int(case.rsplit("/", 1)[1])
    sql("UPDATE complaints SET status = 'resolved' WHERE id = %s", number)
    assert change(admin_client, case, internal_notes="Filed away")["internal_notes"] == "Filed away"
    assert admin_client.patch(case, json={"status": "dismissed"}).status_code == 400


@pytest.mark.parametrize(("stage", "after"), [("intake", "formal_nov"), ("closed", "formal_nov"), ("citation", "citation")])
def test_a_notice_of_violation_never_moves_a_case_back(stage, after):
    from app.modules.complaints.case_status import _stage_after

    assert _stage_after("notice_of_violation", stage) == after


@pytest.mark.parametrize("status", ["resolved", "dismissed"])
@pytest.mark.parametrize("visit", [{"outcome": "non_compliant"}, {"outcome": "in_compliance", "resolve_if_compliant": True}])
def test_the_result_of_a_visit_leaves_a_closed_case_as_it_ended(admin_client, case, status, visit):
    closed = close(admin_client, case, status)
    after = ok(admin_client.post(f"{case}/reinspections", json=visit), 201)
    assert [r["outcome"] for r in after["reinspections"]] == [visit["outcome"]]
    kept = ("status", "enforcement_stage", "final_resolution", "resolved_at")
    assert [after[k] for k in kept] == [closed[k] for k in kept]
    assert after["enforcement_stage"] == "closed"


@pytest.mark.parametrize("outcome", ["scheduled", "extended"])
def test_no_visit_is_planned_and_no_deadline_moved_on_a_closed_case(admin_client, case, outcome):
    close(admin_client, case)
    refused = admin_client.post(f"{case}/reinspections", json={"outcome": outcome, "inspect_date": day(5)})
    assert refused.status_code == 409 and "This case is closed. Reopen it" in refused.text
    assert ok(admin_client.get(case))["reinspections"] == []


@pytest.mark.parametrize("before", ["investigating", "notice_of_violation"])
def test_a_case_closes_the_same_way_from_the_form_and_from_a_reinspection(admin_client, before):
    ended = []
    for route in ("form", "visit"):
        case = f"{URL}/{file_complaint(admin_client)['id']}"
        change(admin_client, case, status=before)
        if route == "form":
            change(admin_client, case, status="resolved", final_resolution="Fixed")
        else:
            change(admin_client, case, final_resolution="Fixed")
            ok(admin_client.post(f"{case}/reinspections", json={"outcome": "in_compliance", "resolve_if_compliant": True}), 201)
        ended.append(sql("SELECT status, enforcement_stage, final_resolution, resolved_at IS NOT NULL FROM complaints WHERE id = %s", case.split("/")[-1]))
    assert ended == [("resolved", "closed", "Fixed", True)] * 2


def test_the_stage_never_says_something_else_than_the_status(admin_client, case):
    refused = "Change the status to close or reopen a case. Its stage follows"

    def refusal(**fields):
        res = admin_client.patch(case, json=fields)
        return res.status_code, res.json()["detail"][0]["msg"]

    assert refusal(enforcement_stage="closed") == (400, refused)
    assert refusal(status="resolved", final_resolution="Fixed", enforcement_stage="citation") == (400, refused)
    stage = ok(admin_client.get(case))["enforcement_stage"]
    closed = change(admin_client, case, status="resolved", final_resolution="Fixed", enforcement_stage=stage)
    assert (closed["status"], closed["enforcement_stage"]) == ("resolved", "closed")
    assert refusal(enforcement_stage="citation") == (400, refused)
    opened = change(admin_client, case, status="investigating", enforcement_stage="citation")
    assert (opened["status"], opened["enforcement_stage"], opened["resolved_at"]) == ("investigating", "citation", "")


def test_only_removing_a_fine_asks(admin_client, case):
    for fine in ("150", "150", "175"):
        ok(admin_client.patch(case, json={"citation_amount": fine}))
    asked = question(admin_client.patch(case, json={"citation_amount": "0"}))
    assert asked["title"].startswith("Remove the fine of $175.00 from complaint ")
    assert ok(admin_client.get(case))["citation_amount"] == "$175.00"
    ok(agree(admin_client, "PATCH", case, json={"citation_amount": ""}))
    ok(admin_client.patch(case, json={"citation_amount": ""}))
