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
"""The notes that a council member writes for themselves."""

import pytest

from tests.support.agendas import finalize, make_agenda
from tests.support.backup import download_archive, restore
from tests.support.integrations import audits, staff
from tests.support.payments import ok, sql


@pytest.fixture()
def meeting(admin_client):
    agenda = make_agenda(admin_client, "Snow contract", "Trees", title="June", meeting_date="2026-06-09")
    finalize(admin_client, agenda["id"])
    return agenda


@pytest.fixture()
def member(api_app):
    return staff("agendas.view", role="council_member")


def url(agenda, item=None):
    return f"/api/agendas/{agenda['id']}" + (f"/items/{item['id']}" if item else "") + "/my-note"


def notes(client, agenda):
    found = ok(client.get(f"/api/agendas/{agenda['id']}/my-notes"))
    return found["note"], [item["note"] for item in found["items"]]


def test_each_person_sees_only_their_own_notes(admin_client, member, meeting):
    first, second = meeting["items"]
    assert ok(member.put(url(meeting), json={"note": " Call Lee first "})) == {"note": "Call Lee first"}
    ok(member.put(url(meeting, second), json={"note": "Which trees?"}))
    ok(admin_client.put(url(meeting, first), json={"note": "Mine"}))
    assert notes(member, meeting) == ("Call Lee first", ["", "Which trees?"])
    assert notes(admin_client, meeting) == ("", ["Mine", ""])
    assert notes(staff("agendas.view", role="council_member"), meeting) == ("", ["", ""])
    # Not even the log of the city says that there is one.
    assert not [line for line in audits("") if "note" in str(line).lower()]


def test_an_emptied_note_is_deleted(member, meeting):
    ok(member.put(url(meeting, meeting["items"][0]), json={"note": "How much salt?"}))
    ok(member.put(url(meeting), json={"note": "Call Lee"}))
    ok(member.put(url(meeting), json={"note": "Call Patel"}))
    assert notes(member, meeting)[0] == "Call Patel"
    ok(member.put(url(meeting), json={"note": "  "}))
    assert notes(member, meeting) == ("", ["How much salt?", ""])
    assert sql("SELECT count(*) FROM agenda_member_notes") == (1,)


def test_a_member_writes_no_note_on_a_draft_or_on_an_item_of_another_meeting(admin_client, member, meeting):
    draft = make_agenda(admin_client, "Secret plan", title="July")
    assert member.get(f"/api/agendas/{draft['id']}/my-notes").status_code == 404
    assert member.put(url(draft), json={"note": "x"}).status_code == 404
    assert member.put(url(draft, draft["items"][0]), json={"note": "x"}).status_code == 404
    assert member.put(url(meeting, draft["items"][0]), json={"note": "x"}).status_code == 404
    assert notes(admin_client, draft) == ("", [""])
    assert sql("SELECT count(*) FROM agenda_member_notes") == (0,)


def test_the_note_of_an_item_moves_with_it(admin_client, member, meeting):
    later = make_agenda(admin_client, "Other", title="July", meeting_date="2026-07-07")
    finalize(admin_client, later["id"])
    ok(member.put(url(later), json={"note": "Call Lee"}))
    ok(member.put(url(meeting, meeting["items"][1]), json={"note": "Which trees?"}))
    sql("UPDATE agenda_items SET agenda_id = %s WHERE id = %s", later["id"], meeting["items"][1]["id"])
    assert notes(member, meeting) == ("", [""])
    assert sorted(notes(member, later)[1]) == ["", "Which trees?"]


def test_notes_come_back_with_a_backup(admin_client, member, meeting):
    ok(member.put(url(meeting), json={"note": "Call Lee"}))
    archive = download_archive(admin_client)
    sql("DELETE FROM agenda_member_notes")
    ok(restore(admin_client, archive))
    assert sql("SELECT note FROM agenda_member_notes") == ("Call Lee",)
