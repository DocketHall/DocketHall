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

"""Several motions on one item, each with its own vote, and motions that need more than the usual vote."""
import pytest

from app.modules.agendas.vote_rules import ayes_needed
from tests.support.agendas import HELD, finalize, get_agenda, make_agenda, patch_agenda
from tests.support.complaints import staff
from tests.support.payments import ok, sql
from tests.support.permits import pdf_text
from tests.support.questions import agree

ADOPT = "Adopt the ordinance"
SUMMARY = "Publish a summary of the ordinance"


def roll(ayes, nays=0, absent=0):
    votes = ["aye"] * ayes + ["nay"] * nays + ["absent"] * absent
    return [{"member": f"Member {n}", "vote": vote} for n, vote in enumerate(votes)]


@pytest.fixture
def meeting(admin_client):
    return make_agenda(admin_client, "Ordinance 7", "Budget")


@pytest.fixture
def clerk(api_app):
    """May do everything with agendas, but is not an administrator."""
    return staff(api_app, "agendas.manage")


def motions_url(agenda, index=0):
    return f"/api/agendas/{agenda['id']}/items/{agenda['items'][index]['id']}/motions"


def add(client, agenda, motion=SUMMARY, index=0, **fields):
    res = client.post(motions_url(agenda, index), json={"motion": motion, **fields})
    assert res.status_code == 201, res.text
    return res.json()["items"][index]["motions"][-1]


def refused(res, words, field="minutes_action"):
    assert res.status_code == 400, res.text
    assert res.json()["detail"][0]["loc"] == ["body", field]
    assert words in res.json()["detail"][0]["msg"]


def test_each_motion_keeps_its_own_mover_and_vote(admin_client, meeting):
    url = f"/api/agendas/{meeting['id']}/items/{meeting['items'][0]['id']}"
    ok(admin_client.patch(url, json={"minutes_action": "Approved", "minutes_motion_by": "Lee", "minutes_vote": "3-2"}))
    first = add(admin_client, meeting, minutes_motion_by="Ito", minutes_second_by="Kim", minutes_action="Failed", minutes_vote="3-2",
                minutes_vote_needed="four_fifths_members")
    second = add(admin_client, meeting, " Direct staff to mail a notice ", minutes_action="Tabled")
    ok(admin_client.patch(f"{motions_url(meeting)}/{second['id']}", json={"minutes_action": "Passed", "minutes_roll_call": roll(2)}))
    item, other = get_agenda(admin_client, meeting["id"])["items"]
    assert (item["minutes_action"], item["minutes_motion_by"], item["minutes_vote"]) == ("Approved", "Lee", "3-2")
    assert [(m["motion"], m["position"], m["minutes_action"]) for m in item["motions"]] == [
        (SUMMARY, 1, "Failed"), ("Direct staff to mail a notice", 2, "Passed"),
    ]
    assert item["motions"][0] == first
    assert item["motions"][1]["minutes_roll_call"] == roll(2)
    assert other["motions"] == []


def test_the_motions_of_each_item_are_counted_from_one(admin_client, meeting):
    add(admin_client, meeting)
    assert add(admin_client, meeting)["position"] == 2
    assert add(admin_client, meeting, index=1)["position"] == 1


def test_a_motion_is_reached_only_through_its_own_item_and_agenda(admin_client, meeting):
    motion = add(admin_client, meeting)
    elsewhere = make_agenda(admin_client, "Ordinance 8")
    for url in (motions_url(meeting, 1), motions_url(elsewhere)):
        assert admin_client.patch(f"{url}/{motion['id']}", json={"motion": "Other"}).status_code == 404
        assert admin_client.delete(f"{url}/{motion['id']}").status_code == 404
    wrong_agenda = f"/api/agendas/{elsewhere['id']}/items/{meeting['items'][0]['id']}/motions"
    assert admin_client.post(wrong_agenda, json={"motion": "Other"}).status_code == 404
    assert get_agenda(admin_client, meeting["id"])["items"][0]["motions"] == [motion]


def test_deleting_one_motion_asks_and_leaves_the_others(admin_client, meeting):
    kept = add(admin_client, meeting, ADOPT)
    gone = add(admin_client, meeting, minutes_action="Passed")
    url = f"{motions_url(meeting)}/{gone['id']}"
    asked = admin_client.delete(url)
    assert asked.status_code == 409 and "Its recorded vote goes too." in asked.text
    assert len(get_agenda(admin_client, meeting["id"])["items"][0]["motions"]) == 2
    ok(agree(admin_client, "DELETE", url))
    assert get_agenda(admin_client, meeting["id"])["items"][0]["motions"] == [kept]


def test_only_staff_who_manage_agendas_record_motions(admin_client, api_client, meeting):
    motion = add(admin_client, meeting)
    url = motions_url(meeting)
    api_client.cookies.clear()
    for method, address in (("POST", url), ("PATCH", f"{url}/{motion['id']}"), ("DELETE", f"{url}/{motion['id']}")):
        assert api_client.request(method, address, json={"motion": "X"}).status_code == 401


@pytest.mark.parametrize(("needed", "voting", "members", "least"), [
    ("majority_members", 3, 5, 3), ("majority_members", 4, 4, 3), ("two_thirds_voting", 3, 5, 2), ("two_thirds_voting", 4, 5, 3),
    ("two_thirds_members", 3, 5, 4), ("two_thirds_members", 6, 6, 4), ("three_fourths_members", 4, 4, 3),
    ("three_fourths_members", 5, 5, 4), ("four_fifths_members", 3, 5, 4), ("four_fifths_members", 7, 7, 6), ("", 5, 5, 1),
])
def test_how_many_ayes_each_vote_needs(needed, voting, members, least):
    assert ayes_needed(needed, voting, members) == least


def test_a_motion_short_of_the_vote_it_needs_is_not_saved_as_passed(admin_client, meeting):
    motion = add(admin_client, meeting, minutes_vote_needed="four_fifths_members")
    url = f"{motions_url(meeting)}/{motion['id']}"
    refused(admin_client.patch(url, json={"minutes_action": "Passed", "minutes_roll_call": roll(3, 1, 1)}),
            "needs four-fifths of all members: 4 ayes. It has 3.")
    ok(admin_client.patch(url, json={"minutes_action": "Failed", "minutes_roll_call": roll(3, 1, 1)}))
    ok(admin_client.patch(url, json={"minutes_action": "Passed", "minutes_roll_call": roll(4, 0, 1)}))
    refused(admin_client.patch(url, json={"minutes_roll_call": roll(3, 1, 1)}), "four-fifths")


def test_choosing_the_vote_needed_later_checks_what_is_recorded(admin_client, meeting):
    url = f"/api/agendas/{meeting['id']}/items/{meeting['items'][0]['id']}"
    ok(admin_client.patch(url, json={"minutes_action": "Approved", "minutes_vote": "3-2"}))
    ok(admin_client.patch(url, json={"minutes_vote_needed": "majority_members"}))
    refused(admin_client.patch(url, json={"minutes_vote_needed": "two_thirds_voting"}), "two-thirds of those voting: 4 ayes")
    assert get_agenda(admin_client, meeting["id"])["items"][0]["minutes_vote_needed"] == "majority_members"


def test_members_who_are_not_named_in_the_vote_still_count(admin_client, meeting):
    for seat in range(5):
        sql("INSERT INTO city_board_members (board_name, seat_name, member_name) VALUES ('City Council', %s, %s)", f"Seat {seat}", f"Member {seat}")
    refused(admin_client.post(motions_url(meeting), json={
        "motion": ADOPT, "minutes_action": "Passed", "minutes_vote": "2-0", "minutes_vote_needed": "majority_members",
    }), "a majority of all members: 3 ayes. It has 2.")


def test_the_rules_for_a_motion_hold_for_a_further_one(admin_client, meeting):
    url = motions_url(meeting)
    refused(admin_client.post(url, json={"motion": ADOPT, "minutes_action": "Passed", "minutes_vote": "2-2"}), "a tie fails")
    refused(admin_client.post(url, json={"motion": ADOPT, "minutes_motion_by": "Lee", "minutes_second_by": "lee"}), "cannot also second", "minutes_second_by")
    assert admin_client.post(url, json={"motion": " "}).status_code == 422
    assert admin_client.post(url, json={"motion": ADOPT, "minutes_vote_needed": "most"}).status_code == 422


def test_the_minutes_print_every_motion_and_name_who_was_there(admin_client, meeting):
    add(admin_client, meeting, minutes_action="Passed", minutes_motion_by="Ito", minutes_roll_call=[
        {"member": "Ito", "vote": "aye"}, {"member": "Lee", "vote": "aye"}], minutes_vote_needed="four_fifths_members")
    draft = ok(admin_client.post(f"/api/agendas/{meeting['id']}/generate-minutes-draft"))
    assert draft["minutes_attendance"] == "Present: Ito, Lee"
    printed = pdf_text(admin_client.get(f"/api/agendas/{meeting['id']}/minutes.pdf").content)
    assert ("Furthermotion:PublishasummaryoftheordinanceAction:PassedMotion:ItoVoteneeded:Four-fifthsofallmembers"
            "Rollcall:Aye:Ito,Lee") in printed


def test_approved_minutes_keep_their_motions(admin_client, meeting, clerk):
    motion = add(admin_client, meeting)
    patch_agenda(admin_client, meeting["id"], meeting_date=HELD, minutes_status="approved")
    url = motions_url(meeting)
    for method, address in (("POST", url), ("PATCH", f"{url}/{motion['id']}"), ("DELETE", f"{url}/{motion['id']}")):
        assert clerk.request(method, address, json={"motion": "X"}).status_code == 403
    assert get_agenda(admin_client, meeting["id"])["items"][0]["motions"] == [motion]


def test_the_public_board_shows_further_motions_only_with_the_votes(admin_client, api_client, meeting):
    add(admin_client, meeting, minutes_action="Passed", minutes_vote="5-0")
    finalize(admin_client, meeting["id"])
    board = f"/api/agendas/public/{meeting['id']}/live-board"
    assert ok(api_client.get(board))["active_item"]["motions"] == []
    ok(admin_client.patch(f"/api/agendas/{meeting['id']}/live-board", json={"live_board_active": True}))
    shown = ok(api_client.get(board))["active_item"]["motions"]
    assert [(m["motion"], m["minutes_action"], m["minutes_vote"]) for m in shown] == [(SUMMARY, "Passed", "5-0")]


def test_an_item_that_leaves_its_meeting_leaves_its_motions_in_the_log(admin_client, meeting):
    kept = add(admin_client, meeting, ADOPT, index=1)
    add(admin_client, meeting, minutes_action="Tabled", minutes_vote_needed="majority_members")
    item_id = meeting["items"][0]["id"]
    ok(agree(admin_client, "POST", f"/api/agendas/{meeting['id']}/items/{item_id}/move-to-backlog", json={}))
    assert sql("SELECT id FROM agenda_item_motions") == (kept["id"],)
    log = sql("SELECT string_agg(note, ' ') FROM agenda_status_log WHERE agenda_id = %s", meeting["id"])[0]
    assert f"Further motion: {SUMMARY}; Action: Tabled" in log


def test_the_ordinance_history_lists_further_motions(admin_client, meeting):
    add(admin_client, meeting, minutes_action="Passed")
    row = ok(admin_client.get("/api/agendas/ordinance-history"))["items"][0]
    assert [m["motion"] for m in row["motions"]] == [SUMMARY]
