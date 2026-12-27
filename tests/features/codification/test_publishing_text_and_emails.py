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
"""A published section has something to read, and staff choose whether an edit is emailed."""

import pytest

from app.modules.codification import services
from tests.support.agendas import make_agenda
from tests.support.backup import attach_pdf, make_chapter, make_section
from tests.support.payments import ok, sql, uid
from tests.support.questions import agree

URL = "/api/codification/sections"
ADD_TEXT = "Add the section's text or its PDF before you publish it."


@pytest.fixture()
def told(monkeypatch):
    subjects: list[str] = []
    monkeypatch.setattr(services, "notify_topic_subscribers", lambda topic, subject, body, **kw: subjects.append(subject))
    return subjects


def refused(res):
    assert res.status_code == 400, res.text
    (problem,) = res.json()["detail"]
    assert (problem["loc"][-1], problem["msg"]) == ("body", ADD_TEXT)


def is_public(section) -> bool:
    return sql("SELECT is_published FROM code_sections WHERE id = %s", section)[0]


def test_a_section_without_text_is_not_added_as_published(admin_client):
    chapter = make_chapter(admin_client)
    new = {"chapter_id": chapter, "section_number": "1-1", "title": "Fences", "body": " \n ", "is_published": True}
    refused(admin_client.post(URL, json=new))
    assert sql("SELECT count(*) FROM code_sections WHERE chapter_id = %s", chapter) == (0,)
    ok(admin_client.post(URL, json={**new, "is_published": False}), 201)


def test_a_section_without_text_is_not_published(admin_client, told):
    section = make_section(admin_client, is_published=False)
    refused(admin_client.patch(f"{URL}/{section}", json={"is_published": True}))
    assert not is_public(section) and told == []
    ok(agree(admin_client, "PATCH", f"{URL}/{section}", json={"is_published": True, "body": "Six feet."}))
    refused(admin_client.patch(f"{URL}/{section}", json={"body": ""}))
    ok(admin_client.patch(f"{URL}/{section}", json={"body": "", "is_published": False}))


def _link(admin, section):
    ok(admin.patch(f"{URL}/{section}", json={"source_pdf_url": "https://example.com/a.pdf"}))


READABLE = {
    "a stored PDF": lambda admin, chapter, section: attach_pdf(section),
    "a linked PDF": lambda admin, chapter, section: _link(admin, section),
    "a section under it": lambda admin, chapter, section: make_section(admin, chapter, "1-1-1", parent_id=section),
    "being a heading": lambda admin, chapter, section: ok(admin.patch(f"{URL}/{section}", json={"node_type": "article"})),
}


@pytest.mark.parametrize("why", READABLE)
def test_what_stands_in_for_text(admin_client, why):
    chapter = make_chapter(admin_client)
    section = make_section(admin_client, chapter, is_published=False)
    READABLE[why](admin_client, chapter, section)
    ok(agree(admin_client, "PATCH", f"{URL}/{section}", json={"is_published": True}))
    assert is_public(section)


def test_an_empty_section_published_earlier_can_still_be_renamed(admin_client):
    section = make_section(admin_client)
    assert ok(admin_client.patch(f"{URL}/{section}", json={"title": "Fences"}))["title"] == "Fences"


def test_publishing_several_leaves_out_the_empty_ones_and_names_them(admin_client):
    chapter = make_chapter(admin_client)
    empty = make_section(admin_client, chapter, "1-1", is_published=False)
    full = make_section(admin_client, chapter, "1-2", body="Six feet.", is_published=False)
    done = ok(agree(admin_client, "POST", f"{URL}/bulk-action", json={"section_ids": [empty, full], "action": "publish"}))
    assert done["affected"] == 1
    assert [(f["id"], f["section_number"]) for f in done["failed"]] == [(empty, "1-1")]
    assert (is_public(empty), is_public(full)) == (False, True)
    # Hiding needs no text.
    assert ok(agree(admin_client, "POST", f"{URL}/bulk-action", json={"section_ids": [empty, full], "action": "unpublish"}))["failed"] == []


def test_adopting_no_text_does_not_publish_an_empty_section(admin_client):
    chapter, number = make_chapter(admin_client), uid()
    section = make_section(admin_client, chapter, number, is_published=False)
    agenda = make_agenda(admin_client, "Ordinance 7")
    item = f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}"
    ok(admin_client.patch(item, json={"minutes_action": "Passed"}))
    adopted = {"chapter_id": chapter, "section_number": number, "ordinance_number": "7", "is_published": True}
    refused(admin_client.post(f"{item}/adopt-to-code", json=adopted))
    assert not is_public(section)
    ok(agree(admin_client, "POST", f"{item}/adopt-to-code", json={**adopted, "body": "Six feet."}))
    assert is_public(section)


def test_a_change_can_be_saved_without_emailing_subscribers(admin_client, told):
    section = make_section(admin_client, body="Five feet.")
    told.clear()
    quiet = ok(admin_client.patch(f"{URL}/{section}", json={"body": "Six feet.", "notify_subscribers": False}))
    assert (quiet["body"], quiet["subscribers_emailed"], told) == ("Six feet.", False, [])
    loud = ok(admin_client.patch(f"{URL}/{section}", json={"body": "Seven feet."}))
    assert loud["subscribers_emailed"] is True and len(told) == 1
    # Nothing that residents see has changed, so there is nothing to tell.
    assert ok(admin_client.patch(f"{URL}/{section}", json={"sort_order": 4}))["subscribers_emailed"] is False
    assert len(told) == 1
