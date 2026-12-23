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
"""Files on backlog items and on proposals from council members."""

import pytest

from tests.support.agendas import get_agenda, make_agenda
from tests.support.integrations import staff
from tests.support.payments import ok, sql
from tests.support.platform import PDF, stored

LATE = {"file": ("Late.txt", b"A late idea", "text/plain")}
BACKLOG, PROPOSALS = "/api/agendas/backlog", "/api/agendas/council/submissions"


def _file(name="Plan A.pdf"):
    return {"files": {"file": (name, PDF, "application/pdf")}, "data": {"override_reason": "Stand-in file for this test"}}


def _backlog_file(admin):
    ok(admin.post(BACKLOG, json={"title": "Sidewalks"}), 201)
    item = sql("SELECT max(id) FROM agenda_items WHERE agenda_id IS NULL")[0]
    assert admin.post(f"{BACKLOG}/{item}/documents", **_file()).status_code in (200, 201)
    return item, sql("SELECT max(id) FROM agenda_documents")[0]


def test_a_backlog_file_can_be_downloaded_and_deleted(admin_client):
    before = stored()
    item, file = _backlog_file(admin_client)
    res = admin_client.get(f"{BACKLOG}/documents/{file}/download")
    assert res.status_code == 200 and res.content.startswith(b"%PDF")
    assert res.headers["content-disposition"] == 'inline; filename="Plan_A.pdf"'
    assert admin_client.delete(f"{BACKLOG}/{item + 1}/documents/{file}").status_code == 404
    ok(admin_client.delete(f"{BACKLOG}/{item}/documents/{file}"))
    assert stored() == before
    assert admin_client.get(f"{BACKLOG}/documents/{file}/download").status_code == 404


def test_deleting_a_backlog_file_keeps_what_another_item_still_uses(admin_client):
    item, file = _backlog_file(admin_client)
    sql("INSERT INTO agenda_documents (agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key) "
        "SELECT agenda_item_id, 2, 'Copy', filename, content_type, size_bytes, sha256, object_key FROM agenda_documents WHERE id = %s", file)
    kept = stored()
    ok(admin_client.delete(f"{BACKLOG}/{item}/documents/{file}"))
    assert stored() == kept


@pytest.fixture()
def member(api_client):
    return staff(role="council_member")


def _propose(member):
    proposal = ok(member.post(PROPOSALS, json={"title": "Crosswalk"}), 201)["id"]
    ok(member.post(f"{PROPOSALS}/{proposal}/documents", files={"file": ("Idea.txt", b"An idea", "text/plain")}), 201)
    return proposal


def test_a_member_can_withdraw_a_proposal_with_its_files(member):
    before = stored()
    proposal = _propose(member)
    assert stored() != before
    assert staff(role="council_member").delete(f"{PROPOSALS}/{proposal}").status_code == 403
    assert ok(member.delete(f"{PROPOSALS}/{proposal}")) == {"status": "deleted"}
    assert stored() == before
    assert ok(member.get(PROPOSALS)) == []


def _late_file(admin, member):
    """A file the member adds after the proposal was accepted onto an agenda."""
    proposal = _propose(member)
    agenda = make_agenda(admin)["id"]
    ok(admin.post(f"{PROPOSALS}/{proposal}/accept", json={"agenda_id": agenda}))
    ok(member.post(f"{PROPOSALS}/{proposal}/documents", files=LATE), 201)
    late = sql("SELECT max(id) FROM council_submission_documents")[0]
    return f"{PROPOSALS}/{proposal}/documents/{late}", proposal, agenda


def _names(admin, agenda):
    return [d["filename"] for item in get_agenda(admin, agenda)["items"] for d in item["documents"]]


@pytest.mark.parametrize("decision", ["approve", "decline"])
def test_a_late_file_reaches_the_agenda_only_when_staff_approve_it(admin_client, member, decision):
    url, proposal, agenda = _late_file(admin_client, member)
    assert "Late.txt" not in _names(admin_client, agenda)
    assert member.post(f"{url}/{decision}").status_code == 403
    assert ok(admin_client.post(f"{url}/{decision}"))["status"] == {"approve": "approved", "decline": "declined"}[decision]
    assert ("Late.txt" in _names(admin_client, agenda)) is (decision == "approve")
    assert admin_client.post(f"{url}/{decision}").status_code == 400
    assert member.delete(f"{PROPOSALS}/{proposal}").status_code == 400
