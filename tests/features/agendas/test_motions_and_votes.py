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

"""What can be recorded as a motion, a second and a result."""
import pytest

from tests.support.agendas import get_agenda, make_agenda


def roll(*votes):
    return [{"member": f"Member {n}", "vote": vote} for n, vote in enumerate(votes)]


@pytest.fixture
def item(admin_client):
    # The second item, so that the check has to read this item and not another.
    agenda = make_agenda(admin_client, "Roll call", "Paving")
    url = f"/api/agendas/{agenda['id']}/items/{agenda['items'][1]['id']}"
    return lambda **fields: admin_client.patch(url, json=fields)


def refused(res, field, words):
    assert res.status_code == 400, res.text
    assert res.json()["detail"][0]["loc"] == ["body", field]
    assert words in res.json()["detail"][0]["msg"]


@pytest.mark.parametrize("action", ["Passed", "Approved as Amended", "adopted", " Carried"])
def test_a_tie_does_not_pass(item, action):
    refused(item(minutes_action=action, minutes_roll_call=roll("aye", "nay")), "minutes_action", "a tie fails")


@pytest.mark.parametrize("fields", [
    {"minutes_roll_call": roll("aye", "nay", "nay")},
    {"minutes_roll_call": roll("abstain", "abstain")},
    {"minutes_roll_call": roll("nay")},
    {"minutes_vote": "2-2"},
    {"minutes_vote": " 2 – 3"},
    {"minutes_vote": "0-1", "minutes_roll_call": roll("absent")},
])
def test_a_motion_without_more_ayes_than_nays_is_not_saved_as_passed(item, fields):
    refused(item(minutes_action="Passed", **fields), "minutes_action", "more ayes than nays")


@pytest.mark.parametrize("fields", [
    {"minutes_action": "Passed", "minutes_roll_call": roll("aye", "aye", "nay"), "minutes_vote": "1-1"},
    {"minutes_action": "Passed", "minutes_roll_call": roll("aye", "abstain")},
    {"minutes_action": "Passed", "minutes_vote": "3-2"},
    {"minutes_action": "Passed", "minutes_vote": "Voice vote"},
    {"minutes_action": "Passed", "minutes_vote": "3-0", "minutes_roll_call": roll("absent")},
    {"minutes_action": "Approved", "minutes_roll_call": roll("absent", "")},
    {"minutes_action": "Failed", "minutes_roll_call": roll("aye", "nay")},
    {"minutes_action": "Tabled", "minutes_vote": "1-1"},
])
def test_results_that_the_votes_allow_are_saved(item, fields):
    res = item(**fields)
    assert res.status_code == 200, res.text


def test_a_change_is_checked_against_what_is_already_recorded(item):
    assert item(minutes_roll_call=roll("aye", "nay")).status_code == 200
    refused(item(minutes_action="Passed"), "minutes_action", "a tie fails")
    assert item(minutes_roll_call=roll("aye", "aye"), minutes_action="Passed").status_code == 200
    refused(item(minutes_roll_call=roll("aye", "nay")), "minutes_action", "a tie fails")
    assert item(minutes_roll_call=[], minutes_vote="2-1").status_code == 200
    refused(item(minutes_vote="1-1"), "minutes_action", "a tie fails")


def test_an_old_record_does_not_block_other_changes(admin_client):
    from app.db import pool

    agenda = make_agenda(admin_client, "Paving")
    item_id = agenda["items"][0]["id"]
    with pool.connection() as conn:
        conn.execute(
            "UPDATE agenda_items SET minutes_action = 'Passed', minutes_vote = '1-1', "
            "minutes_motion_by = 'Lee', minutes_second_by = 'Lee' WHERE id = %s", (item_id,)
        )
    res = admin_client.patch(f"/api/agendas/{agenda['id']}/items/{item_id}", json={"minutes_notes": "As read"})
    assert res.status_code == 200, res.text


def test_the_mover_cannot_second(item):
    words = "cannot also second"
    refused(item(minutes_motion_by="Pat  Lee", minutes_second_by=" pat lee "), "minutes_second_by", words)
    assert item(minutes_motion_by="Pat Lee").status_code == 200
    refused(item(minutes_second_by="PAT LEE"), "minutes_second_by", words)
    assert item(minutes_second_by="Kim Ito").status_code == 200
    refused(item(minutes_motion_by="Kim Ito"), "minutes_second_by", words)
    assert item(minutes_motion_by="", minutes_second_by="").status_code == 200


def test_an_item_is_changed_only_through_its_own_agenda(admin_client):
    agenda, other = make_agenda(admin_client, "Paving"), make_agenda(admin_client, "Budget")
    res = admin_client.patch(f"/api/agendas/{other['id']}/items/{agenda['items'][0]['id']}", json={"minutes_action": "Tabled"})
    assert res.status_code == 404, res.text


@pytest.mark.parametrize(("field", "theirs", "mine"), [
    ("minutes_action", "Passed", "Tabled"),
    ("minutes_motion_by", "Lee", "Patel"),
    ("minutes_second_by", "Lee", "Patel"),
    ("minutes_vote", "5-0", "3-2"),
    ("minutes_notes", "Theirs.", "Mine."),
    ("ordinance_number", "Ord 1", "Ord 2"),
    ("minutes_roll_call", [{"member": "Lee", "vote": "aye"}], [{"member": "Patel", "vote": "aye"}]),
])
def test_a_second_recorder_does_not_erase_what_the_first_saved(admin_client, field, theirs, mine):
    agenda = make_agenda(admin_client, "Paving")
    url = f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}"
    blank = [] if field == "minutes_roll_call" else ""
    assert admin_client.patch(url, json={field: theirs, "based_on": {field: blank}}).status_code == 200
    res = admin_client.patch(url, json={field: mine, "based_on": {field: blank}})
    assert res.status_code == 409, res.text
    assert "Someone else saved this item" in res.json()["detail"]
    assert get_agenda(admin_client, agenda["id"])["items"][0][field] == theirs
    # The same entry twice loses nothing, and after a reload the change goes through.
    assert admin_client.patch(url, json={field: theirs, "based_on": {field: blank}}).status_code == 200
    assert admin_client.patch(url, json={field: mine, "based_on": {field: theirs}}).status_code == 200


def test_the_order_of_a_roll_call_is_not_a_change_to_it(admin_client):
    agenda = make_agenda(admin_client, "Paving")
    url = f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}"
    votes = [{"member": "Lee", "vote": "aye"}, {"member": "Patel", "vote": "aye"}]
    assert admin_client.patch(url, json={"minutes_roll_call": votes}).status_code == 200
    res = admin_client.patch(url, json={"minutes_roll_call": votes[:1], "based_on": {"minutes_roll_call": votes[::-1]}})
    assert res.status_code == 200, res.text
