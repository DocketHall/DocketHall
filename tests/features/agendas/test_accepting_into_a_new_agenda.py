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
"""A council member's proposal can be accepted into an agenda that is made for it."""

import pytest

from app.modules.agendas import submission_rules
from tests.support.agendas import get_agenda, make_agenda
from tests.support.complaints import staff
from tests.support.days import day
from tests.support.payments import ok, sql
from tests.support.questions import agree
from tests.support.website import read_stored, stored

URL = "/api/agendas/council/submissions"
PROPOSAL = {"title": "Crosswalk", "description": "At Elm and 1st", "section": "New Business", "recommended_motion": "Approve it",
            "fiscal_impact": "$5,000", "target_date": "2031-05-06"}


@pytest.fixture
def member(api_app):
    return staff(api_app, "agendas.submit", role="council_member")


@pytest.fixture
def proposal(member):
    made = ok(member.post(URL, json=PROPOSAL), 201)["id"]
    ok(member.post(f"{URL}/{made}/documents", files={"file": ("map.txt", b"Map", "text/plain")}), 201)
    return made


def accept(client, proposal, **body):
    return agree(client, "POST", f"{URL}/{proposal}/accept", json=body)


def test_the_new_agenda_holds_the_proposal_and_its_file(admin_client, proposal):
    prefs = ok(admin_client.put("/api/agendas/preferences", json={"bodies": ["Planning Commission", "Oakridge City Council"], "meeting_time": "6:30 PM"}))
    done = ok(accept(admin_client, proposal, new_agenda_title="  May meeting "))
    agenda = get_agenda(admin_client, done["agenda_id"])
    assert (agenda["title"], agenda["body"], agenda["meeting_date"], agenda["meeting_time"], agenda["status"]) == (
        "May meeting", "Oakridge City Council", "2031-05-06", "6:30 PM", prefs["categories"][0]["name"])
    item, = agenda["items"]
    assert item["id"] == done["item_id"] and item["position"] == 1 and "Pat" in item["presenter"]
    assert {k: item[k] for k in PROPOSAL if k != "target_date"} == {k: v for k, v in PROPOSAL.items() if k != "target_date"}
    file, = item["documents"]
    assert admin_client.get(f"/api/agendas/{agenda['id']}/documents/{file['id']}/download").content == b"Map"
    assert sql("SELECT status, accepted_agenda_id, accepted_item_id FROM council_submissions") == ("accepted", agenda["id"], item["id"])


def test_staff_can_choose_another_day_than_the_member_did(admin_client, proposal):
    done = ok(accept(admin_client, proposal, new_agenda_title="June", new_agenda_date="2031-06-03"))
    assert get_agenda(admin_client, done["agenda_id"])["meeting_date"] == "2031-06-03"


def test_without_a_title_nothing_is_made_and_the_proposal_still_waits(admin_client, proposal):
    files = stored()
    for title in ({}, {"new_agenda_title": "  "}):
        res = accept(admin_client, proposal, **title)
        assert (res.status_code, res.json()["detail"]) == (400, "Select an existing agenda or provide a title for a new agenda")
    assert sql("SELECT status, (SELECT count(*) FROM agendas) FROM council_submissions") == ("pending", 0)
    assert stored() == files and [read_stored(f) for f in files] == [b"Map"]


def test_a_second_accept_makes_no_second_agenda(admin_client, proposal):
    ok(accept(admin_client, proposal, new_agenda_title="May"))
    assert accept(admin_client, proposal, new_agenda_title="June").status_code == 400
    assert sql("SELECT count(*), min(title) FROM agendas") == (1, "May")


def test_a_member_cannot_accept_a_proposal(member, proposal):
    assert accept(member, proposal, new_agenda_title="Mine").status_code == 403
    assert sql("SELECT count(*) FROM agendas")[0] == 0


@pytest.mark.parametrize(("date", "when"), [("2031-06-03", "3 Jun 2031"), (None, "date to be set")])
def test_the_author_is_told_which_meeting_and_given_a_page_they_can_open(admin_client, proposal, monkeypatch, date, when):
    sent = []
    monkeypatch.setattr(
        submission_rules, "send_direct_email", lambda to, subject, body, **kw: sent.append((body, kw["link_path"]))
    )
    sql("UPDATE users SET email = 'member@example.com' WHERE id = (SELECT submitted_by FROM council_submissions WHERE id = %s)", proposal)
    sql("UPDATE council_submissions SET target_date = NULL WHERE id = %s", proposal)
    if date:
        ok(accept(admin_client, proposal, new_agenda_title="June meeting", new_agenda_date=date))
    else:  # A copy of an old agenda has no day yet.
        waiting = make_agenda(admin_client, title="June meeting")["id"]
        sql("UPDATE agendas SET meeting_date = NULL WHERE id = %s", waiting)
        ok(accept(admin_client, proposal, agenda_id=waiting))
    body, link = sent[0]
    assert f"onto the agenda for June meeting (City Council, {when})." in body
    assert link == "/app#council"


def test_a_new_agenda_needs_a_day(admin_client, proposal):
    sql("UPDATE council_submissions SET target_date = NULL WHERE id = %s", proposal)
    refused = accept(admin_client, proposal, new_agenda_title="May")
    assert refused.status_code == 400 and refused.json()["detail"][0]["loc"][-1] == "new_agenda_date"
    assert sql("SELECT status, (SELECT count(*) FROM agendas) FROM council_submissions") == ("pending", 0)


def test_an_accepted_item_goes_under_the_heading_that_is_there(admin_client, member):
    agenda = make_agenda(admin_client, "Minutes")
    sql("UPDATE agenda_items SET section = 'New Business' WHERE agenda_id = %s", agenda["id"])
    made = ok(member.post(URL, json={"title": "Bench", "section": "new business"}), 201)["id"]
    ok(accept(admin_client, made, agenda_id=agenda["id"]))
    assert [i["section"] for i in get_agenda(admin_client, agenda["id"])["items"]] == ["New Business"] * 2


def test_the_author_sees_where_the_item_is_now(admin_client, member, proposal):
    first, second = (make_agenda(admin_client, title=title, meeting_date=day(n)) for title, n in (("May", 20), ("June", 50)))
    item = ok(accept(admin_client, proposal, agenda_id=first["id"]))["item_id"]

    def shown():
        mine, = ok(member.get(URL))
        return mine["accepted_agenda_id"], mine["accepted_agenda_title"], mine["accepted_agenda_date"], mine["item_removed"]

    assert shown() == (first["id"], "May", day(20), False)
    sql("UPDATE agenda_items SET agenda_id = %s WHERE id = %s", second["id"], item)
    assert shown() == (second["id"], "June", day(50), False)
    sql("UPDATE agenda_items SET agenda_id = NULL WHERE id = %s", item)
    assert shown() == (None, None, None, False)
    sql("DELETE FROM agenda_items WHERE id = %s", item)
    assert shown() == (None, None, None, True)


def test_staff_see_who_proposed_it_by_name(admin_client, proposal):
    sql("UPDATE users SET first_name = 'Pat', last_name = 'Lee' WHERE id = (SELECT submitted_by FROM council_submissions)")
    assert "Pat" in ok(admin_client.get(URL))[0]["submitted_name"]
    sql("UPDATE users SET first_name = '', last_name = '' WHERE id = (SELECT submitted_by FROM council_submissions)")
    assert ok(admin_client.get(URL))[0]["submitted_name"] == ""
