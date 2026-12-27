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

"""Editing and approval."""
"""What staff are told, and what stays confirmed, once an agenda is final."""

import pytest

from tests.support.agendas import finalize, get_agenda, make_agenda, patch_agenda
from tests.support.assistant import done, refused
from tests.support.complaints import audits
from tests.support.payments import ok
from tests.support.questions import agree


def test_every_refused_change_says_the_agenda_is_finalized(admin_client):
    agenda = make_agenda(admin_client)
    url = f"/api/agendas/{agenda['id']}/items"
    item = admin_client.post(url, json={"title": "Paving"}).json()["items"][0]["id"]
    finalize(admin_client, agenda["id"])
    for res in (agree(admin_client, "POST", url, json={"title": "Late"}), admin_client.delete(f"{url}/{item}")):
        assert res.status_code == 400
        assert res.json()["detail"] == "This agenda is finalized and cannot be changed. An administrator can reopen it."
    assert [i["id"] for i in get_agenda(admin_client, agenda["id"])["items"]] == [item]


@pytest.mark.parametrize("final", [False, True])
def test_removing_captions_asks_for_a_new_check_until_the_agenda_is_final(admin_client, final):
    agenda = make_agenda(admin_client)["id"]
    patch_agenda(admin_client, agenda, media_url="https://example.org/june.mp4", media_type="video")
    url = f"/api/agendas/{agenda}/captions"
    captions = b"WEBVTT\n\n00:00.000 --> 00:02.000\nGood evening\n"
    assert admin_client.post(url, files={"file": ("june.vtt", captions, "text/vtt")}).status_code == 200
    patch_agenda(admin_client, agenda, media_captions_confirmed=True)
    if final:
        finalize(admin_client, agenda)
    after = agree(admin_client, "DELETE", url).json()
    assert (after["media_captions_name"], after["media_captions_confirmed"]) == ("", final)


def test_only_a_change_to_a_final_agenda_is_in_its_history(admin_client):
    agenda = make_agenda(admin_client, "Budget")
    item = f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}"
    ok(admin_client.patch(item, json={"title": "Budget 2027"}))
    assert audits("agenda.item_amended") == []
    finalize(admin_client, agenda["id"])
    ok(admin_client.patch(item, json={"title": "The Budget"}))
    assert audits("agenda.item_amended") == [("admin", "agenda.item_amended", "agendas", str(agenda["id"]))]


def test_a_city_that_named_no_categories_has_none_that_are_final(api_client):
    from app.db import pool
    from app.modules.agendas.finality import final_category_names

    with pool.connection() as conn, conn.transaction(force_rollback=True):
        conn.execute("DELETE FROM agenda_preferences")
        assert final_category_names(conn) == []


KEPT = "This agenda is finalized, so its items keep their order and sections. An administrator can reopen it."


@pytest.fixture
def published(admin_client):
    agenda = make_agenda(admin_client, "Budget", "Parks")
    finalize(admin_client, agenda["id"])
    return get_agenda(admin_client, agenda["id"])


def _placed(client, agenda):
    return [(i["title"], i["section"]) for i in get_agenda(client, agenda["id"])["items"]]


@pytest.mark.parametrize("change", [{"position": 1}, {"direction": "up"}, {"section": "Consent"}, {"section": ""}])
def test_an_item_of_a_final_agenda_keeps_its_place(admin_client, published, change):
    before = _placed(admin_client, published)
    res = admin_client.patch(f"/api/agendas/{published['id']}/items/{published['items'][1]['id']}", json={"title": "New", **change})
    assert (res.status_code, res.json()["detail"]) == (400, KEPT)
    assert _placed(admin_client, published) == before


@pytest.mark.parametrize("change", [{"position": 1}, {"direction": "up"}, {"section": "Consent"}])
def test_an_item_of_a_draft_can_be_moved(admin_client, change):
    agenda = make_agenda(admin_client, "Budget", "Parks")
    before = _placed(admin_client, agenda)
    assert admin_client.patch(f"/api/agendas/{agenda['id']}/items/{agenda['items'][1]['id']}", json=change).status_code == 200
    assert _placed(admin_client, agenda) != before


def test_wording_can_be_corrected_on_the_screen_and_by_the_assistant(admin_client, published):
    """The assistant used to refuse this, and the screen used to allow it."""
    item = published["items"][0]["id"]
    screen = {"title": "Budget 2027", "section": " New Business "}  # The section it has already.
    assert admin_client.patch(f"/api/agendas/{published['id']}/items/{item}", json=screen).status_code == 200
    done("update_agenda_item", agenda_id=published["id"], item_id=item, description="Second reading")
    after = get_agenda(admin_client, published["id"])
    assert after["amended_at"]
    assert (after["items"][0]["title"], after["items"][0]["description"]) == ("Budget 2027", "Second reading")


def test_the_assistant_cannot_move_an_item_of_a_final_agenda(admin_client, published):
    before = _placed(admin_client, published)
    args = {"agenda_id": published["id"], "item_id": published["items"][0]["id"]}
    assert refused("update_agenda_item", section_name="Consent", **args) == KEPT
    assert _placed(admin_client, published) == before
