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

"""An upload answers with the accessibility check it was given, so the file is not sent again to be checked."""

import pytest

from tests.support.platform import blank_pdf
from tests.support.agendas import make_agenda
from tests.support.payments import ok
from tests.support.questions import agree


def _upload(client, url, *, reason=""):
    file = {"file": ("plan.pdf", blank_pdf(), "application/pdf")}
    return agree(client, "POST", url, files=file, reason=reason) if reason else client.post(url, files=file)


@pytest.fixture
def advisory(admin_client):
    """This city warns about files that fail the checks, and accepts them."""
    ok(admin_client.put("/api/pdf/settings", json={"publish_policy": "advisory"}))


def test_every_agenda_upload_says_how_the_file_did(admin_client, advisory):
    agenda = make_agenda(admin_client, "Contract")
    item = agenda["items"][0]["id"]
    attached = ok(_upload(admin_client, f"/api/agendas/{agenda['id']}/items/{item}/documents"), 201)
    packet = ok(_upload(admin_client, f"/api/agendas/{agenda['id']}/packet-pdf"))
    proposal = ok(admin_client.post("/api/agendas/council/submissions", json={"title": "Trail"}), 201)["id"]
    proposed = ok(_upload(admin_client, f"/api/agendas/council/submissions/{proposal}/documents"), 201)
    todo = ok(admin_client.post("/api/agendas/backlog", json={"title": "Later"}), 201)
    todo_id = next(i["id"] for i in (todo if isinstance(todo, list) else [todo]) if i["title"] == "Later")
    backlog = ok(_upload(admin_client, f"/api/agendas/backlog/{todo_id}/documents"), 201)
    [kept] = next(i["documents"] for i in backlog if i["id"] == todo_id)
    for answer in (attached, packet, proposed, kept):
        assert answer["upload_check"]["compliant"] is False
        assert answer["upload_check"]["reason"] == ""


def test_an_administrator_can_give_a_reason_to_attach_a_refused_file(admin_client):
    agenda = make_agenda(admin_client, "Contract")
    url = f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}/documents"
    asked = _upload(admin_client, url)
    assert asked.status_code == 409 and asked.json()["question"]["title"].startswith("Accept “plan.pdf” although")
    assert ok(_upload(admin_client, url, reason="Needed tonight"), 201)["upload_check"]["reason"] == "admin_override"
