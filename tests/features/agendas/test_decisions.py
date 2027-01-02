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
"""The register of decisions: which motions it lists, and for whom."""
import csv
import io

import pytest

from tests.support.agendas import finalize, make_agenda
from tests.support.integrations import audits, staff
from tests.support.payments import ok, sql

ROUTE = "/api/agendas/decisions"
LEE, ITO = {"member": "Ann Lee", "vote": "aye"}, {"member": "Bo Ito", "vote": "nay"}


def decide(client, agenda, item, **fields):
    ok(client.patch(f"/api/agendas/{agenda['id']}/items/{item['id']}", json=fields))


@pytest.fixture()
def meetings(admin_client):
    """A published council meeting with three motions, and a later draft of another board with one."""
    sql("DELETE FROM agendas")
    council = make_agenda(admin_client, "Snow contract", "Sidewalks", "Only discussed", title="June", meeting_date="2026-06-09")
    snow, walks, _ = council["items"]
    decide(admin_client, council, snow, recommended_motion="Hire Woodchuck", minutes_action="Passed", minutes_motion_by="Ann Lee",
           minutes_second_by="Cy Ode", minutes_roll_call=[LEE, ITO, {"member": "Cy Ode", "vote": "aye"}], ordinance_number="2026-14")
    ok(admin_client.post(f"/api/agendas/{council['id']}/items/{snow['id']}/motions", json={"motion": "Ask for bids", "minutes_action": "Failed"}), 201)
    decide(admin_client, council, walks, recommended_motion="Close 50% of it", minutes_action="Passed", minutes_vote="5-0")
    parks = make_agenda(admin_client, "Trees", title="July", body="Parks Committee", meeting_date="2026-07-07")
    decide(admin_client, parks, parks["items"][0], minutes_action="Tabled")
    finalize(admin_client, council["id"])
    return council["id"], parks["id"]


def found(client, **filters):
    return [(d["title"], d["minutes_action"]) for d in ok(client.get(ROUTE, params=filters))]


def test_every_recorded_result_is_listed_the_latest_meeting_first(admin_client, meetings):
    assert found(admin_client) == [("Trees", "Tabled"), ("Snow contract", "Passed"), ("Snow contract", "Failed"), ("Sidewalks", "Passed")]
    first = ok(admin_client.get(ROUTE, params={"q": "woodchuck"}))[0]
    assert (first["number"], first["votes"], first["meeting_date"]) == ("2026-14", "Aye: Ann Lee, Cy Ode; Nay: Bo Ito", "2026-06-09")
    assert first["agenda_id"] == meetings[0] and first["motion_id"] is None and not first["minutes_approved"]
    page = admin_client.get(ROUTE, params={"limit": 2, "offset": 1})
    assert [d["minutes_action"] for d in page.json()] == ["Passed", "Failed"] and page.headers["X-Has-More"] == "true"


def test_a_cancelled_meeting_decided_nothing(admin_client, meetings):
    sql("UPDATE agendas SET cancelled_at = now() WHERE id = %s", meetings[1])
    assert "Trees" not in dict(found(admin_client))


def test_the_list_is_narrowed_by_words_board_and_missing_votes(admin_client, meetings):
    assert found(admin_client, q="contract bids") == [("Snow contract", "Failed")]
    assert found(admin_client, q="2026-14 passed") == [("Snow contract", "Passed")]
    assert found(admin_client, q="50%") == [("Sidewalks", "Passed")]
    assert found(admin_client, body="Parks Committee") == [("Trees", "Tabled")]
    assert found(admin_client, unnamed=True) == [("Trees", "Tabled"), ("Snow contract", "Failed"), ("Sidewalks", "Passed")]


def test_members_see_the_decisions_of_published_meetings_only(api_client, anon_client, meetings):
    member = staff("agendas.view", role="council_member")
    assert "Trees" not in dict(found(member)) and len(found(member)) == 3
    assert anon_client.get(ROUTE).status_code == 401 and staff(role="applicant").get(ROUTE).status_code == 403


def test_follow_ups_are_shown_to_the_council_only_when_staff_say_so(admin_client, meetings):
    snow = ok(admin_client.get(ROUTE, params={"q": "woodchuck"}))[0]["item_id"]

    def follow_up(title, **fields):
        made = ok(admin_client.post("/api/agendas/backlog", json={"title": title, "source_item_id": snow, **fields}), 201)
        return next(todo for todo in made if todo["title"] == title)

    follow_up("Ask the attorney")
    later = follow_up("Mail a notice", council_sees=True, assigned_to="Pat", target_date="2026-08-01")
    first = follow_up("Sign it", council_sees=True, target_date="2026-07-01")
    member = staff("agendas.view", role="council_member")

    def shown():
        return [f["title"] for f in ok(member.get(ROUTE, params={"q": "woodchuck"}))[0]["follow_ups"]]

    assert shown() == ["Sign it", "Mail a notice"]
    assert ok(member.get(ROUTE, params={"q": "woodchuck"}))[0]["follow_ups"][1] == {
        "title": "Mail a notice", "assigned_to": "Pat", "target_date": "2026-08-01", "todo_status": "open"}
    ok(admin_client.patch(f"/api/agendas/backlog/{first['id']}", json={"todo_status": "done"}))
    assert shown() == ["Mail a notice", "Sign it"]
    assert found(member, unfinished=True) == [("Snow contract", "Passed"), ("Snow contract", "Failed")]
    lines = admin_client.get(f"{ROUTE}.csv", params={"q": "woodchuck"}).content.decode("utf-8-sig")
    assert lines.splitlines()[1].endswith(",Mail a notice")
    ok(admin_client.patch(f"/api/agendas/backlog/{later['id']}", json={"council_sees": False}))
    assert shown() == ["Sign it"] and found(member, unfinished=True) == []


def test_the_list_can_be_downloaded(admin_client, meetings):
    answer = admin_client.get(f"{ROUTE}.csv", params={"q": "woodchuck"})
    heading, line = csv.reader(io.StringIO(answer.content.decode("utf-8-sig")))
    said = dict(zip(heading, line, strict=True))
    assert said["Motion"] == "Hire Woodchuck" and said["Votes of members"].endswith("Nay: Bo Ito") and said["Minutes approved"] == "No"
    assert audits("agenda.decisions_exported")
