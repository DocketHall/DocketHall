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

"""Remediation."""

from __future__ import annotations

import asyncio
import base64
import io
import shutil
import sys
import threading
import unittest
from contextlib import nullcontext
from unittest import mock
from unittest.mock import MagicMock, patch

import pymupdf
import pytest
from app.pdf_accessibility import companions as pdf_companions, remediate as pdf_remediate, stored_audit, stored_files
from app.pdf import ocr
from app.db import pool
from fastapi import HTTPException
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfWriter
from reportlab.pdfgen import canvas

from tests.support.rows import row
from tests.support.paths import REPO
from tests.support.questions import agree
from tests.support.two_editors import opened


def _make_bare_pdf(pages: list[str]) -> bytes:
    """Generate a multi-page PDF with selectable text but no Title, Lang, DisplayDocTitle, or Outlines."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for text in pages:
        c.drawString(72, 720, text)
        c.showPage()
    c.save()
    return buf.getvalue()

def scanned_pdf(*pages: str) -> bytes:
    font = ImageFont.load_default(size=30)
    images = []
    for text in pages:
        img = Image.new("RGB", (1100, 600), "white")
        ImageDraw.Draw(img).text((50, 80), text, fill="black", font=font)
        images.append(img)
    buf = io.BytesIO()
    images[0].save(buf, format="PDF", save_all=True, append_images=images[1:], resolution=130)
    return buf.getvalue()

def pdf_text(raw: bytes) -> list[str]:
    with pymupdf.open(stream=raw, filetype="pdf") as doc:
        return [page.get_text() for page in doc]

def fake_extract(text, unread=()):
    return lambda *a, **kw: {"pages_text": [text], "unread_pages": list(unread), "warnings": []}

def text_pdf(text: str, lang: str = "") -> bytes:
    doc = pymupdf.open()
    doc.new_page().insert_text((60, 80), text)
    if lang:
        doc.set_language(lang)
    return doc.tobytes()

REASON = "Test upload of an untagged file"

CHECKLIST = {
    "numbers_dates_checked": True, "headings_tables_order_checked": True, "alt_text_checked": True,
    "keep_pdf_reason": "Signed original that cannot be re-created",
}

def attach(client, notice_id, pdf):
    res = agree(
        client, "POST", f"/api/notices/{notice_id}/attachment",
        files={"file": ("notice.pdf", pdf, "application/pdf")},
        reason=REASON,
    )
    assert res.status_code == 200, res.text

@pytest.fixture
def notice(admin_client):
    res = agree(admin_client, "POST",
        "/api/notices",
        json={"title": "Hearing", "category": "public_notice", "body": "Hearing.", "is_published": True},
    )
    assert res.status_code in (200, 201), res.text
    nid = res.json()["id"]
    attach(admin_client, nid, text_pdf("The hearing on water rates is on March 3."))
    yield nid
    with pool.connection() as conn:
        conn.execute("DELETE FROM accessible_html_companions WHERE source_type = 'notice' AND source_id = %s", (nid,))
    agree(admin_client, "DELETE", f"/api/notices/{nid}")

def companion(nid):
    with pool.connection() as conn:
        return conn.execute(
            "SELECT status, source_sha256, source_object_key FROM accessible_html_companions "
            "WHERE source_type = 'notice' AND source_id = %s",
            (nid,),
        ).fetchone()

def save(client, nid, **extra):
    return client.put(f"/api/pdf/companions/notice/{nid}", json={"title": "Hearing", "html_content": "<p>March 3</p>", **extra})

def approve(client, nid, read=None, **extra):
    """`read` is the version that the reviewer has open."""
    return client.post(f"/api/pdf/companions/notice/{nid}/approve", json={**CHECKLIST, **extra}, headers=opened(read or {}))

REPO_ROOT = REPO

API_ROOT = REPO_ROOT / "api"


def test_pdf_remediate_and_accessible_html(admin_client):
    raw_pdf = _make_bare_pdf([
        "Page one municipal budget overview with sufficient selectable text.",
        "Page two capital projects summary with sufficient selectable text.",
    ])

    res = agree(admin_client, "POST",
        "/api/pdf/remediate",
        data={"title": "Annual Budget 2026", "language": "en-US", "run_ocr": "false"},
        files={"file": ("budget.pdf", raw_pdf, "application/pdf")},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["after"]["score"] > body["before"]["score"]
    after_checks = {c["id"]: c["status"] for c in body["after"]["checks"]}
    assert after_checks["title"] == "pass"
    assert after_checks["language"] == "pass"
    assert after_checks["bookmarks"] == "warn"  # page numbers are not made into bookmarks
    assert after_checks["text"] == "pass"
    decoded = base64.b64decode(body["pdf_base64"])
    assert decoded.startswith(b"%PDF-")

    html_res = admin_client.post(
        "/api/pdf/accessible-html",
        data={"title": "Annual Budget 2026"},
        files={"file": ("budget.pdf", raw_pdf, "application/pdf")},
    )
    assert html_res.status_code == 200, html_res.text
    html_body = html_res.json()
    assert html_body["page_count"] == 2
    assert "Annual Budget 2026" in html_body["html"]
    assert "municipal budget overview" in html_body["html"]


def test_site_wide_pdf_audit_and_in_place_remediation(admin_client, applicant_client, anon_client):
    assert anon_client.get("/api/pdf/audit").status_code == 401
    assert applicant_client.get("/api/pdf/audit").status_code == 403

    # Create a city notice and attach a bare PDF lacking accessibility metadata
    notice = agree(admin_client, "POST",
        "/api/notices",
        json={
            "title": "Public Hearing Water Rates",
            "category": "public_notice",
            "body": "Notice of public hearing.",
            "is_published": True,
        },
    )
    assert notice.status_code in (200, 201), notice.text
    nid = notice.json()["id"]

    bare = _make_bare_pdf(["Public hearing notice regarding municipal water rates and schedule."])
    blocked = admin_client.post(
        f"/api/notices/{nid}/attachment",
        files={"file": ("hearing_notice.pdf", bare, "application/pdf")},
    )
    assert blocked.status_code == 409, blocked.text

    att = agree(
        admin_client, "POST",
        f"/api/notices/{nid}/attachment",
        files={"file": ("hearing_notice.pdf", bare, "application/pdf")},
        reason="Uploading bare PDF for remediation test",
    )
    assert att.status_code == 200, att.text

    audit = admin_client.get("/api/pdf/audit?module=City+Notices")
    assert audit.status_code == 200, audit.text
    items = [it for it in audit.json()["items"] if it["source_type"] == "notice" and it["source_id"] == nid]
    assert len(items) == 1
    before_score = items[0]["score"]

    rem = agree(
        admin_client, "POST", "/api/pdf/audit/remediate",
        json={"source_type": "notice", "source_id": nid, "title": "Public Hearing Water Rates", "run_ocr": False},
    )
    assert rem.status_code == 200, rem.text
    assert rem.json()["after"]["score"] > before_score

    html_view = admin_client.get(f"/api/pdf/audit/notice/{nid}/html")
    assert html_view.status_code == 200, html_view.text
    assert "municipal water rates" in html_view.json()["html"]


# ------------------------------------------------------------------ remediation
@pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract binary not installed")
def test_remediation_makes_every_scanned_page_searchable(admin_client):
    import base64

    pdf = scanned_pdf("Budget hearing notice", "Sidewalk repair notice", "Library closing notice")
    res = admin_client.post("/api/pdf/remediate", files={"file": ("scan.pdf", pdf, "application/pdf")})
    assert res.status_code == 200, res.text
    pages = pdf_text(base64.b64decode(res.json()["pdf_base64"]))
    assert "Budget" in pages[0] and "Sidewalk" in pages[1] and "Library" in pages[2]
    assert any("pages 1-3" in a for a in res.json()["actions_taken"])


def test_long_ocr_text_is_shrunk_to_fit_and_never_dropped(monkeypatch):
    text = " ".join(f"word{n}" for n in range(3000))
    monkeypatch.setattr(pdf_remediate, "extract_pdf_document", fake_extract(text))
    out, added, missing = pdf_remediate._apply_ocr_text_layer(scanned_pdf("x"))
    assert (added, missing) == ([1], [])
    assert "word0" in pdf_text(out)[0] and "word2999" in pdf_text(out)[0]


def test_ocr_layer_is_not_claimed_when_text_cannot_be_added(monkeypatch):
    monkeypatch.setattr(pdf_remediate, "extract_pdf_document", fake_extract("word " * 200_000))
    _, _, _, actions = pdf_remediate.remediate_pdf_bytes(scanned_pdf("x"))
    assert not any("Added searchable" in a for a in actions)
    assert any("Page 1 still has no readable text" in a for a in actions)


def test_remediation_keeps_the_documents_own_language():
    from pypdf import PdfReader

    def lang(raw, **kw):
        out = pdf_remediate.remediate_pdf_bytes(raw, run_ocr=False, **kw)[0]
        return PdfReader(io.BytesIO(out)).root_object.get("/Lang")

    spanish = text_pdf("Aviso de audiencia", lang="es")
    declared = PdfReader(io.BytesIO(spanish)).root_object["/Lang"]
    assert declared.lower().startswith("es")
    assert lang(spanish) == declared
    assert lang(text_pdf("Hearing")) is None  # not guessed
    assert lang(spanish, language="fr") == "fr"


def test_remediation_does_not_strip_tags():
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import BooleanObject, DictionaryObject, NameObject

    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(text_pdf("Tagged document"))))
    writer._root_object[NameObject("/MarkInfo")] = DictionaryObject({NameObject("/Marked"): BooleanObject(True)})
    writer._root_object[NameObject("/StructTreeRoot")] = DictionaryObject({NameObject("/Type"): NameObject("/StructTreeRoot")})
    buf = io.BytesIO()
    writer.write(buf)
    _, before, after, _ = pdf_remediate.remediate_pdf_bytes(buf.getvalue(), title="Tagged", run_ocr=False)
    assert before["is_tagged"] and after["is_tagged"]


# ------------------------------------------------------------------ accessible versions
def test_replacing_a_pdf_retires_its_accessible_version(admin_client, anon_client, notice):
    view = admin_client.get(f"/api/pdf/audit/notice/{notice}/html").json()
    # A client-supplied object key is not trusted
    saved = save(admin_client, notice, source_sha256=view["source_sha256"], source_object_key="made/up.pdf")
    assert saved.status_code == 200, saved.text
    assert companion(notice)[1] == view["source_sha256"]
    assert companion(notice)[2] != "made/up.pdf"
    assert approve(admin_client, notice, saved.json()).status_code == 200
    public = f"/api/pdf/public/companions/notice/{notice}?format=json"
    assert anon_client.get(public).status_code == 200

    attach(admin_client, notice, text_pdf("The hearing has moved to April 9."))
    assert companion(notice)[0] == "stale"
    assert anon_client.get(public).status_code == 404

    # Neither saving the old conversion nor approving the old version brings it back
    assert save(admin_client, notice, source_sha256=view["source_sha256"]).status_code == 409
    assert approve(admin_client, notice).status_code == 409
    assert companion(notice)[0] == "stale"


def test_versions_without_a_hash_go_stale_when_the_pdf_changes(admin_client, notice):
    save(admin_client, notice)
    with pool.connection() as conn:
        conn.execute("UPDATE accessible_html_companions SET source_sha256 = '', status = 'approved' WHERE source_id = %s", (notice,))
        assert pdf_companions.mark_companion_stale_if_changed(conn, "notice", notice, "newhash") is True


def test_approval_covers_only_the_version_that_was_read(admin_client, notice):
    first = save(admin_client, notice).json()
    save(admin_client, notice, html_content="<p>Different text</p>")
    assert approve(admin_client, notice, first).status_code == 409
    assert companion(notice)[0] == "draft"


def test_accessible_version_needs_a_stored_pdf(admin_client):
    assert save(admin_client, 99999999).status_code == 404


# ------------------------------------------------------------------ audit list and requests
def test_audit_pages_reach_every_document(admin_client, notice):
    extra = []
    for _ in range(2):
        nid = agree(
            admin_client, "POST", "/api/notices", json={"title": "Extra", "category": "public_notice", "body": "x", "is_published": True}
        ).json()["id"]
        attach(admin_client, nid, text_pdf("Another notice"))
        extra.append(nid)
    try:
        for status in ("all", "non_compliant"):
            seen, offset = set(), 0
            while offset is not None:
                out = admin_client.get(
                    "/api/pdf/audit", params={"module": "City Notices", "status": status, "limit": 1, "offset": offset}
                ).json()
                seen |= {it["source_id"] for it in out["items"]}
                assert out["summary"]["total_available"] >= 3
                offset = out["summary"]["next_offset"]
            assert {notice, *extra} <= seen
    finally:
        for nid in extra:
            agree(admin_client, "DELETE", f"/api/notices/{nid}")


def test_changing_a_request_status_keeps_its_note(admin_client, anon_client):
    req = anon_client.post("/api/pdf/public/remediation-requests", json={"document_title": "Budget", "requester_phone": "555-010-0123"}).json()
    url = f"/api/pdf/remediation-requests/{req['id']}"
    admin_client.patch(url, json={"status": "in_progress", "resolution_note": "Called the resident."})
    assert admin_client.patch(url, json={"status": "fulfilled"}).json()["resolution_note"] == "Called the resident."
    assert admin_client.patch(url, json={"status": "fulfilled", "resolution_note": ""}).json()["resolution_note"] == ""


class RemediationTests(unittest.TestCase):
    def test_pdf_ocr_endpoints_enforce_concurrency_cap(self):
        from app.pdf_accessibility import remediate as pdf_remediate
        from fastapi import HTTPException

        class _FakeUpload:
            filename = "scan.pdf"

            async def read(self, n=-1):
                return b"%PDF-1.4\n%%EOF"

        zero_sem = threading.Semaphore(0)
        with mock.patch.object(pdf_remediate, "_PDF_OCR_SEMAPHORE", zero_sem):
            with self.assertRaises(HTTPException) as ctx1:
                asyncio.run(pdf_remediate.remediate_uploaded_pdf(file=_FakeUpload(), _={"username": "staff"}))
            self.assertEqual(ctx1.exception.status_code, 429)

            with self.assertRaises(HTTPException) as ctx2:
                asyncio.run(pdf_remediate.convert_uploaded_pdf_to_html(file=_FakeUpload(), _={"username": "staff"}))
            self.assertEqual(ctx2.exception.status_code, 429)

    def test_pdf_remediate_tenant_key_guard(self):
        from app.pdf_accessibility.stored_files import is_key_in_current_tenant
        from app.tenancy import tenant_context

        with tenant_context("default", "public"):
            self.assertTrue(is_key_in_current_tenant("agendas/1/doc.pdf"))
            self.assertFalse(is_key_in_current_tenant("tenants/city_a/agendas/1/doc.pdf"))
            self.assertFalse(is_key_in_current_tenant(""))

        with tenant_context("city_a", "tenant_city_a"):
            self.assertTrue(is_key_in_current_tenant("tenants/city_a/agendas/1/doc.pdf"))
            self.assertFalse(is_key_in_current_tenant("tenants/city_b/agendas/1/doc.pdf"))
            self.assertFalse(is_key_in_current_tenant("agendas/1/doc.pdf"))

    def test_pdf_audit_skips_disabled_modules_and_resolve_returns_404(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.modules import register_builtin_modules
        from fastapi import HTTPException

        register_builtin_modules()
        executed_sql: list[str] = []

        class _FakeConn:
            def transaction(self):
                from contextlib import nullcontext
                return nullcontext()

            def execute(self, q, params=()):
                s = str(q)
                executed_sql.append(s)
                res = MagicMock()
                if "FROM repository_files" in s:
                    res.fetchall.return_value = [row(id=7, object_key="records/file.pdf", label="Record PDF", filename="file.pdf")]
                else:
                    res.fetchall.return_value = [row(id=1, object_key="agendas/doc.pdf", label="Agenda Doc", filename="doc.pdf")]
                return res

        def _only_records(mod_id: str) -> bool:
            return mod_id == "records"

        with (
            patch.object(stored_audit, "is_module_enabled", side_effect=_only_records),
            patch.object(stored_audit, "get_current_tenant_slug", return_value="default"),
        ):
            targets = stored_audit._collect_audit_targets(_FakeConn())
        self.assertEqual([t["source_type"] for t in targets], ["record", "records_response"])
        self.assertTrue(all("FROM agenda_documents" not in q and "FROM city_notices" not in q for q in executed_sql))

        class _BoomConn:
            def execute(self, *args, **kwargs):
                raise AssertionError("DB must not be queried for disabled module")

        with patch.object(stored_files, "is_module_enabled", return_value=False):
            with self.assertRaises(HTTPException) as ctx:
                stored_files.resolve_single_target(_BoomConn(), "agenda_document", 1)
            self.assertEqual(ctx.exception.status_code, 404)
            self.assertIn("disabled", ctx.exception.detail.lower())

    def test_check_agenda_document_pdf_compliance_checks_the_document_as_a_pdf(self):
        if str(API_ROOT) not in sys.path:
            pass
        from app.modules.agendas import item_documents
        from app.modules.agendas import packets as pac

        with (
            patch.object(item_documents, "document_as_pdf", return_value=b"%PDF-1.4 fake") as view_mock,
            patch.object(pac, "check_pdf_compliance", return_value={"compliant": True}) as chk_mock,
        ):
            res = pac.check_agenda_document_pdf_compliance(1, 2, {"username": "clerk"})
        self.assertEqual(res, {"compliant": True})
        view_mock.assert_called_once_with(1, 2)
        chk_mock.assert_called_once_with(b"%PDF-1.4 fake", "document_2.pdf")

    @pytest.mark.usefixtures("api_app")  # reads which modules are on
    def test_collect_audit_targets_skips_undefined_table_and_fails_closed_on_other_errors(self):
        from app.pdf_accessibility import stored_audit
        from psycopg.errors import UndefinedTable

        class _FakeResult:
            def __init__(self, rows):
                self._rows = rows

            def fetchall(self):
                return self._rows

        class _FakeConn:
            def __init__(self, fail_unexpected: bool = False):
                self.fail_unexpected = fail_unexpected

            def transaction(self):
                return nullcontext()

            def execute(self, sql, params=None):
                if "FROM agenda_documents" in sql:
                    if self.fail_unexpected:
                        raise RuntimeError("db error")
                    raise UndefinedTable("missing table")
                if "FROM agendas" in sql:
                    return _FakeResult([row(id=1, object_key="agendas/pkt.pdf", label="Meeting", filename="packet.pdf")])
                return _FakeResult([])

        targets = stored_audit._collect_audit_targets(_FakeConn(fail_unexpected=False))
        self.assertTrue(any(t["object_key"] == "agendas/pkt.pdf" for t in targets))

        with self.assertRaises(RuntimeError):
            stored_audit._collect_audit_targets(_FakeConn(fail_unexpected=True))

    def test_pdf_remediate_rejects_over_500_pages_before_ocr(self):
        from app.pdf_accessibility import remediate as pdf_remediate

        writer = PdfWriter()
        for _ in range(501):
            writer.add_blank_page(width=72, height=72)
        buf = io.BytesIO()
        writer.write(buf)

        with patch.object(pdf_remediate, "_apply_ocr_text_layer") as mock_ocr:
            with self.assertRaises(HTTPException) as ctx:
                pdf_remediate.remediate_pdf_bytes(buf.getvalue())
            self.assertEqual(ctx.exception.status_code, 413)
            mock_ocr.assert_not_called()

    def test_pdf_endpoints_require_staff_permission_not_denylist(self):
        from app.auth import sessions as auth_sessions, roles as auth_roles

        dep = auth_sessions.require_permission("agendas.manage", "settings.manage")
        for role in ("council_member", "non_admin_staff", "applicant", "read_only", "future_role"):
            user = {"username": "u1", "role": role, "permissions": auth_roles.effective_permissions(role)}
            with patch("app.auth.sessions.current_user", return_value=user):
                with self.assertRaises(HTTPException) as ctx:
                    dep(MagicMock())
                self.assertEqual(ctx.exception.status_code, 403, f"Role {role} should be rejected")

        for role in ("admin", "admin_staff"):
            user = {"username": "staff1", "role": role, "permissions": auth_roles.effective_permissions(role)}
            with patch("app.auth.sessions.current_user", return_value=user):
                res = dep(MagicMock())
                self.assertEqual(res["role"], role)

    def test_per_tenant_concurrency_limiter_isolates_tenants(self):
        from app.pdf.limits import _TenantConcurrencyLimiter

        limiter = _TenantConcurrencyLimiter(1)
        self.assertTrue(limiter.acquire("tenant_a"))
        self.assertFalse(limiter.acquire("tenant_a"))
        # Second tenant is unaffected by tenant_a's saturated slot
        self.assertTrue(limiter.acquire("tenant_b"))
        limiter.release("tenant_a")
        limiter.release("tenant_b")
        self.assertTrue(limiter.acquire("tenant_a"))
        limiter.release("tenant_a")

    def test_malformed_and_encrypted_pdfs_return_400(self):
        from app.pdf_accessibility import remediate as pdf_remediate

        corrupt_pdf = b"%PDF-1.7\n%corrupt-body-not-valid"
        with self.assertRaises(HTTPException) as ctx1:
            pdf_remediate.remediate_pdf_bytes(corrupt_pdf)
        self.assertEqual(ctx1.exception.status_code, 400)
        self.assertIn("Unable to parse PDF", ctx1.exception.detail)

        with self.assertRaises(HTTPException) as ctx2:
            pdf_remediate.pdf_to_accessible_html(corrupt_pdf)
        self.assertEqual(ctx2.exception.status_code, 400)
        self.assertIn("Unable to parse PDF", ctx2.exception.detail)

        writer = PdfWriter()
        writer.add_blank_page(width=72, height=72)
        writer.encrypt("secret")
        enc_buf = io.BytesIO()
        writer.write(enc_buf)
        with self.assertRaises(HTTPException) as ctx3:
            pdf_remediate.pdf_to_accessible_html(enc_buf.getvalue())
        self.assertEqual(ctx3.exception.status_code, 400)
        self.assertIn("Encrypted", ctx3.exception.detail)

    def test_text_is_read_from_at_most_1000_pages(self):
        with pymupdf.open() as doc:
            for _ in range(1001):
                doc.new_page(width=72, height=72)
            pdf = doc.tobytes()
        with self.assertRaises(ValueError) as ctx:
            ocr.extract_pdf_document(pdf, enable_ocr=False)
        self.assertIn("(1001 > 1000)", str(ctx.exception))


@pytest.mark.parametrize("note", [None, "  "])
def test_a_request_is_not_fulfilled_with_nothing_to_open_or_read(admin_client, anon_client, note):
    req = anon_client.post("/api/pdf/public/remediation-requests", json={"document_title": "Budget", "requester_phone": "555-010-0123"}).json()
    url = f"/api/pdf/remediation-requests/{req['id']}"
    res = admin_client.patch(url, json={"status": "fulfilled", **({} if note is None else {"resolution_note": note})})
    assert res.status_code == 400 and "no published web version" in res.json()["detail"]
    listed = admin_client.get("/api/pdf/remediation-requests").json()["items"]
    assert next(r for r in listed if r["id"] == req["id"])["status"] == "open"
    assert admin_client.patch(url, json={"status": "declined"}).status_code == 200
    assert admin_client.patch(url, json={"status": "fulfilled", "resolution_note": "Mailed."}).status_code == 200


def test_no_result_is_emailed_before_a_request_is_finished(admin_client, anon_client, monkeypatch):
    sent = []
    monkeypatch.setattr("app.pdf_accessibility.remediation_requests.send_result", lambda *a: sent.append(a) or True)
    req = anon_client.post("/api/pdf/public/remediation-requests", json={"document_title": "Budget", "requester_email": "pat@example.com"}).json()
    res = admin_client.patch(f"/api/pdf/remediation-requests/{req['id']}", json={"status": "in_progress"})
    assert res.status_code == 200 and res.json()["result_emailed"] is False and sent == []


@pytest.mark.parametrize(("typed", "status"), [("es", 200), ("en-US", 200), ("hmn", 200), ("english", 422), ("xx", 422), ("en-", 422)])
def test_the_language_of_a_pdf_is_a_real_one(admin_client, typed, status):
    """A screen reader takes its pronunciation from it."""
    res = agree(admin_client, "POST", "/api/pdf/remediate", data={"title": "Budget", "language": typed, "run_ocr": "false"},
                files={"file": ("budget.pdf", _make_bare_pdf(["Selectable text of the budget."]), "application/pdf")})
    assert res.status_code == status, res.text
    if status == 422:
        assert res.json()["detail"][0]["loc"] == ["body", "language"]
