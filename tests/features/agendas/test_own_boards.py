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
"""People who manage the agendas of some boards only. The Parks Committee is theirs, and the City Council is not."""

import pytest

from tests.support.agendas import finalize, make_agenda
from tests.support.integrations import audits, staff
from tests.support.payments import ok, sql
from tests.support.platform import operations
from tests.support.questions import agree

URL = "/api/agendas"
PARKS, COUNCIL = "Parks Committee", "City Council"
# Of an agenda of their own, what touches something that the boards share.
SHARED = {
    "DELETE /api/agendas/{agenda_id}", "POST /api/agendas/{agenda_id}/save-template",
    "POST /api/agendas/{agenda_id}/items/{item_id}/move-to-backlog",
    "POST /api/agendas/{agenda_id}/items/{item_id}/adopt-to-code", "POST /api/agendas/{agenda_id}/items/{item_id}/archive-to-records",
}


@pytest.fixture()
def secretary(admin_client):
    bodies = ok(admin_client.get(f"{URL}/preferences"))["bodies"]
    ok(admin_client.put(f"{URL}/preferences", json={"bodies": [*{*bodies, PARKS, COUNCIL}]}))
    client, colleague = staff("agendas.own_boards"), staff("agendas.own_boards")
    client.colleague_id = colleague.user_id
    ok(admin_client.put(f"{URL}/board-editors/{colleague.user_id}", json={"boards": [COUNCIL]}))
    ok(admin_client.put(f"{URL}/board-editors/{client.user_id}", json={"boards": [PARKS]}))
    return client


@pytest.fixture()
def parks(admin_client):
    return make_agenda(admin_client, "Benches", body=PARKS)


@pytest.fixture()
def council(admin_client):
    return make_agenda(admin_client, "Budget", body=COUNCIL)


def refused(res):
    assert res.status_code == 403, res.text
    assert "only the agendas of your own boards" in res.text


def _asked(client, op, agenda):
    path = op.path.replace("{agenda_id}", str(agenda["id"])).replace("{item_id}", str(agenda["items"][0]["id"]))
    for name in ("doc_id", "motion_id", "comment_id", "speaker_id"):
        path = path.replace(f"{{{name}}}", "999999")
    body = {"note": "Ask"} if path.endswith("/my-note") else {}  # without a note it says that one is missing, whosever agenda it is
    return client.request(op.method, path, json=body if op.method in ("POST", "PUT", "PATCH") else None).status_code


def test_every_route_of_an_agenda_asks_whose_it_is(api_app, secretary, parks, council):
    """Also a route that is added later: it is refused for the council's agenda, or it is not in this list."""
    of_one = [op for op in operations(api_app, "GET", "POST", "PUT", "PATCH", "DELETE") if op.path.startswith(f"{URL}/{{agenda_id}}")]
    assert len(of_one) > 40
    let_in = {op.name for op in of_one if _asked(secretary, op, council) not in (403, 404)}
    assert let_in == set()
    kept_out = {op.name for op in of_one if _asked(secretary, op, parks) == 403}
    assert kept_out == SHARED


def test_without_a_board_the_permission_opens_no_agenda(admin_client, parks):
    nobody = staff("agendas.own_boards")
    assert ok(nobody.get(URL)) == [] and ok(nobody.get(f"{URL}/preferences"))["bodies"] == []
    refused(nobody.get(f"{URL}/{parks['id']}"))
    refused(nobody.post(URL, json={"title": "Meeting", "body": "", "meeting_date": "2040-01-01"}))
    # The boards alone open nothing either, once the permission is gone.
    sql("INSERT INTO agenda_board_editors (user_id, body) VALUES (%s, %s) RETURNING 1", (clerk := staff("calendar.manage")).user_id, PARKS)
    assert clerk.get(f"{URL}/{parks['id']}").status_code == 403


def test_they_see_only_what_is_of_their_boards(admin_client, secretary, parks, council):
    ok(admin_client.post(f"{URL}/{council['id']}/save-template", json={"name": "Council"}), 201)
    ok(admin_client.post(f"{URL}/{parks['id']}/save-template", json={"name": "Parks"}), 201)
    assert {a["body"] for a in ok(secretary.get(URL))} == {PARKS}
    assert {a["body"] for a in ok(admin_client.get(URL))} >= {PARKS, COUNCIL}
    prefs = ok(secretary.get(f"{URL}/preferences"))
    assert (prefs["bodies"], prefs["proposal_bodies"]) == ([PARKS], [])
    names = {t["name"] for t in ok(secretary.get(f"{URL}/templates"))}
    assert "Parks" in names and "Council" not in names
    for address in ("next-meeting", "council-members"):
        ok(secretary.get(f"{URL}/{address}", params={"body": PARKS}))
        refused(secretary.get(f"{URL}/{address}", params={"body": COUNCIL}))


def test_they_start_agendas_for_their_boards_only(secretary, council):
    made = make_agenda(secretary, "Trees", body=PARKS)
    meeting = {"title": "Meeting", "meeting_date": "2040-01-01"}
    refused(secretary.post(URL, json={**meeting, "body": COUNCIL}))
    refused(secretary.post(f"{URL}/next-meeting", json={**meeting, "body": COUNCIL}))
    refused(secretary.patch(f"{URL}/{made['id']}", json={"body": COUNCIL}))
    ok(secretary.patch(f"{URL}/{made['id']}", json={"body": PARKS, "title": "Trees"}))


def test_nothing_goes_to_the_agenda_of_another_board(admin_client, secretary, parks, council):
    item = parks["items"][0]["id"]
    for copied in (True, False):
        refused(secretary.post(f"{URL}/{parks['id']}/items/{item}/move", json={"target_agenda_id": council["id"], "copy": copied}))
        refused(secretary.post(f"{URL}/{parks['id']}/sections/move", json={"section": "New Business", "target_agenda_id": council["id"], "copy": copied}))
    refused(secretary.post(f"{URL}/{parks['id']}/minutes/send-for-approval", json={"target_agenda_id": council["id"]}))
    assert len(ok(admin_client.get(f"{URL}/{council['id']}"))["items"]) == 1
    another = make_agenda(admin_client, body=PARKS)
    ok(secretary.post(f"{URL}/{parks['id']}/items/{item}/move", json={"target_agenda_id": another["id"]}))


def test_records_of_another_agenda_are_not_reached_through_their_own(secretary, parks, council):
    theirs = council["items"][0]["id"]
    for method, rest, body in (
        ("PATCH", f"items/{theirs}", {"title": "Changed"}), ("DELETE", f"items/{theirs}", None),
        ("POST", f"items/{theirs}/motions", {"motion": "Changed"}), ("POST", f"items/{theirs}/text-documents", {"title": "Note", "content": "Text"}),
        ("POST", f"items/{theirs}/generate-document", {"title": "Note", "body": "Text"}),
        ("POST", "shared-vote", {"item_ids": [parks["items"][0]["id"], theirs], "minutes_action": "Passed"}),
        ("POST", "items/reorder", {"item_ids": [theirs]}), ("PATCH", "live-board", {"live_item_id": theirs}),
    ):
        res = secretary.request(method, f"{URL}/{parks['id']}/{rest}", json=body)
        assert res.status_code in (400, 404), (rest, res.text)
    assert sql("SELECT title, agenda_id FROM agenda_items WHERE id = %s", theirs) == ("Budget", council["id"])


def test_they_publish_their_own_agenda_and_read_published_ones_of_others(admin_client, secretary, parks, council):
    finalize(secretary, parks["id"])
    assert parks["id"] in {a["id"] for a in ok(secretary.get(f"{URL}/council"))}
    assert secretary.get(f"{URL}/{council['id']}/packet.pdf").status_code == 403
    finalize(admin_client, council["id"])
    assert secretary.get(f"{URL}/{council['id']}/packet.pdf?summary=1").content.startswith(b"%PDF")
    refused(secretary.get(f"{URL}/{council['id']}"))


def test_staff_choose_the_boards(admin_client, secretary):
    url = f"{URL}/board-editors/{secretary.user_id}"
    boards = {p["id"]: p["boards"] for p in ok(admin_client.get(f"{URL}/board-editors"))}
    assert (boards[secretary.user_id], boards[secretary.colleague_id]) == ([PARKS], [COUNCIL])
    assert ok(admin_client.put(url, json={"boards": [COUNCIL, PARKS, COUNCIL]}))["boards"] == [COUNCIL, PARKS]
    assert admin_client.put(url, json={"boards": ["Chess Club"]}).status_code == 400
    assert admin_client.put(f"{URL}/board-editors/{staff('agendas.view').user_id}", json={"boards": [PARKS]}).status_code == 404
    assert secretary.put(url, json={"boards": []}).status_code == 403
    ok(admin_client.put(url, json={"boards": []}))
    assert ok(secretary.get(URL)) == []
    assert ("admin", "agenda.board_editor_changed", "agenda_board_editors", str(secretary.user_id)) in audits("agenda.board_editor")


def test_a_board_that_was_removed_can_stay_or_go(admin_client, secretary):
    others = [b for b in ok(admin_client.get(f"{URL}/preferences"))["bodies"] if b != PARKS]
    ok(agree(admin_client, "PUT", f"{URL}/preferences", json={"bodies": others}))
    url = f"{URL}/board-editors/{secretary.user_id}"
    assert ok(admin_client.put(url, json={"boards": [PARKS, COUNCIL]}))["boards"] == [COUNCIL, PARKS]
    ok(admin_client.put(url, json={"boards": [COUNCIL]}))
    assert admin_client.put(url, json={"boards": [PARKS]}).status_code == 400


def test_the_menu_shows_them_only_their_agendas(secretary):
    agendas = next(m for m in ok(secretary.get("/api/modules"))["modules"] if m["id"] == "agendas")
    shown = [item["section"] for group in agendas["nav_groups"] for item in group["items"]]
    assert shown == ["agendas", "finalized-agendas", "decisions"]
