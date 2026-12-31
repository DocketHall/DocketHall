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

"""What an applicant asks for is a request: on a working day, and waiting until staff name an inspector."""

import pytest

from tests.support.clock import set_clock
from tests.support.payments import make_permit, ok, sql
from tests.support.permits import catch_mail, pdf_text, permit_with_status
from tests.support.questions import agree

# Wednesday the 11th of March 2026 in the city.
WEDNESDAY = "2026-03-11T18:00:00+00:00"


@pytest.fixture()
def sent(monkeypatch):
    """The emails to applicants about their inspections."""
    mails = []
    monkeypatch.setattr("app.modules.permits.inspections.visits.send_direct_email", lambda to, subject, body, **_: mails.append(body) or 1)
    return mails


@pytest.fixture()
def permit(admin_client, applicant_client, monkeypatch):
    made = permit_with_status(admin_client, applicant_client, "issued")
    sql("UPDATE users SET email_verified = TRUE")
    sql("INSERT INTO site_settings (id) VALUES (1) ON CONFLICT DO NOTHING")
    set_clock(monkeypatch, WEDNESDAY)
    return made


def ask(client, permit, day="", **more):
    body = {"inspection_type": "Framing", "scheduled_date": day, **more}
    return client.post(f"/api/permits/{permit['id']}/inspections", json=body)


def requests(client):
    return [i for i in ok(client.get("/api/notifications/pending"))["items"] if i["key"].startswith("permit-inspection-")]


@pytest.mark.parametrize("day", ["2026-03-11", "2026-03-13", "2026-03-16", ""])
def test_an_applicant_may_ask_for_a_working_day_or_leave_it_to_staff(applicant_client, permit, day):
    ok(ask(applicant_client, permit, day), 201)


@pytest.mark.parametrize(("day", "why"), [
    ("2026-03-14", "weekends or federal holidays"),
    ("2026-03-15", "weekends or federal holidays"),
    ("2026-05-25", "weekends or federal holidays"),
    ("2026-03-10", "from today to 11 Mar 2027"),
    ("next week", "YYYY-MM-DD"),
])
def test_a_day_nobody_inspects_is_refused(applicant_client, permit, day, why):
    refused = ask(applicant_client, permit, day)
    assert (refused.status_code, why in refused.json()["detail"]) == (400, True), refused.text
    assert sql("SELECT count(*) FROM permit_inspections")[0] == 0


@pytest.mark.parametrize("day", ["2026-03-14", "2026-05-25"])
def test_staff_may_book_and_move_a_visit_to_a_saturday_or_holiday(admin_client, permit, day):
    ok(ask(admin_client, permit, day), 201)
    made = ok(ask(admin_client, permit, "2026-03-13"), 201)["inspections"][-1]
    moved = ok(admin_client.patch(f"/api/permits/{permit['id']}/inspections/{made['id']}", json={"scheduled_date": day}))
    assert [i["scheduled_date"] for i in moved["inspections"]] == [day, day]


@pytest.mark.parametrize(("day", "status"), [("2026-03-10", 400), ("2026-03-11", 201)])
def test_staff_do_not_set_a_visit_for_a_day_that_has_passed(admin_client, permit, day, status):
    assert ask(admin_client, permit, day).status_code == status


def test_staff_record_a_visit_that_was_made(admin_client, permit):
    ok(ask(admin_client, permit, "2026-03-02", result="passed"), 201)


@pytest.mark.parametrize(("change", "status"), [
    ({"scheduled_date": "2026-03-10"}, 400), ({"scheduled_date": "2026-03-11"}, 200),
    ({"scheduled_date": "2026-03-10", "result": "passed"}, 200), ({"notes": "Gate code 12"}, 200)])
def test_a_visit_is_not_moved_to_a_day_that_has_passed(admin_client, permit, change, status):
    made = ok(ask(admin_client, permit, "2026-03-12"), 201)["inspections"][-1]
    res = agree(admin_client, "PATCH", f"/api/permits/{permit['id']}/inspections/{made['id']}", json=change)
    assert res.status_code == status, res.text


def test_a_visit_already_past_is_saved_with_its_date_unchanged(admin_client, permit):
    made = ok(ask(admin_client, permit, "2026-03-12"), 201)["inspections"][-1]
    sql("UPDATE permit_inspections SET scheduled_date = '2026-03-02'")
    ok(admin_client.patch(f"/api/permits/{permit['id']}/inspections/{made['id']}",
                          json={"scheduled_date": "2026-03-02", "notes": "No one home"}))


@pytest.mark.parametrize("key", ["public_hearing_date", "planning_commission_date", "council_hearing_date"])
def test_a_hearing_is_not_set_for_a_day_that_has_passed(admin_client, permit, key):
    url = f"/api/permits/{permit['id']}"
    refused = admin_client.patch(url, json={"planning_data": {key: "2026-03-10"}})
    assert (refused.status_code, "has passed" in refused.text) == (400, True), refused.text
    ok(admin_client.patch(url, json={"planning_data": {key: "2026-03-11"}}))


def test_a_hearing_already_past_stays_on_file_and_gets_no_letters(admin_client, permit, monkeypatch):
    url = f"/api/permits/{permit['id']}"
    data = {"public_hearing_date": "2026-03-12", "hearing_time": "18:30", "hearing_place": "Town Hall",
            "hearing_comments_to": "clerk@example.com", "abutting_owners": [{"name": "Alex"}]}
    ok(admin_client.patch(url, json={"planning_data": data}))
    assert admin_client.get(f"{url}/neighbor-notices-pdf").status_code == 200
    set_clock(monkeypatch, "2026-03-12T18:00:00+00:00")  # the day of the hearing
    assert admin_client.get(f"{url}/neighbor-notices-pdf").status_code == 200
    set_clock(monkeypatch, "2026-03-13T18:00:00+00:00")
    ok(admin_client.patch(url, json={"planning_data": {**data, "zoning_district": "R1"}}))
    refused = admin_client.get(f"{url}/neighbor-notices-pdf")
    assert (refused.status_code, "has passed" in refused.text) == (400, True), refused.text


@pytest.mark.parametrize("result", ["failed", "partial", "passed"])
def test_the_email_after_a_visit_that_did_not_pass_lists_the_corrections(admin_client, permit, sent, result):
    checklist = [{"item": "Footing depth", "status": "fail", "note": "12 inches short"}, {"item": "Rebar", "status": "fail", "note": ""},
                 {"item": "Forms", "status": "pass", "note": "Good"}]
    made = ok(ask(admin_client, permit, "2026-03-11"), 201)["inspections"][-1]
    sent.clear()
    ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}/inspections/{made['id']}",
             json={"result": result, "checklist": checklist, "notes": "Call when dug."}))
    past = {"inspection_type": "Framing", "scheduled_date": "2026-03-11", "result": result, "checklist": checklist, "notes": "Call when dug."}
    ok(agree(admin_client, "POST", f"/api/permits/{permit['id']}/inspections", json=past), 201)
    wanted = "Corrections needed:\n- Footing depth: 12 inches short\n- Rebar\nCall when dug."
    assert len(sent) == 2 and all((wanted in body) == (result != "passed") and "Forms" not in body for body in sent)


def test_the_applicants_own_words_are_not_sent_back_as_corrections(admin_client, applicant_client, permit, sent):
    asked = ok(ask(applicant_client, permit, "", notes="Gate is locked"), 201)["inspections"][-1]
    url = f"/api/permits/{permit['id']}/inspections/{asked['id']}"
    refused = admin_client.patch(url, json={"result": "failed"})
    assert refused.status_code == 400 and "what must be corrected" in refused.text  # their note is not a reason
    ok(admin_client.patch(url, json={"result": "failed", "checklist": [{"item": "Ties", "status": "fail", "note": ""}]}))
    assert "Corrections needed:\n- Ties\n\n" in sent[-1] and "Gate is locked" not in sent[-1]


def test_the_printed_permit_calls_a_request_a_request(admin_client, applicant_client, permit):
    ok(ask(applicant_client, permit, "2026-03-16"), 201)

    def printed():
        return pdf_text(admin_client.get(f"/api/permits/{permit['id']}/pdf").content)

    assert "requested,notconfirmed" in printed()
    sql("UPDATE permit_inspections SET awaiting_confirmation = FALSE")
    assert "requested,notconfirmed" not in printed() and "scheduled" in printed()


def test_a_request_waits_in_action_items_until_it_has_an_inspector(admin_client, applicant_client, permit, sent):
    asked = ok(ask(applicant_client, permit, "2026-03-16"), 201)
    number = asked["inspections"][-1]["id"]
    assert sql("SELECT action FROM permit_activity_log ORDER BY id DESC LIMIT 1")[0] == "Inspection Requested"
    [item] = requests(admin_client)
    assert (item["key"], item["badge"], item["route"]) == (
        f"permit-inspection-{number}", "Inspection Request", f"#permits-review/{permit['id']}")
    assert item["detail"] == "Framing for 16 Mar 2026 — not confirmed yet."
    assert requests(applicant_client) == []

    url = f"/api/permits/{permit['id']}/inspections/{number}"
    sent.clear()
    ok(admin_client.patch(url, json={"inspector": "Lee"}))
    assert (len(requests(admin_client)), sent) == (1, [])  # naming an inspector confirms nothing
    ok(admin_client.patch(url, json={"accept_request": True}))
    assert requests(admin_client) == []
    assert len(sent) == 1 and "is confirmed for 16 Mar 2026" in sent[0]
    # Another inspector, or a note, changes nothing the applicant is waiting for.
    sent.clear()
    ok(admin_client.patch(url, json={"inspector": "Sam", "notes": "Ladder"}))
    assert sent == []


def test_a_request_with_no_date_says_so_and_goes_with_inspections(admin_client, applicant_client, permit):
    ok(ask(applicant_client, permit), 201)
    assert [i["detail"] for i in requests(admin_client)] == ["Framing — not confirmed yet."]
    sql("UPDATE core_modules SET features = COALESCE(features, '{}'::jsonb) || '{\"inspections\": false}'::jsonb "
        "WHERE module_id = 'permits'")
    assert requests(admin_client) == []


@pytest.mark.parametrize("change", [{"result": "passed"}, {"inspector": "Lee"}])
def test_what_is_done_or_given_to_someone_waits_for_nobody(admin_client, permit, change):
    ok(ask(admin_client, permit, **change), 201)
    assert requests(admin_client) == []


def test_a_visit_has_no_result_before_its_day(admin_client, permit):
    made = ok(ask(admin_client, permit, "2026-03-12"), 201)["inspections"][-1]
    refused = admin_client.patch(f"/api/permits/{permit['id']}/inspections/{made['id']}", json={"result": "passed"})
    assert (refused.status_code, "cannot have a result yet" in refused.text) == (400, True), refused.text
    assert ask(admin_client, permit, "2026-03-12", result="failed").status_code == 400


def test_naming_an_inspector_with_a_result_sends_one_email(admin_client, applicant_client, permit, sent):
    number = ok(ask(applicant_client, permit), 201)["inspections"][-1]["id"]
    sent.clear()
    ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}/inspections/{number}", json={"inspector": "Lee", "result": "passed"}))
    [body] = sent
    assert "passed" in body


def test_a_change_touches_only_the_inspection_it_names_on_its_own_permit(admin_client, applicant_client, permit):
    first = ok(ask(admin_client, permit), 201)["inspections"][-1]["id"]
    second = ok(ask(admin_client, permit), 201)["inspections"][-1]["id"]
    other = permit_with_status(admin_client, applicant_client, "issued")

    wrong = admin_client.patch(f"/api/permits/{other['id']}/inspections/{first}", json={"inspector": "Lee"})
    assert wrong.status_code == 404, wrong.text
    # Nothing of another permit's inspection is read either: confirming one with no date would otherwise be a 400.
    unread = admin_client.patch(f"/api/permits/{other['id']}/inspections/{first}", json={"accept_request": True})
    assert unread.status_code == 404, unread.text
    ok(admin_client.patch(f"/api/permits/{permit['id']}/inspections/{second}", json={"inspector": "Sam"}))

    assert sql("SELECT inspector FROM permit_inspections WHERE id = %s", first)[0] == ""
    assert sql("SELECT inspector FROM permit_inspections WHERE id = %s", second)[0] == "Sam"


def test_the_email_after_a_visit_is_made_gives_no_date_to_come(admin_client, permit, sent):
    made = ok(ask(admin_client, permit, "2026-03-11"), 201)["inspections"][-1]
    sent.clear()
    ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}/inspections/{made['id']}", json={"result": "passed"}))
    assert " passed.\n\nYou do not need to do anything more" in sent[-1]


def test_a_visit_cannot_be_confirmed_until_it_has_a_date(admin_client, applicant_client, permit):
    made = ok(ask(applicant_client, permit), 201)["inspections"][-1]
    res = admin_client.patch(f"/api/permits/{permit['id']}/inspections/{made['id']}", json={"accept_request": True})
    assert (res.status_code, res.json()["detail"]) == (400, "Choose the date of the visit before you confirm it.")


def test_a_change_to_an_unconfirmed_visit_says_staff_have_not_confirmed_it():
    from app.modules.permits.inspections.visits import _change_notice

    before = {"result": "scheduled", "scheduled_date": "2026-03-13", "requested_window": ""}
    after = {**before, "scheduled_date": "2026-03-16", "inspection_type": "Framing", "awaiting_confirmation": True}
    notice = _change_notice({"permit_number": "P-1", "property_address": "1 Elm St"}, before, after, confirmed=False)
    assert notice.endswith("is now asked for 16 Mar 2026. City staff have not confirmed it yet. We will email you when they do.")


def test_my_account_calls_an_unconfirmed_visit_requested(api_app, admin_client, applicant_client, permit):
    from app.db import pool
    from app.registry.module_parts import AccountPage
    from app.modules.permits.pages import account_inspections

    for kind, result, awaiting in (("Asked", "scheduled", True), ("Seen", "failed", True), ("Set", "scheduled", False)):
        sql("INSERT INTO permit_inspections (permit_id, inspection_type, result, awaiting_confirmation) VALUES (%s, %s, %s, %s)",
            permit["id"], kind, result, awaiting)
    owner = sql("SELECT applicant_user_id FROM permits WHERE id = %s", permit["id"])[0]
    with pool.connection() as conn:
        found = account_inspections(AccountPage(conn=conn, user={"id": owner}, email="", limit=10, offset=0))
    assert {i["inspection_type"]: i["status"] for i in found} == {"Asked": "requested", "Seen": "failed", "Set": "planned"}


def test_my_account_lists_only_the_persons_own_permits_and_visits(admin_client, applicant_client, permit):
    from app.db import pool
    from app.registry.module_parts import AccountPage
    from app.modules.permits.pages import account_inspections, account_permits

    other = make_permit(admin_client, admin_client)
    for one in (permit, other):
        sql("INSERT INTO permit_inspections (permit_id, inspection_type) VALUES (%s, 'Framing')", one["id"])
    owner = sql("SELECT applicant_user_id FROM permits WHERE id = %s", permit["id"])[0]
    with pool.connection() as conn:
        page = AccountPage(conn=conn, user={"id": owner}, email="", limit=100, offset=0)
        permits, visits = account_permits(page), account_inspections(page)
    assert permit["id"] in {p["id"] for p in permits} and other["id"] not in {p["id"] for p in permits}
    assert permit["id"] in {v["permit_id"] for v in visits} and other["id"] not in {v["permit_id"] for v in visits}


def test_upcoming_inspections_are_those_still_to_come(api_app, monkeypatch):
    from app.modules.permits.pages import inspection_totals

    set_clock(monkeypatch, WEDNESDAY)
    visits = [("scheduled", "2026-03-11"), ("requested", ""), ("passed", "2026-03-20"), ("scheduled", "2026-03-10")]
    totals = inspection_totals([{"status": status, "scheduled_date": day} for status, day in visits])
    assert totals == {"upcoming_inspections": 2}


@pytest.mark.parametrize(("name", "title"), [
    ("Certificate of Occupancy", "Certificate of Occupancy &amp; Completion"),
    ("Certificate of Completion", "Certificate of Completion"),
])
def test_only_an_occupancy_certificate_also_says_completion(api_app, name, title):
    from collections import defaultdict

    from app.db import pool
    from app.modules.permits.inspections.certificates import _certificate_html

    permit = defaultdict(str, certificate_name=name, inspections=[])
    with pool.connection() as conn:
        assert f"<h1>{title}</h1>" in _certificate_html(conn, permit, passed=True)


def final(client, permit, kind="Final Inspection"):
    return client.post(f"/api/permits/{permit['id']}/inspections", json={"inspection_type": kind, "scheduled_date": ""})


def test_an_applicant_asks_for_a_final_inspection_once(admin_client, applicant_client, permit):
    ok(final(applicant_client, permit), 201)
    again = final(applicant_client, permit, "final inspection")
    assert (again.status_code, "is already waiting" in again.json()["detail"]) == (409, True), again.text
    assert sql("SELECT count(*) FROM permit_inspections")[0] == 1
    ok(final(applicant_client, permit, "Electrical Final"), 201)  # another kind of final
    ok(final(admin_client, permit), 201)  # staff decide for themselves


@pytest.mark.parametrize(("result", "status"), [("passed", 409), ("failed", 201), ("partial", 201), ("cancelled", 201)])
def test_a_final_inspection_is_asked_again_unless_it_passed(admin_client, applicant_client, permit, result, status):
    made = ok(final(applicant_client, permit), 201)["inspections"][-1]
    ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}/inspections/{made['id']}", json={"result": result, "notes": "Seen"}))
    again = final(applicant_client, permit)
    assert again.status_code == status, again.text
    if status == 409:
        assert "has already passed" in again.json()["detail"]


def test_a_final_inspection_of_another_permit_does_not_hold_this_one(admin_client, applicant_client, permit):
    other = permit_with_status(admin_client, applicant_client, "issued")
    ok(final(applicant_client, other), 201)
    ok(final(applicant_client, permit), 201)


def test_other_inspections_may_be_asked_for_more_than_once(applicant_client, permit):
    ok(final(applicant_client, permit, "Framing"), 201)
    ok(final(applicant_client, permit, "Framing"), 201)


def test_a_failed_visit_gives_a_reason_and_the_next_step(admin_client, permit, sent):
    ok(ask(admin_client, permit, "2026-03-11", result="failed", notes="Footing too shallow."), 201)
    body = sent[-1]
    assert "Corrections needed:\nFooting too shallow." in body
    assert "What to do next: make the corrections, then ask for a new inspection of this permit under My Permits." in body


def test_a_reason_added_to_the_applicants_note_is_sent_without_the_note(admin_client, applicant_client, permit, sent):
    asked = ok(ask(applicant_client, permit, "", notes="Gate is locked"), 201)["inspections"][-1]
    ok(admin_client.patch(f"/api/permits/{permit['id']}/inspections/{asked['id']}",
                          json={"result": "failed", "checklist": [], "notes": "Too shallow.\nFrom the applicant: Gate is locked"}))
    assert "Corrections needed:\nToo shallow.\n\n" in sent[-1] and "Gate is locked" not in sent[-1]


@pytest.mark.parametrize(("result", "awaiting", "day", "state", "words"), [
    ("scheduled", True, "2026-03-16", "requested", "requested, not confirmed"),
    ("scheduled", True, "", "requested", "requested, not confirmed"),
    ("scheduled", False, "", "planned", "planned, no date yet"),
    ("scheduled", False, "2026-03-16", "scheduled", "scheduled"),
    ("passed", True, "", "passed", "passed"),
    ("partial", False, "", "partial", "passed in part"),
])
def test_the_state_of_a_visit_in_words(result, awaiting, day, state, words):
    from app.modules.permits.inspections.visit_rules import state_words, visit_state

    visit = {"result": result, "awaiting_confirmation": awaiting, "scheduled_date": day}
    assert (visit_state(visit), state_words(visit)) == (state, words)


def test_moving_an_unconfirmed_request_says_the_same_in_the_subject_the_body_and_to_staff(
    admin_client, applicant_client, permit, monkeypatch
):
    number = ok(ask(applicant_client, permit, "2026-03-16"), 201)["inspections"][-1]["id"]
    sent = catch_mail(monkeypatch)
    ok(admin_client.patch(f"/api/permits/{permit['id']}/inspections/{number}", json={"scheduled_date": "2026-03-17"}))
    (staff,) = [m for m in sent if m[0] == "permits_activity"]
    (holder,) = [m for m in sent if m[0] != "permits_activity"]
    assert "Inspection Updated (Requested)" in holder[1] and "City staff have not confirmed it yet" in holder[2]
    assert "Inspection Updated (Requested)" in staff[1] and "Framing: requested, not confirmed" in staff[2]


@pytest.mark.parametrize(("result", "told"), [("scheduled", True), ("cancelled", False), ("passed", False)])
def test_taking_a_visit_that_is_still_to_come_off_the_permit_tells_the_applicant(admin_client, permit, monkeypatch, result, told):
    number = ok(ask(admin_client, permit, "2026-03-11"), 201)["inspections"][-1]["id"]
    sql("UPDATE permit_inspections SET result = %s WHERE id = %s", result, number)
    sent = catch_mail(monkeypatch)
    ok(agree(admin_client, "DELETE", f"/api/permits/{permit['id']}/inspections/{number}"))
    holder = [m for m in sent if m[0] != "permits_activity"]
    assert len(holder) == int(told)
    if told:
        assert "Inspection Cancelled" in holder[0][1] and "Inspection 'Framing'" in holder[0][2] and "ask for a new inspection" in holder[0][2]


@pytest.mark.parametrize(("day", "status"), [("2027-03-11", 201), ("2027-03-12", 400), ("2030-03-11", 400)])
def test_a_visit_is_asked_for_or_set_within_a_year(admin_client, applicant_client, permit, day, status):
    for client in (admin_client, applicant_client):
        res = ask(client, permit, day)
        assert res.status_code == status, res.text
        assert status == 201 or "from today to 11 Mar 2027" in res.json()["detail"]


def test_a_visit_is_named_once(admin_client, permit):
    for kind, name in (("Final Inspection", "the Final Inspection"), ("Framing", "the Framing inspection")):
        ok(ask(admin_client, permit, inspection_type=kind), 201)
        visit, = sql("SELECT max(id) FROM permit_inspections WHERE permit_id = %s", permit["id"])
        asked = admin_client.patch(f"/api/permits/{permit['id']}/inspections/{visit}", json={"result": "cancelled"})
        assert asked.json()["detail"].startswith(f"Cancel {name} for permit")
