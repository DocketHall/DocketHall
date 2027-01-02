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

"""What an ordinance still needs, whether its hearing was announced in time, and the text of its newspaper notices."""
from datetime import date

import pytest

from app.modules.agendas.ordinance_steps import hearing_notice_problem, problems, steps
from tests.support.agendas import make_agenda
from tests.support.backup import make_chapter
from tests.support.days import day
from tests.support.payments import ok, sql
from tests.support.questions import agree

URL = "/api/agendas/ordinances"
JUNE_20 = date(2026, 6, 20)


def add(client, number="2026-04", **fields):
    return ok(client.post(URL, json={"number": number, "title": "Bare ground standards", **fields}), 201)


def refused(res, field, words):
    assert res.status_code == 400, res.text
    assert words in str(res.json()["detail"]) and field in str(res.json()["detail"])


def labels(ordinance, done=False):
    return [step["label"] for step in ordinance["steps"] if bool(step["done_on"]) == done]


@pytest.mark.parametrize(("notice", "today", "words"), [
    (date(2026, 6, 10), date(2026, 6, 15), ""),
    (date(2026, 6, 11), date(2026, 6, 15), "9 days before the hearing on"),
    (date(2026, 6, 19), date(2026, 6, 19), "1 day before the hearing on"),
    (date(2026, 6, 20), date(2026, 6, 20), "too late for the hearing"),
    (None, date(2026, 6, 10), ""),
    (None, date(2026, 6, 11), "No hearing notice is recorded"),
])
def test_a_hearing_needs_its_notice_ten_days_before(notice, today, words):
    found = hearing_notice_problem(JUNE_20, notice, 10, today)
    assert words in found and bool(found) == bool(words)


def test_a_city_without_such_a_notice_is_not_asked_for_one():
    assert hearing_notice_problem(JUNE_20, None, 0, JUNE_20) == ""
    assert hearing_notice_problem(None, None, 10, JUNE_20) == ""


def test_the_steps_follow_how_it_is_published_and_what_is_done(admin_client):
    plain = add(admin_client)
    assert labels(plain) == ["Adopt the ordinance", "Publish the ordinance", "File the proof of publication"]
    full = add(admin_client, "2026-05", publish_as="summary", code_section="302.055", first_reading_on="2026-05-12", hearing_on="2026-06-20",
               hearing_notice_on="2026-06-03", adopted_on="2026-06-20")
    assert labels(full, done=True) == ["First reading", "Publish the hearing notice", "Hold the public hearing", "Adopt the ordinance"]
    assert labels(full) == [
        "File the proof of the hearing notice", "Approve publishing a summary", "Publish the summary", "File the proof of publication",
        "Update the city code",
    ]


def test_a_notice_that_is_overdue_is_late_and_a_hearing_to_come_is_not_held():
    o = dict.fromkeys(("first_reading_on", "hearing_notice_on", "hearing_proof_on", "adopted_on", "summary_approved_on", "published_on",
                       "publication_proof_on", "code_updated_on")) | {"hearing_on": JUNE_20, "publish_as": "full", "code_section": ""}
    notice, _, hearing = steps(o, 10, date(2026, 6, 11))[:3]
    assert (notice["due_on"], notice["late"]) == ("2026-06-10", True)
    assert (hearing["done_on"], hearing["late"]) == ("", False)
    assert steps(o, 10, date(2026, 6, 10))[0]["late"] is False


def test_an_adoption_date_that_the_minutes_contradict_is_pointed_out(admin_client):
    meeting = make_agenda(admin_client, "Bare ground", "Paving", meeting_date="2026-06-20")
    item = f"/api/agendas/{meeting['id']}/items/{meeting['items'][0]['id']}"
    ok(admin_client.patch(item, json={"ordinance_number": " 2026-04 ", "minutes_action": "Approved", "minutes_vote": "4-1"}))
    other = add(admin_client, "2026-05", adopted_on="2026-05-20")
    ordinance = add(admin_client, adopted_on="2026-05-20")
    assert [(m["agenda_id"], m["minutes_vote"]) for m in ordinance["meetings"]] == [(meeting["id"], "4-1")]
    assert ordinance["problems"] == ["It is entered as adopted on 20 May 2026, but the minutes record the passing vote on 20 Jun 2026."]
    assert (other["problems"], other["meetings"]) == ([], [])
    fixed = ok(admin_client.patch(f"{URL}/{ordinance['id']}", json={"adopted_on": "2026-06-20"}))
    assert fixed["problems"] == []
    unset = ok(admin_client.patch(f"{URL}/{ordinance['id']}", json={"adopted_on": ""}))
    assert unset["problems"] == ["The minutes record a passing vote on 20 Jun 2026. Enter the day it was adopted."]


def test_a_vote_that_failed_or_only_passed_a_reading_is_no_adoption(admin_client):
    meeting = make_agenda(admin_client, "Bare ground", meeting_date="2026-06-20")
    item = f"/api/agendas/{meeting['id']}/items/{meeting['items'][0]['id']}"
    ok(admin_client.patch(item, json={"ordinance_number": "2026-04", "minutes_action": "Failed", "minutes_vote": "1-4"}))
    ordinance = add(admin_client)
    assert ordinance["problems"] == []
    ok(admin_client.patch(item, json={"minutes_action": "Passed", "minutes_vote": "4-1"}))
    assert ok(admin_client.patch(f"{URL}/{ordinance['id']}", json={"first_reading_on": "2026-06-20"}))["problems"] == []


ADOPTED = dict.fromkeys(("first_reading_on", "hearing_on", "hearing_notice_on", "hearing_proof_on", "summary_approved_on", "published_on",
                         "publication_proof_on", "code_updated_on", "effective_on")) | {
    "adopted_on": JUNE_20, "publish_as": "full", "code_section": "302.055", "outcome": ""}


def test_the_city_code_is_due_some_days_after_the_adoption():
    def code(today, days, **fields):
        return steps(ADOPTED | fields, 10, today, days)[-1]

    assert (code(date(2026, 7, 10), 20)["due_on"], code(date(2026, 7, 10), 20)["late"]) == ("2026-07-10", False)
    assert code(date(2026, 7, 11), 20)["late"] and not code(date(2026, 7, 11), 20, code_updated_on=date(2026, 7, 1))["late"]
    assert code(date(2027, 7, 11), 0)["due_on"] == "" and code(date(2026, 7, 11), 20, adopted_on=None)["due_on"] == ""


def test_an_ordinance_takes_effect_on_its_day_and_must_be_published_by_then():
    july = ADOPTED | {"effective_on": date(2026, 7, 1)}

    def effect(today):
        return next(step for step in steps(july, 10, today) if step["label"] == "Take effect")

    assert (effect(date(2026, 6, 30))["done_on"], effect(date(2026, 6, 30))["due_on"]) == ("", "2026-07-01")
    assert effect(date(2026, 7, 1))["done_on"] == "2026-07-01"
    assert "Take effect" not in [step["label"] for step in steps(ADOPTED, 10, JUNE_20)]

    def said(today, **fields):
        return problems(july | fields, [], 10, today)

    assert said(date(2026, 6, 30)) == [] and said(date(2026, 7, 1), published_on=date(2026, 7, 1)) == []
    assert said(date(2026, 7, 1)) == ["It was to take effect on 1 Jul 2026, but no publication is recorded."]
    assert said(date(2026, 7, 9), published_on=date(2026, 7, 2)) == [
        "It was published on 2 Jul 2026, after the day it was to take effect, 1 Jul 2026."]
    assert said(date(2026, 7, 9), adopted_on=None) == []


def test_the_days_for_the_city_code_are_a_setting(admin_client):
    ordinance = add(admin_client, adopted_on="2026-06-20", code_section="302.055", effective_on="2026-07-01")
    assert ordinance["effective_on"] == "2026-07-01" and ordinance["steps"][-1]["due_on"] == ""
    ok(admin_client.put("/api/agendas/preferences", json={"code_update_days": 20}))
    assert ok(admin_client.get(URL))[0]["steps"][-1]["due_on"] == "2026-07-10"
    refused(admin_client.patch(f"{URL}/{ordinance['id']}", json={"effective_on": "2026-06-19"}), "effective_on", "after it is adopted")


def test_nothing_is_asked_of_an_ordinance_that_was_withdrawn():
    o = {"outcome": "withdrawn", "first_reading_on": None, "hearing_on": JUNE_20, "hearing_notice_on": None, "adopted_on": None}
    assert problems(o, [JUNE_20], 10, JUNE_20) == []
    assert len(problems(o | {"outcome": ""}, [JUNE_20], 10, JUNE_20)) == 2


def test_an_agenda_says_when_a_hearing_on_it_was_not_announced_in_time(admin_client):
    meeting = make_agenda(admin_client, "Paving", "Bare ground", meeting_date=day(5))
    url = f"/api/agendas/{meeting['id']}"
    ok(admin_client.patch(f"{url}/items/{meeting['items'][1]['id']}", json={"ordinance_number": "2026-04"}))
    ordinance = add(admin_client, hearing_on=day(5))
    notes = ok(admin_client.get(f"{url}/readiness"))["notes"]
    assert len(notes) == 1 and notes[0].startswith("Item 2: No hearing notice is recorded.")
    ok(admin_client.patch(f"{URL}/{ordinance['id']}", json={"hearing_notice_on": day(-5)}))
    assert ok(admin_client.get(f"{url}/readiness"))["notes"] == []
    ok(admin_client.patch(f"{URL}/{ordinance['id']}", json={"hearing_notice_on": "", "hearing_on": day(40)}))
    assert ok(admin_client.get(f"{url}/readiness"))["notes"] == []


def test_dates_that_cannot_both_be_true_are_refused(admin_client):
    ordinance = add(admin_client, adopted_on="2026-06-20")
    url = f"{URL}/{ordinance['id']}"
    refused(admin_client.patch(url, json={"published_on": "2026-06-19"}), "published_on", "published after it is adopted")
    ok(admin_client.patch(url, json={"published_on": "2026-06-20"}))
    refused(admin_client.patch(url, json={"publication_proof_on": "2026-06-19"}), "publication_proof_on", "after the publication")
    refused(admin_client.patch(url, json={"outcome": "withdrawn"}), "outcome", "not withdrawn")
    refused(admin_client.post(URL, json={"number": "9", "title": "T", "hearing_notice_on": "2026-06-02", "hearing_proof_on": "2026-06-01"}),
            "hearing_proof_on", "after the notice")


def test_one_number_belongs_to_one_ordinance(admin_client):
    add(admin_client, "Ord-4")
    second = add(admin_client, "Ord-5")
    refused(admin_client.post(URL, json={"number": " ord-4 ", "title": "T"}), "number", "Another ordinance has the number")
    refused(admin_client.patch(f"{URL}/{second['id']}", json={"number": "ORD-4"}), "number", "Another ordinance has the number")
    assert admin_client.post(URL, json={"number": " ", "title": "T"}).status_code == 422


def test_the_list_hides_what_is_finished_until_all_are_asked_for(admin_client):
    done = {"adopted_on": "2026-06-20", "published_on": "2026-07-01", "publication_proof_on": "2026-07-09"}
    add(admin_client, "1", **done)
    add(admin_client, "2", outcome="not_adopted")
    add(admin_client, "3", **done, code_section="302.055")
    add(admin_client, "4")
    found = lambda **params: sorted(o["number"] for o in ok(admin_client.get(URL, params=params)))  # noqa: E731
    assert found() == ["3", "4"]
    assert found(show="all") == ["1", "2", "3", "4"]


def test_changes_and_deletion_reach_only_one_and_are_logged(admin_client):
    first, second = add(admin_client, "1"), add(admin_client, "2")
    ok(admin_client.patch(f"{URL}/{second['id']}", json={"notes": "Sent to the paper"}))
    assert admin_client.delete(f"{URL}/{first['id']}").status_code == 409
    ok(agree(admin_client, "DELETE", f"{URL}/{first['id']}"))
    left = ok(admin_client.get(URL))
    assert [(o["number"], o["notes"]) for o in left] == [("2", "Sent to the paper")]
    logged = sql("SELECT array_agg(action ORDER BY id) FROM core_audit_log WHERE action LIKE 'agenda.ordinance%%'")[0]
    assert logged == ["agenda.ordinance_created"] * 2 + ["agenda.ordinance_updated", "agenda.ordinance_deleted"]
    for method in ("PATCH", "DELETE"):
        assert admin_client.request(method, f"{URL}/{first['id']}", json={}).status_code == 404
    assert admin_client.get(f"{URL}/{first['id']}/notice?kind=hearing").status_code == 404


def test_only_staff_who_manage_agendas_see_them(anon_client):
    for method, url in (("GET", URL), ("POST", URL), ("PATCH", f"{URL}/1"), ("DELETE", f"{URL}/1"), ("GET", f"{URL}/1/notice?kind=hearing")):
        assert anon_client.request(method, url, json={}).status_code == 401


def test_the_notices_are_written_from_the_record(admin_client):
    ok(admin_client.put("/api/agendas/preferences", json={
        "city_name": "City of Elm", "official_newspaper": "Elm Press", "meeting_location": "1 Main St", "meeting_time": "18:45",
        "ordinance_notice_closing": "Summary complies with state law.",
    }))
    sql("UPDATE site_settings SET office_address = E'1 Main St\\nElm'")
    ordinance = add(admin_client, publish_as="summary", hearing_on="2026-06-20")
    url = f"{URL}/{ordinance['id']}"
    hearing = ok(admin_client.get(f"{url}/notice?kind=hearing"))["text"]
    assert "will hold a public hearing on 20 Jun 2026 at 6:45 PM at 1 Main St on proposed Ordinance 2026-04." in hearing
    missing = admin_client.get(f"{url}/notice?kind=adoption")
    assert missing.status_code == 400
    assert "the day it was adopted and the summary and the day the council approved publishing a summary" in missing.json()["detail"]
    ok(admin_client.patch(url, json={"adopted_on": "2026-06-20", "summary_approved_on": "2026-06-20", "summary": "It sets standards.",
                                     "published_on": "2026-07-01"}))
    text = ok(admin_client.get(f"{url}/notice?kind=adoption"))["text"]
    assert "On 20 Jun 2026, City of Elm adopted Ordinance 2026-04. It sets standards." in text
    assert "only a summary" in text and "read at 1 Main St Elm" in text
    assert text.endswith("Summary complies with state law.\n\nPublished in the Elm Press on 1 Jul 2026.")
    sql("UPDATE agenda_preferences SET official_newspaper = 'The Elm Press'")
    ok(admin_client.patch(url, json={"publish_as": "full"}))
    full = ok(admin_client.get(f"{url}/notice?kind=adoption"))["text"]
    assert "[Put the full text of the ordinance here.]" in full
    assert full.endswith("Published in The Elm Press on 1 Jul 2026.")


def test_adopting_an_item_into_the_code_completes_that_step(admin_client):
    meeting = make_agenda(admin_client, "Bare ground", meeting_date="2026-06-20")
    item = f"/api/agendas/{meeting['id']}/items/{meeting['items'][0]['id']}"
    ok(admin_client.patch(item, json={"ordinance_number": "2026-04", "minutes_action": "Passed"}))
    add(admin_client, code_section="302.055")
    add(admin_client, "2026-05", code_section="302.056")
    ok(agree(admin_client, "POST", f"{item}/adopt-to-code", json={
        "chapter_id": make_chapter(admin_client), "section_number": "302.055", "section_title": "Bare ground", "body": "Text", "ordinance_number": "2026-04"}))
    updated = {o["number"]: o["code_updated_on"] for o in ok(admin_client.get(URL))}
    assert updated == {"2026-04": day(0), "2026-05": ""}
