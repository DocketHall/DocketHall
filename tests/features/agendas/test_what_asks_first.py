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

"""What the staff of a meeting cannot take back asks first."""

import pytest

from tests.support.agendas import HELD, make_agenda, patch_agenda
from tests.support.payments import ok, sql, uid
from tests.support.questions import agree, question

FINAL = "This cannot be undone."
CAPTIONS = b"WEBVTT\n\n00:00.000 --> 00:02.000\nGood evening\n"


@pytest.fixture()
def item(admin_client):
    """The address of an item with one document."""
    agenda = make_agenda(admin_client, "Paving")
    url = f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}"
    ok(admin_client.post(f"{url}/text-documents", json={"title": "Memo", "content": "Pave it."}), 201)
    return url


def test_removing_an_item_or_its_document(admin_client, item):
    document = sql("SELECT max(id) FROM agenda_documents")[0]
    asked = question(admin_client.delete(item))
    assert (asked["title"], asked["because"]) == ("Delete the item “Paving”?", ["Its documents go too.", FINAL])
    assert question(admin_client.delete(f"{item}/documents/{document}"))["title"] == "Delete the document “Memo”?"
    ok(agree(admin_client, "DELETE", f"{item}/documents/{document}"))
    assert question(admin_client.delete(item))["because"] == [FINAL]


def test_moving_an_item_to_the_backlog_does_not_ask_but_deleting_it_there_does(admin_client, item):
    ok(admin_client.post(f"{item}/move-to-backlog"))
    number = sql("SELECT max(id) FROM agenda_items WHERE agenda_id IS NULL")[0]
    url, document = f"/api/agendas/backlog/{number}", sql("SELECT max(id) FROM agenda_documents")[0]
    asked = question(admin_client.delete(url))
    assert (asked["title"], asked["because"]) == ("Delete “Paving” from the backlog?", ["Deleted with it: 1 document.", FINAL])
    assert question(admin_client.delete(f"{url}/documents/{document}"))["title"] == "Delete the document “Memo”?"
    ok(agree(admin_client, "DELETE", f"{url}/documents/{document}"))
    assert question(admin_client.delete(url))["because"] == [FINAL]


def test_changing_the_text_of_a_shared_template(admin_client):
    made = ok(admin_client.post("/api/agendas/doc-templates", json={
        "name": f"Zoning {uid()}", "doc_kind": "ordinance", "description": "", "body_template": "Old text",
    }), 201)
    url = f"/api/agendas/doc-templates/{made['id']}"
    ok(admin_client.patch(url, json={"description": "For zoning", "body_template": " Old text "}))  # the text stays
    assert question(admin_client.patch(url, json={"body_template": "New text"}))["title"] == f"Replace the text of the template “{made['name']}”?"
    assert ok(agree(admin_client, "PATCH", url, json={"body_template": "New text"}))["body_template"] == "New text"
    assert question(admin_client.delete(url))["because"] == ["Documents made from it stay as they are.", FINAL]


def test_approving_minutes_asks_once(admin_client):
    agenda = make_agenda(admin_client, title="Regular Meeting", meeting_date=HELD)["id"]
    url = f"/api/agendas/{agenda}"
    asked = question(admin_client.patch(url, json={"minutes_status": "approved"}))
    assert asked["title"] == "Approve the minutes of “Regular Meeting”?"
    assert "only an administrator" in asked["because"][0]
    ok(admin_client.patch(url, json={"minutes_status": "draft"}))
    patch_agenda(admin_client, agenda, minutes_status="approved")
    ok(admin_client.patch(url, json={"minutes_status": "approved", "minutes_attendance": "Present: Lee"}))


def test_replacing_and_removing_captions(admin_client):
    agenda = make_agenda(admin_client)["id"]
    patch_agenda(admin_client, agenda, media_url="https://example.com/meeting.mp4", media_type="video")
    url = f"/api/agendas/{agenda}/captions"
    ok(admin_client.delete(url))  # there are none
    ok(admin_client.post(url, files={"file": ("old.vtt", CAPTIONS, "text/vtt")}))
    new = {"files": {"file": ("new.vtt", CAPTIONS, "text/vtt")}}
    assert question(admin_client.post(url, **new))["title"] == "Replace old.vtt with new.vtt?"
    ok(agree(admin_client, "POST", url, **new))
    assert question(admin_client.delete(url))["title"] == "Delete the caption file new.vtt?"


def test_taking_a_speaker_off_the_list(admin_client):
    agenda = make_agenda(admin_client)["id"]
    ok(admin_client.post(f"/api/agendas/{agenda}/speakers", json={"speaker_name": "Lee"}), 201)
    url = f"/api/agendas/{agenda}/speakers/{sql('SELECT max(id) FROM agenda_speakers')[0]}"
    assert question(admin_client.delete(url))["title"] == "Delete the speaker Lee?"
    ok(agree(admin_client, "DELETE", url))
