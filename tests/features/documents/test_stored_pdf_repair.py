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

"""Repairing a stored PDF: only the city's own files, only reasonable sizes, and never a finalized agenda's."""

import io

import pytest

from app import storage
from tests.support.agendas import finalize, make_agenda
from tests.support.integrations import during, stored
from tests.support.payments import ok, sql
from tests.support.questions import agree

AUDIT = "/api/pdf/audit"
FINALIZE = "UPDATE agendas SET status = 'Finalized Agendas', finalized_at = now() WHERE id = %s"


def text_pdf(text="Water rates") -> bytes:
    from reportlab.pdfgen import canvas

    out = io.BytesIO()
    page = canvas.Canvas(out)
    page.drawString(72, 720, text)
    page.save()
    return out.getvalue()


def make_notice(admin) -> int:
    number = ok(agree(admin, "POST", "/api/notices", json={"title": "Hearing", "body": "Text"}), 201)["id"]
    ok(admin.post(f"/api/notices/{number}/attachment", files={"file": ("a.pdf", text_pdf(), "application/pdf")}, data={"override_reason": "A test"}))
    return number


def repair(client, kind, number):
    return client.post(f"{AUDIT}/remediate", json={"source_type": kind, "source_id": number, "run_ocr": False})


def upload(admin, agenda, kind):
    if kind == "agenda_document":
        item = agenda["items"][0]["id"]
        ok(admin.post(f"/api/agendas/{agenda['id']}/items/{item}/documents", files={"file": ("a.pdf", text_pdf(), "application/pdf")},
                      data={"override_reason": "A test"}), 201)
        return sql("SELECT max(id) FROM agenda_documents")[0]
    part = kind.removeprefix("agenda_")
    ok(admin.post(f"/api/agendas/{agenda['id']}/{part}-pdf", files={"file": ("a.pdf", text_pdf(), "application/pdf")}, data={"override_reason": "A test"}))
    return agenda["id"]


AGENDA_FILES = ["agenda_packet", "agenda_minutes", "agenda_document"]


@pytest.mark.parametrize("kind", AGENDA_FILES)
def test_the_files_of_a_finalized_agenda_stay_as_they_are(admin_client, kind):
    agenda = make_agenda(admin_client, "Budget")
    number = upload(admin_client, agenda, kind)
    ok(repair(admin_client, kind, number))
    finalize(admin_client, agenda["id"])
    files = stored()
    refused = repair(admin_client, kind, number)
    assert refused.status_code == 400 and "finalized" in refused.json()["detail"]
    assert stored() == files


def test_an_agenda_finalized_during_the_repair_keeps_its_file(admin_client, monkeypatch):
    from app.pdf_accessibility import remediate as pdf_remediate

    agenda = make_agenda(admin_client, "Budget")
    upload(admin_client, agenda, "agenda_packet")
    files, real = stored(), pdf_remediate.remediate_pdf_bytes

    def slow(*args, **kwargs):
        sql(FINALIZE, agenda["id"])
        return real(*args, **kwargs)

    monkeypatch.setattr(pdf_remediate, "remediate_pdf_bytes", slow)
    assert repair(admin_client, "agenda_packet", agenda["id"]).status_code == 400
    assert stored() == files


def test_a_repair_waits_for_someone_finalizing_the_agenda(admin_client):
    agenda = make_agenda(admin_client, "Budget")
    number = upload(admin_client, agenda, "agenda_document")
    [res] = during(FINALIZE, (agenda["id"],), lambda: repair(admin_client, "agenda_document", number))
    assert res.status_code == 400


@pytest.fixture()
def endless_file(monkeypatch):
    """Storage holds a file without an end. Returns how much was asked for each time."""
    asked = []

    class Endless:
        def read(self, size=-1):
            asked.append(size)
            return b"%PDF-" + b"x" * (size - 5 if size > 0 else 5000)

        def close(self):
            pass

    monkeypatch.setattr("app.pdf_accessibility.stored_files.MAX_PDF_BYTES", 1000)
    monkeypatch.setattr("app.storage.get_object_or_404", lambda *_, **__: Endless())
    return asked


@pytest.mark.parametrize("use", ["repair", "html"])
def test_a_stored_file_is_read_only_up_to_the_limit(admin_client, endless_file, use):
    number = make_notice(admin_client)
    sql("INSERT INTO pdf_original_versions (source_type, source_id, object_key, sha256, size_bytes) VALUES ('notice', %s, 'notices/a.pdf', '', 1)", number)
    res = repair(admin_client, "notice", number) if use == "repair" else admin_client.get(f"{AUDIT}/notice/{number}/{use}")
    assert res.status_code == 413
    assert endless_file == [1001]


@pytest.mark.parametrize("use", ["file", "original"])
@pytest.mark.parametrize(("size", "status"), [(1000, 200), (1001, 413)])
def test_a_stored_file_over_the_limit_is_not_sent(admin_client, monkeypatch, use, size, status):
    number = make_notice(admin_client)
    key = sql("SELECT attachment_key FROM city_notices WHERE id = %s", number)[0]
    sql("INSERT INTO pdf_original_versions (source_type, source_id, object_key, sha256, size_bytes) VALUES ('notice', %s, %s, '', 1)", number, key)
    storage.document_storage().put_object(storage.document_bucket(), key, io.BytesIO(b"x" * size), length=size)
    monkeypatch.setattr("app.pdf_accessibility.stored_files.MAX_PDF_BYTES", 1000)
    assert admin_client.get(f"{AUDIT}/notice/{number}/{use}").status_code == status


def test_the_audit_reads_files_only_up_to_the_limit(admin_client, endless_file):
    make_notice(admin_client)
    [item] = ok(admin_client.get(AUDIT))["items"]
    assert "exceeds" in item["checks"][0]["detail"]
    assert endless_file == [1001]


def test_another_citys_file_is_never_opened(admin_client, monkeypatch):
    number, asked = make_notice(admin_client), []
    other = "tenants/oakridge/notices/a.pdf"
    sql("UPDATE city_notices SET attachment_key = %s WHERE id = %s", other, number)
    sql("INSERT INTO pdf_original_versions (source_type, source_id, object_key, sha256, size_bytes) VALUES ('notice', %s, %s, '', 1)", number, other)
    monkeypatch.setattr("app.pdf_accessibility.stored_files.read_bounded_storage_pdf", lambda *args: asked.append(args) or text_pdf())
    assert repair(admin_client, "notice", number).status_code == 404
    for use in ("file", "html", "original"):
        assert admin_client.get(f"{AUDIT}/notice/{number}/{use}").status_code == 404
    assert ok(admin_client.get(AUDIT))["items"] == []
    assert asked == []


@pytest.mark.parametrize(("change", "error"), [
    ("ALTER TABLE agenda_documents RENAME TO not_installed", None),
    ("ALTER TABLE agenda_documents RENAME COLUMN object_key TO renamed", "UndefinedColumn"),
])
def test_the_audit_skips_a_module_that_was_never_installed_but_no_other_problem(admin_client, change, error):
    from app.db import pool
    from app.pdf_accessibility.stored_audit import _collect_audit_targets
    from psycopg import errors

    number = make_notice(admin_client)
    with pool.connection() as conn, conn.transaction(force_rollback=True):
        conn.execute(change)
        if error:
            with pytest.raises(getattr(errors, error)):
                _collect_audit_targets(conn)
        else:
            assert [t["source_id"] for t in _collect_audit_targets(conn)] == [number]
