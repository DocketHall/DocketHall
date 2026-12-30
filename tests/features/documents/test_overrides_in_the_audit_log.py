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
"""The Audit Log says that an administrator accepted a file that failed the checks: once, and only when the file was saved."""

import pytest

from app.db import pool
from app.modules.codification import import_saving
from tests.support.agendas import make_agenda
from tests.support.payments import ok, sql
from tests.support.platform import blank_pdf
from tests.support.questions import agree, question, yes

REASON = "Needed for tonight"


def _pdf(name):
    return {"file": (name, blank_pdf(), "application/pdf")}


def _overrides():
    with pool.connection() as conn:
        found = conn.execute(
            "SELECT target_type, target_id, summary FROM core_audit_log WHERE action = 'pdf.accessibility_override' ORDER BY id")
        return [tuple(row) for row in found.fetchall()]


@pytest.fixture
def agenda(admin_client):
    ok(admin_client.put("/api/pdf/settings", json={"publish_policy": "strict"}))
    sql("DELETE FROM core_audit_log WHERE action = 'pdf.accessibility_override'")
    return make_agenda(admin_client, "Contract")


def _notice(admin):
    return ok(agree(admin, "POST", "/api/notices", json={"title": "Water rates", "body": "Text"}), 201)["id"]


@pytest.mark.parametrize("kind", ["agenda_packet", "agenda_minutes", "notice"])
def test_an_override_is_logged_only_once_the_file_is_replaced(admin_client, agenda, kind):
    record = _notice(admin_client) if kind == "notice" else agenda["id"]
    url = {
        "agenda_packet": f"/api/agendas/{record}/packet-pdf",
        "agenda_minutes": f"/api/agendas/{record}/minutes-pdf",
        "notice": f"/api/notices/{record}/attachment",
    }[kind]
    ok(agree(admin_client, "POST", url, files=_pdf("old.pdf"), reason=REASON))
    first = (kind, str(record), f"Accepted “old.pdf”, which failed the accessibility checks: {REASON}")
    assert _overrides() == [first]

    accept = question(admin_client.post(url, files=_pdf("new.pdf")))
    assert accept["title"].startswith("Accept “new.pdf”")
    replace = question(admin_client.post(url, files=_pdf("new.pdf"), headers=yes(accept, REASON)))
    assert "old.pdf" in replace["title"] and _overrides() == [first], "Nothing was uploaded yet"

    ok(agree(admin_client, "POST", url, files=_pdf("new.pdf"), reason=REASON))
    assert _overrides() == [first, (kind, str(record), f"Accepted “new.pdf”, which failed the accessibility checks: {REASON}")]


def _newest(table):
    return str(sql(f"SELECT max(id) FROM {table}")[0])


def test_an_override_names_the_file_that_was_saved(admin_client, agenda):
    proposal = ok(admin_client.post("/api/agendas/council/submissions", json={"title": "Trail"}), 201)["id"]
    ok(admin_client.post("/api/agendas/backlog", json={"title": "Later"}), 201)
    later = sql("SELECT id FROM agenda_items WHERE agenda_id IS NULL AND title = 'Later' ORDER BY id DESC LIMIT 1")[0]
    record = ok(admin_client.post("/api/records", json={"title": "Water rates"}), 201)["id"]
    chapter = ok(admin_client.post("/api/codification/chapters", json={"code_prefix": "9OA", "title": "Water"}), 201)["id"]
    section = ok(agree(admin_client, "POST", "/api/codification/sections", json={"chapter_id": chapter, "section_number": "901-1", "title": "Rates"}), 201)["id"]
    places = [
        (f"/api/agendas/backlog/{later}/documents", "agenda_document", "agenda_documents"),
        (f"/api/agendas/council/submissions/{proposal}/documents", "council_submission_document", "council_submission_documents"),
        (f"/api/records/{record}/files", "record", "repository_files"),
        (f"/api/codification/sections/{section}/pdf", "codification", "code_sections"),
    ]
    for url, kind, table in places:
        sql("DELETE FROM core_audit_log WHERE action = 'pdf.accessibility_override'")
        res = agree(admin_client, "POST", url, files=_pdf("plan.pdf"), reason=REASON)
        assert res.is_success, res.text
        assert [row[:2] for row in _overrides()] == [(kind, _newest(table))], url

    # Draft agenda uploads defer the strict check until publishing.
    sql("DELETE FROM core_audit_log WHERE action = 'pdf.accessibility_override'")
    draft_up = admin_client.post(f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}/documents", files=_pdf("plan.pdf"))
    assert draft_up.status_code == 201, draft_up.text
    assert draft_up.json()["upload_check"]["reason"] == "needs_fix_before_publish"
    doc_id = _newest("agenda_documents")
    assert _overrides() == []
    pub = agree(admin_client, "PATCH", f"/api/agendas/{agenda['id']}", json={"status": "Finalized Agendas"}, reason=REASON)
    assert pub.status_code == 200, pub.text
    assert [row[:2] for row in _overrides()] == [("agenda_document", doc_id)]


def test_a_file_that_needs_no_override_logs_none(admin_client, agenda):
    ok(admin_client.put("/api/pdf/settings", json={"publish_policy": "advisory"}))
    ok(admin_client.post(f"/api/agendas/{agenda['id']}/packet-pdf", files=_pdf("plan.pdf")))
    assert _overrides() == []


@pytest.mark.parametrize(("reason", "logged"), [("", 0), (REASON, 1)])
def test_an_import_logs_the_reason_for_each_file_it_attached(admin_client, agenda, reason, logged):
    chapter = ok(admin_client.post("/api/codification/chapters", json={"code_prefix": f"9O{logged}", "title": "Water"}), 201)["id"]
    made = agree(admin_client, "POST", "/api/codification/sections", json={"chapter_id": chapter, "section_number": f"90{logged}-1", "title": "Rates"})
    section = ok(made, 201)["id"]
    stats = {
        "_pdf_by_ref": {"a": ("rates.pdf", blank_pdf())}, "_failing_pdfs_reason": reason, "_stage_pdf": lambda *_: "codification/x.pdf", "_old_keys": [],
    }
    with pool.connection() as conn:
        problem = import_saving._attach_source_pdf(conn, section, "1", "a", "", {"role": "admin", "username": "admin"}, stats)
    assert bool(problem) is not bool(logged), problem
    assert [row[:2] for row in _overrides()] == [("codification", str(section))] * logged
