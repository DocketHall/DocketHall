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

"""Requests that need a utility account and its bills take the account first, so they cannot block each other forever."""
"""Starting a meeting from an earlier one."""

import pytest

from tests.support.agendas import finalize, make_agenda, patch_agenda
from tests.support.payments import ok
from tests.support.questions import agree

DETAILS = {"title": "Budget", "description": "Second reading", "section": "Old Business", "presenter": "Pat",
           "recommended_motion": "Move to adopt", "fiscal_impact": "$5"}


def _meeting(admin):
    agenda = make_agenda(admin, "Roll call", title="March", meeting_time="18:30")
    ok(admin.post(f"/api/agendas/{agenda['id']}/items", json=DETAILS), 201)
    return agenda["id"]


def _items(agenda):
    return [{key: item[key] for key in DETAILS} for item in agenda["items"]]


def test_a_copy_has_the_same_items_but_starts_as_a_draft(admin_client):
    source = _meeting(admin_client)
    patch_agenda(admin_client, source, minutes_notes="Adopted")
    original = finalize(admin_client, source)
    copy = ok(admin_client.post(f"/api/agendas/{source}/clone"), 201)
    assert (copy["title"], copy["body"], copy["meeting_date"], copy["meeting_time"]) == (
        "Copy of March", original["body"], original["meeting_date"], "18:30")
    assert _items(copy) == _items(original) and DETAILS in _items(copy)
    assert copy["id"] != source and not copy["status"].startswith("Finalized")
    assert not copy["finalized_at"] and not copy["minutes_notes"] and copy["files_left"] == 0


def test_changing_a_copy_leaves_the_original_alone(admin_client):
    source = _meeting(admin_client)
    before = ok(admin_client.get(f"/api/agendas/{source}"))
    copy = ok(admin_client.post(f"/api/agendas/{source}/clone"), 201)
    ok(admin_client.patch(f"/api/agendas/{copy['id']}/items/{copy['items'][0]['id']}", json={"title": "Changed"}))
    assert _items(ok(admin_client.get(f"/api/agendas/{source}"))) == _items(before)


def test_a_meeting_can_be_kept_as_a_template_and_the_template_deleted(admin_client):
    source = _meeting(admin_client)
    url = f"/api/agendas/{source}/save-template"
    saved = ok(admin_client.post(url, json={"name": "  Regular meeting "}), 201)
    assert (saved["name"], saved["item_count"]) == ("Regular meeting", 2)
    assert admin_client.post(url, json={"name": "  "}).status_code == 422

    new = make_agenda(admin_client, template_id=saved["id"])
    assert _items(new) == _items(ok(admin_client.get(f"/api/agendas/{source}")))

    def templates():
        return [t["id"] for t in ok(admin_client.get("/api/agendas/templates"))]

    assert saved["id"] in templates()
    assert ok(agree(admin_client, "DELETE", f"/api/agendas/templates/{saved['id']}")) == {"deleted": True, "id": saved["id"]}
    assert saved["id"] not in templates()
    assert _items(ok(admin_client.get(f"/api/agendas/{new['id']}"))) == _items(new)


def test_two_templates_cannot_have_the_same_name(admin_client):
    url = f"/api/agendas/{_meeting(admin_client)}/save-template"
    ok(admin_client.post(url, json={"name": "Work session"}), 201)
    res = admin_client.post(url, json={"name": "work SESSION"})
    assert (res.status_code, res.json()["detail"]) == (
        409, "A meeting template named 'work SESSION' already exists. Use another name.",
    )

    documents = "/api/agendas/doc-templates"
    first = ok(admin_client.post(documents, json={"name": "Street closing", "body_template": "A"}), 201)["id"]
    other = ok(admin_client.post(documents, json={"name": "Proclaim", "body_template": "B"}), 201)["id"]
    assert admin_client.post(documents, json={"name": "STREET CLOSING", "body_template": "C"}).status_code == 409
    assert admin_client.patch(f"{documents}/{other}", json={"name": "street closing"}).status_code == 409
    ok(agree(admin_client, "PATCH", f"{documents}/{first}", json={"name": "Street Closing", "body_template": "D"}))
    ok(admin_client.patch(f"{documents}/{other}", json={"name": "Proclamation"}))


def test_a_copy_says_how_many_files_stayed_behind(admin_client):
    source, other = _meeting(admin_client), _meeting(admin_client)
    item = ok(admin_client.get(f"/api/agendas/{source}"))["items"][0]["id"]
    for name in ("a.txt", "b.txt"):
        ok(admin_client.post(f"/api/agendas/{source}/items/{item}/documents", files={"file": (name, b"Memo", "text/plain")}), 201)
    assert [ok(admin_client.post(f"/api/agendas/{agenda}/clone"), 201)["files_left"] for agenda in (source, other)] == [2, 0]


@pytest.mark.parametrize(("typed", "status"), [("12:30", 200), ("1:02:30", 200), ("750", 200), ("", 200), ("abc", 422), ("12:75", 422), ("12:", 422)])
def test_a_video_time_is_one_that_the_page_can_jump_to(admin_client, typed, status):
    agenda = ok(admin_client.get(f"/api/agendas/{_meeting(admin_client)}"))
    url = f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}"
    assert admin_client.patch(url, json={"video_timestamp": typed}).status_code == status


@pytest.mark.parametrize(("hours", "status"), [(0, 200), (720, 200), (None, 422), (-1, 422), (721, 422)])
def test_a_blank_notice_window_does_not_turn_the_warning_off(admin_client, hours, status):
    before = ok(admin_client.get("/api/agendas/preferences"))["posting_notice_hours"]
    assert admin_client.put("/api/agendas/preferences", json={"posting_notice_hours": hours}).status_code == status
    assert ok(admin_client.get("/api/agendas/preferences"))["posting_notice_hours"] == (hours if status == 200 else before)
