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

"""An ordinance goes into the city code after it passes, where the city uses that module, and subscribers hear of it."""

import pytest

from app.modules.codification import services
from tests.support.agendas import make_agenda
from tests.support.backup import make_chapter, make_section
from tests.support.modules import leave_out, switch_off
from tests.support.payments import ok, sql, uid
from tests.support.questions import agree, question


@pytest.mark.parametrize("take_away", [switch_off, leave_out])
def test_nothing_is_adopted_into_a_city_code_that_is_off_or_gone(admin_client, monkeypatch, take_away):
    chapter = make_chapter(admin_client)
    agenda = make_agenda(admin_client, "Ordinance 5")
    url = f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}/adopt-to-code"
    body = {"chapter_id": chapter, "section_number": "1-1", "ordinance_number": "5", "body": "Dogs must be leashed."}
    ok(admin_client.patch(f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}", json={"minutes_action": "Passed"}))
    with monkeypatch.context() as patch:
        take_away(patch, "codification")
        res = admin_client.post(url, json=body)
    assert (res.status_code, res.json()["detail"]) == (404, 'Module "codification" is disabled')
    assert sql("SELECT count(*) FROM code_sections WHERE chapter_id = %s", chapter) == (0,)
    sql("UPDATE core_modules SET enabled = TRUE WHERE module_id = 'codification'")
    assert ok(agree(admin_client, "POST", url, json=body))["action"] == "created"


def ordinance(admin, **outcome):
    """An agenda with one item, its recorded outcome, and where to adopt it."""
    agenda = make_agenda(admin, "Ordinance on dogs")
    url = f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}"
    if outcome:
        ok(admin.patch(url, json=outcome))
    return f"{url}/adopt-to-code"


def body_for(chapter, number="7-1", **fields):
    return {"chapter_id": chapter, "section_number": number, "ordinance_number": "7", "body": "Leash dogs.", **fields}


def votes(*cast):
    return [{"member": f"Member {i}", "vote": vote} for i, vote in enumerate(cast)]


@pytest.mark.parametrize("outcome", [
    {},
    {"minutes_action": "Informational only"},
    {"minutes_action": "Heard"},
    {"minutes_roll_call": votes("abstain", "absent")},
])
def test_nothing_reaches_the_code_before_a_passing_vote(admin_client, outcome):
    chapter = make_chapter(admin_client)
    res = admin_client.post(ordinance(admin_client, **outcome), json=body_for(chapter))
    assert res.status_code == 409, res.text
    assert sql("SELECT count(*) FROM code_sections WHERE chapter_id = %s", chapter) == (0,)


@pytest.mark.parametrize("outcome", [
    {"minutes_action": "Passed"},
    {"minutes_action": "Motion carried"},
    {"minutes_action": "Ordinance adopted"},
    {"minutes_vote": "4-1"},
    {"minutes_roll_call": votes("aye", "aye", "nay")},
    {"minutes_action": "Second reading", "minutes_vote": "5-0"},
])
def test_a_recorded_passing_vote_lets_it_be_adopted(admin_client, outcome):
    chapter = make_chapter(admin_client)
    assert ok(agree(admin_client, "POST", ordinance(admin_client, **outcome), json=body_for(chapter)))["action"] == "created"


@pytest.mark.parametrize(("outcome", "why"), [
    ({"minutes_vote": "2-2"}, "did not pass"),
    ({"minutes_vote": "1-3"}, "did not pass"),
    ({"minutes_action": "Failed", "minutes_vote": "5-0"}, "did not pass"),
    ({}, "No passing vote is recorded"),
])
def test_the_refusal_says_what_the_minutes_lack(admin_client, outcome, why):
    res = admin_client.post(ordinance(admin_client, **outcome), json=body_for(make_chapter(admin_client)))
    assert res.status_code == 409
    assert why in res.json()["detail"]


@pytest.fixture
def notices(monkeypatch):
    sent: list[str] = []
    monkeypatch.setattr(services, "notify_topic_subscribers", lambda topic, subject, body, **kw: sent.append(subject))
    return sent


def test_subscribers_are_told_when_an_ordinance_is_adopted_into_the_code(admin_client, notices):
    chapter, number = make_chapter(admin_client), uid()
    url = ordinance(admin_client, minutes_action="Passed")
    ok(agree(admin_client, "POST", url, json=body_for(chapter, number)))
    ok(agree(admin_client, "POST", url, json=body_for(chapter, number, body="Leash and tag dogs.")))
    assert [s.split("City Code ")[1].split(":")[0] for s in notices] == ["Added", "Updated"]


def test_adopting_a_section_that_stays_hidden_tells_nobody_until_it_is_published(admin_client, notices):
    chapter, number = make_chapter(admin_client), uid()
    url = ordinance(admin_client, minutes_action="Passed")
    ok(admin_client.post(url, json=body_for(chapter, number, is_published=False)))
    assert notices == []
    ok(agree(admin_client, "POST", url, json=body_for(chapter, number, is_published=True)))
    assert ["City Code Added" in s for s in notices] == [True]


def test_adopting_cannot_repeat_a_section_number_of_another_chapter(admin_client):
    first, second, number = make_chapter(admin_client, code_prefix=f"A{uid()}"), make_chapter(admin_client), uid()
    make_section(admin_client, first, number)
    res = admin_client.post(ordinance(admin_client, minutes_action="Passed"), json=body_for(second, number))
    assert res.status_code == 409
    assert "already exists in chapter A" in res.json()["detail"]


def test_adopting_asks_when_it_replaces_text_or_shows_residents_something(admin_client, notices):
    chapter, number = make_chapter(admin_client), uid()
    url = ordinance(admin_client, minutes_action="Passed")
    title, emails = f"Adopt this into City Code § {number}?", "This emails nobody now: no one is signed up for City Code Updates, or outgoing email is off."
    replaced = "The text you entered replaces the section's text. The old text stays in its revisions."

    # Hidden and new, or with its own text again: nobody sees a difference, so nothing is asked.
    ok(admin_client.post(url, json=body_for(chapter, number, is_published=False)))
    ok(admin_client.post(url, json=body_for(chapter, number)))
    asked = question(admin_client.post(url, json=body_for(chapter, number, body="Leash and tag dogs.")))
    assert (asked["title"], asked["because"]) == (title, [replaced])
    ok(agree(admin_client, "POST", url, json=body_for(chapter, number, body="Leash and tag dogs.")))

    shown = body_for(chapter, number, body="Leash dogs.", is_published=True)
    seen = "The section is public, so residents see this at once."
    assert question(admin_client.post(url, json=shown))["because"] == [replaced, seen, emails]
    assert sql("SELECT body, is_published FROM code_sections WHERE section_number = %s", number) == ("Leash and tag dogs.", False)
    assert question(admin_client.post(url, json=body_for(chapter, number + "a")))["because"] == [
        "The new section is public, so residents see this at once.", emails]
    assert notices == []
