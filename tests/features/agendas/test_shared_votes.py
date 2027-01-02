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
"""One vote for several items, as on a consent agenda."""
import pytest

from tests.support.agendas import HELD, finalize, get_agenda, make_agenda, patch_agenda
from tests.support.integrations import audits, staff
from tests.support.payments import ok

VOTE = {
    "minutes_action": " Passed ", "minutes_motion_by": "Lee", "minutes_second_by": "Ito",
    "minutes_roll_call": [{"member": "Lee", "vote": "aye"}, {"member": "Ito", "vote": "aye"}, {"member": "Kim", "vote": "nay"}],
}


@pytest.fixture
def meeting(admin_client):
    return make_agenda(admin_client, "Claims", "Minutes of May", "Dock lease", meeting_date=HELD)


def vote(client, agenda, *places, **fields):
    ids = [agenda["items"][place]["id"] for place in places]
    return client.post(f"/api/agendas/{agenda['id']}/shared-vote", json={"item_ids": ids, **VOTE, **fields})


def results(client, agenda):
    return [(i["minutes_action"], i["minutes_motion_by"], i["minutes_notes"]) for i in get_agenda(client, agenda["id"])["items"]]


def test_each_item_gets_the_vote_and_the_one_left_out_stays_open(admin_client, meeting):
    first = f"/api/agendas/{meeting['id']}/items/{meeting['items'][0]['id']}"
    ok(admin_client.patch(first, json={"minutes_notes": "Total $4,000."}))
    answer = ok(vote(admin_client, meeting, 0, 1, 1))
    said = "Decided in one motion with 1 other item."
    assert results(admin_client, meeting) == [("Passed", "Lee", f"Total $4,000.\n{said}"), ("Passed", "Lee", said), ("", "", "")]
    assert answer["items"][1]["minutes_roll_call"] == VOTE["minutes_roll_call"]
    assert audits("agenda.minutes_updated")[-1][3] == str(meeting["id"])


def test_a_recorded_vote_is_never_replaced(admin_client, meeting):
    for recorded in ({"minutes_action": "Tabled"}, {"minutes_action": "", "minutes_vote": "2-1"}, {"minutes_vote": "", "minutes_roll_call": VOTE["minutes_roll_call"]}):
        ok(admin_client.patch(f"/api/agendas/{meeting['id']}/items/{meeting['items'][1]['id']}", json=recorded))
        refused = vote(admin_client, meeting, 0, 1)
        assert refused.status_code == 409 and "Item 2 already has a recorded vote" in refused.text
    # Nor is the vote kept on the others.
    assert results(admin_client, meeting)[0] == ("", "", "")


def test_the_vote_must_be_sound_and_for_items_of_this_meeting(admin_client, meeting):
    other = make_agenda(admin_client, "Elsewhere")
    assert vote(admin_client, meeting, 0).status_code == 422
    assert vote(admin_client, meeting, 0, 0).status_code == 422
    assert vote(admin_client, meeting, 0, 1, minutes_action=" ").status_code == 422
    assert "more ayes than nays" in vote(admin_client, meeting, 0, 1, minutes_roll_call=[], minutes_vote="1-1").text
    assert vote(admin_client, {**meeting, "items": [*meeting["items"], *other["items"]]}, 0, 3).status_code == 404
    assert vote(admin_client, {**meeting, "id": 999999}, 0, 1).status_code == 404
    assert results(admin_client, meeting) == [("", "", "")] * 3


def test_approved_minutes_and_other_people_are_refused(admin_client, anon_client, meeting):
    clerk = staff("agendas.manage")
    assert anon_client.post(f"/api/agendas/{meeting['id']}/shared-vote", json={}).status_code == 401
    assert vote(staff("agendas.view"), meeting, 0, 1).status_code == 403
    finalize(admin_client, meeting["id"])
    ok(vote(clerk, meeting, 0, 1))
    assert not get_agenda(admin_client, meeting["id"])["amended_at"]
    patch_agenda(admin_client, meeting["id"], minutes_status="approved")
    assert vote(clerk, meeting, 1, 2).status_code == 403
