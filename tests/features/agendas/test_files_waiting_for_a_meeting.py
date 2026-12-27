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

import io

import pytest

from tests.support.agendas import get_agenda, make_agenda
from tests.support.assistant import agreed
from tests.support.integrations import staff
from tests.support.payments import ok, sql
from tests.support.platform import PDF, stored
from tests.support.questions import agree

LATE = {"file": ("Late.txt", b"A late idea", "text/plain")}
BACKLOG, PROPOSALS = "/api/agendas/backlog", "/api/agendas/council/submissions"


def _file(name="Plan A.pdf"):
    return {"files": {"file": (name, PDF, "application/pdf")}, "reason": "Stand-in file for this test"}


def _backlog_file(admin):
    ok(admin.post(BACKLOG, json={"title": "Sidewalks"}), 201)
    item = sql("SELECT max(id) FROM agenda_items WHERE agenda_id IS NULL")[0]
    assert agree(admin, "POST", f"{BACKLOG}/{item}/documents", **_file()).status_code in (200, 201)
    return item, sql("SELECT max(id) FROM agenda_documents")[0]


def test_a_backlog_file_can_be_downloaded_and_deleted(admin_client):
    before = stored()
    item, file = _backlog_file(admin_client)
    res = admin_client.get(f"{BACKLOG}/documents/{file}/download")
    assert res.status_code == 200 and res.content.startswith(b"%PDF")
    assert res.headers["content-disposition"] == 'inline; filename="Plan_A.pdf"'
    assert admin_client.delete(f"{BACKLOG}/{item + 1}/documents/{file}").status_code == 404
    ok(agree(admin_client, "DELETE", f"{BACKLOG}/{item}/documents/{file}"))
    assert stored() == before
    assert admin_client.get(f"{BACKLOG}/documents/{file}/download").status_code == 404


def test_deleting_a_backlog_file_keeps_what_another_item_still_uses(admin_client):
    item, file = _backlog_file(admin_client)
    sql("INSERT INTO agenda_documents (agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key) "
        "SELECT agenda_item_id, 2, 'Copy', filename, content_type, size_bytes, sha256, object_key FROM agenda_documents WHERE id = %s", file)
    kept = stored()
    ok(agree(admin_client, "DELETE", f"{BACKLOG}/{item}/documents/{file}"))
    assert stored() == kept


def _keep_original(kind, number, name):
    """What a repair leaves behind: the file as it was received."""
    from app.storage import document_bucket, document_storage

    document_storage().put_object(document_bucket(), name, io.BytesIO(PDF), len(PDF))
    sql("INSERT INTO pdf_original_versions (source_type, source_id, object_key, sha256, size_bytes) VALUES (%s, %s, %s, '', 1)",
        kind, number, name)


def _meeting_file(admin):
    agenda = make_agenda(admin, "Paving")["id"]
    item = get_agenda(admin, agenda)["items"][0]["id"]
    assert agree(admin, "POST", f"/api/agendas/{agenda}/items/{item}/documents", **_file()).status_code in (200, 201)
    return f"/api/agendas/{agenda}/items/{item}", sql("SELECT max(id) FROM agenda_documents")[0]


@pytest.mark.parametrize("whole_item", [False, True])
@pytest.mark.parametrize("place", ["backlog", "meeting"])
def test_the_original_of_a_repaired_file_goes_with_the_file(admin_client, place, whole_item):
    before = stored()
    if place == "backlog":
        item, file = _backlog_file(admin_client)
        url = f"{BACKLOG}/{item}"
    else:
        url, file = _meeting_file(admin_client)
    _keep_original("agenda_document", file, "agendas/original.pdf")
    ok(agree(admin_client, "DELETE", url if whole_item else f"{url}/documents/{file}"))
    assert stored() == before
    assert sql("SELECT count(*) FROM pdf_original_versions")[0] == 0


@pytest.mark.parametrize("whole_item", [False, True])
def test_a_file_that_is_the_original_of_another_is_kept(admin_client, whole_item):
    url, file = _meeting_file(admin_client)
    other_url, other = _meeting_file(admin_client)
    key = sql("SELECT object_key FROM agenda_documents WHERE id = %s", file)[0]
    sql("INSERT INTO pdf_original_versions (source_type, source_id, object_key, sha256, size_bytes) "
        "VALUES ('agenda_document', %s, %s, '', 1)", other, key)
    ok(agree(admin_client, "DELETE", url if whole_item else f"{url}/documents/{file}"))
    assert key in stored()
    ok(agree(admin_client, "DELETE", f"{other_url}/documents/{other}"))
    assert key not in stored()


def test_the_assistant_removes_an_items_files_but_not_a_shared_one(admin_client):
    url, file = _meeting_file(admin_client)
    assert agree(admin_client, "POST", f"{url}/documents", **_file("Plan B.pdf")).status_code in (200, 201)
    shared = sql("SELECT object_key FROM agenda_documents WHERE id = %s", file)[0]
    own = sql("SELECT object_key FROM agenda_documents ORDER BY id DESC LIMIT 1")[0]
    _, other = _backlog_file(admin_client)
    sql("UPDATE agenda_documents SET object_key = %s WHERE id = %s", shared, other)
    agenda, item = url.split("/")[3], url.split("/")[5]
    agreed("delete_agenda_item", agenda_id=int(agenda), item_id=int(item))
    assert shared in stored() and own not in stored()


def test_deleting_a_backlog_item_keeps_a_file_another_item_uses(admin_client):
    first, file = _backlog_file(admin_client)
    second, other = _backlog_file(admin_client)
    key = sql("SELECT object_key FROM agenda_documents WHERE id = %s", file)[0]
    sql("UPDATE agenda_documents SET object_key = %s WHERE id = %s", key, other)
    ok(agree(admin_client, "DELETE", f"{BACKLOG}/{first}"))
    assert key in stored()


@pytest.mark.parametrize("kind", ["agenda_packet", "agenda_minutes"])
def test_the_originals_of_a_deleted_meetings_papers_are_removed(admin_client, kind):
    agenda = make_agenda(admin_client, "Paving")["id"]
    _keep_original(kind, agenda, "agendas/original.pdf")
    ok(agree(admin_client, "DELETE", f"/api/agendas/{agenda}"))
    assert "agendas/original.pdf" not in stored()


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
    assert ok(agree(member, "DELETE", f"{PROPOSALS}/{proposal}")) == {"status": "deleted"}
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
