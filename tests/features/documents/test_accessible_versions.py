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

"""Accessible versions."""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import tempfile
import unittest
import uuid
import zipfile
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

import pymupdf
import pytest
from app.modules.communications.pages import statement
from app.pdf import check as pdf_check
from app.pdf_accessibility import companions as pdf_companions, remediate as pdf_remediate, remediation_requests, safe_html
from app.db import pool
from app.pdf_accessibility.safe_html import html_to_plain_text, sanitize_accessible_html
from app.pdf.ua import data_table_html, render_pdf_ua
from app.pdf.verapdf import parse_verapdf_json, validate_pdf_with_verapdf
from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import BooleanObject, DictionaryObject, NameObject

from tests.support.rows import row as db_row


def tagged_pdf(body: str = "") -> bytes:
    body = body or "<h2>Fees</h2><p>Enough words to count as text on this page.</p>" + data_table_html(
        ["Permit", "Fee"], [["Deck", "$5"], ["Shed", "$7"]]
    )
    return render_pdf_ua("Fee schedule", body)

PIXEL = (
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhWpIqAAAAABJRU5ErkJggg=="
)

def edit_tags(raw: bytes, change) -> bytes:
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(raw)))
    for obj in writer._objects:
        if isinstance(obj, DictionaryObject):
            change(obj)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()

def statuses(report) -> dict:
    return {c["id"]: c["status"] for c in report["checks"]}

def plain_pdf(text: str = "Water rates for the coming year.") -> bytes:
    doc = pymupdf.open()
    doc.new_page().insert_text((60, 80), text)
    return doc.tobytes()

CHECKLIST = {"numbers_dates_checked": True, "headings_tables_order_checked": True, "alt_text_checked": True}

def set_policy(client, **extra):
    res = client.put("/api/pdf/settings", json={"publish_policy": "strict", "remediation_sla_days": 5, **extra})
    assert res.status_code == 200, res.text
    return res.json()

def docx(paragraphs: int = 30, title: str = "Rules of procedure") -> bytes:
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    body = "".join(f"<w:p><w:r><w:t>Paragraph {n}</w:t></w:r></w:p>" for n in range(paragraphs))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("word/document.xml", f"<w:document {ns}><w:body>{body}</w:body></w:document>")
        z.writestr(
            "docProps/core.xml",
            '<cp:coreProperties xmlns:cp="c" xmlns:dc="http://purl.org/dc/elements/1.1/">'
            f"<dc:title>{title}</dc:title><dc:language>en-US</dc:language></cp:coreProperties>",
        )
    return out.getvalue()


# ------------------------------------------------------------------ DOC-08 / DOC-18
def test_a_passing_file_is_never_called_compliant():
    report = pdf_check.check_pdf_compliance(tagged_pdf(), "fees.pdf")
    assert report["summary"] == "Needs human review", report["checks"]
    assert "needs human review" in report["detail"]


def test_missing_alt_text_and_table_headers_fail():
    def strip(obj):
        if obj.get("/S") == "/TH":
            obj[NameObject("/S")] = NameObject("/TD")
        if "/Alt" in obj:
            del obj["/Alt"]

    good = tagged_pdf(
        f'<p>Enough words to count as text on this page.</p><p><img alt="Zoning map" src="{PIXEL}"/></p>'
        + data_table_html(["A", "B"], [["1", "2"]])
    )
    report = pdf_check.check_pdf_compliance(edit_tags(good, strip), "bad.pdf")
    assert not report["compliant"]
    assert statuses(report)["alt_text"] == "fail" and statuses(report)["table_headers"] == "fail"


def test_an_empty_tag_tree_fails():
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(plain_pdf())))
    writer._root_object[NameObject("/MarkInfo")] = DictionaryObject({NameObject("/Marked"): BooleanObject(True)})
    writer._root_object[NameObject("/StructTreeRoot")] = DictionaryObject(
        {NameObject("/Type"): NameObject("/StructTreeRoot")}
    )
    out = io.BytesIO()
    writer.write(out)
    report = pdf_check.check_pdf_compliance(out.getvalue(), "empty.pdf")
    assert statuses(report)["tag_content"] == "fail" and not report["compliant"]


def test_a_picture_page_after_page_ten_is_found():
    doc = pymupdf.open()
    for number in range(12):
        doc.new_page().insert_text((60, 80), f"Page {number} has plenty of readable text on it.")
    img = Image.new("RGB", (600, 800), "white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    page = doc.new_page()
    page.insert_image(page.rect, stream=buf.getvalue())
    report = pdf_check.check_pdf_compliance(doc.tobytes(), "long.pdf")
    text = next(c for c in report["checks"] if c["id"] == "text")
    assert text["status"] == "fail" and "13" in text["detail"]


def test_file_names_and_wrong_titles_are_flagged():
    assert pdf_check.is_placeholder_title("request.pdf") and pdf_check.is_placeholder_title("Binder1")
    assert pdf_check.titles_disagree(
        "Parks and Natural Resources Committee Agenda _ 04152025", "Connections Committee 2026-10-13"
    )
    assert not pdf_check.titles_disagree("Fee schedule 2026", "Fee Schedule")


# ------------------------------------------------------------------ DOC-10
@pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract binary not installed")
def test_ocr_reads_columns_in_order_keeps_table_rows_and_places_words():
    from app.pdf import ocr

    src = pymupdf.open()
    page = src.new_page()
    page.insert_textbox((60, 90, 290, 300), "Alpha council will consider a variance for the parcel on Lake Street today. " * 3, fontsize=11)
    page.insert_textbox((330, 90, 560, 300), "Bravo residents may attend the hearing in person or online that evening. " * 3, fontsize=11)
    rows = (["Fee", "Current", "Proposed"], ["Permit", "$50", "$75"], ["Appeal", "$100", "$125"], ["Copy", "$1", "$2"])
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            box = pymupdf.Rect(60 + c * 160, 360 + r * 30, 220 + c * 160, 390 + r * 30)
            page.draw_rect(box)
            page.insert_text((box.x0 + 5, box.y0 + 20), value, fontsize=12)
    scan = pymupdf.open()
    scan.new_page().insert_image(page.rect, stream=page.get_pixmap(dpi=200).tobytes("png"))

    out, *_ = pdf_remediate.remediate_pdf_bytes(scan.tobytes(), title="Notice of hearing")
    with pymupdf.open(stream=out, filetype="pdf") as done:
        text = " ".join(done[0].get_text().split())
        assert text.rindex("Alpha") < text.index("Bravo")
        for word in ("Fee", "Permit", "Appeal", "Copy"):
            assert word in text
        found = done[0].search_for("Proposed")
    truth = src[0].search_for("Proposed")[0]
    assert found and found[0].intersects(truth)
    assert ocr.tesseract_language("es-US") in ("spa", "eng")


# ------------------------------------------------------------------ DOC-09
def test_updating_metadata_keeps_the_original_and_reports_what_is_left(admin_client):
    notice = admin_client.post(
        "/api/notices", json={"title": "Rates", "category": "public_notice", "body": "Rates.", "is_published": True}
    ).json()["id"]
    original = plain_pdf()
    res = admin_client.post(
        f"/api/notices/{notice}/attachment",
        files={"file": ("rates.pdf", original, "application/pdf")},
        data={"override_reason": "Test upload of an untagged file"},
    )
    assert res.status_code == 200, res.text
    try:
        res = admin_client.post("/api/pdf/audit/remediate", json={"source_type": "notice", "source_id": notice})
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["remediation_scope"] == "metadata_ocr_only"
        assert data["after"]["summary"] == "Non-Compliant" and data["remaining_problems"]
        kept = admin_client.get(f"/api/pdf/audit/notice/{notice}/original")
        assert kept.status_code == 200 and kept.content == original
        audit = admin_client.get("/api/pdf/audit?module=City%20Notices").json()
        item = next(i for i in audit["items"] if i["source_id"] == notice)
        assert item["has_original"] and item["human_review"] is None
    finally:
        admin_client.delete(f"/api/notices/{notice}")


# ------------------------------------------------------------------ DOC-11
def test_conversion_keeps_headings_lists_tables_and_images():
    body = (
        "<h2>Fees</h2><p>Enough words to count as text on this page.</p><ul><li>one</li><li>two</li></ul>"
        f'<p><img alt="Zoning map" src="{PIXEL}" style="width:200px;height:200px"/></p>'
        + data_table_html(["Permit", "Fee"], [["Deck", "$5"], ["Shed", "$7"]])
    )
    out = pdf_remediate.pdf_to_accessible_html(tagged_pdf(body), "Fees")
    html = safe_html.sanitize_accessible_html(out["html"])
    assert out["from_tags"]
    assert "<h2>Fees</h2>" in html and "<li>one</li>" in html
    assert '<th scope="col">Permit</th>' in html
    assert 'alt="Zoning map"' in html and "data:image/jpeg" in html


def test_sanitizer_only_keeps_embedded_images_with_descriptions():
    clean = safe_html.sanitize_accessible_html(
        f'<img src="{PIXEL}" alt="Seal"><img src="{PIXEL}"><img src="https://x.example/a.png" alt="remote">'
    )
    assert clean.count("<img") == 1 and "Seal" in clean


def test_unconverted_content_blocks_approval_until_handled(admin_client):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((60, 80), "Site plan for the new library building.")
    buf = io.BytesIO()
    Image.new("RGB", (400, 300), "navy").save(buf, format="PNG")
    page.insert_image(pymupdf.Rect(60, 120, 460, 420), stream=buf.getvalue())
    notice = admin_client.post(
        "/api/notices", json={"title": "Plan", "category": "public_notice", "body": "Plan.", "is_published": True}
    ).json()["id"]
    try:
        assert admin_client.post(
            f"/api/notices/{notice}/attachment",
            files={"file": ("plan.pdf", doc.tobytes(), "application/pdf")},
            data={"override_reason": "Test upload of an untagged file"},
        ).status_code == 200
        url = f"/api/pdf/companions/notice/{notice}"
        saved = admin_client.put(url, json={"title": "Plan", "html_content": "<p>Site plan.</p>"}).json()
        assert [g["id"] for g in saved["gaps"]] == ["images-1"]
        refused = admin_client.post(f"{url}/approve", json={**CHECKLIST, "publication": "web_only"})
        assert refused.status_code == 400 and "image" in refused.json()["detail"]

        ok = {**CHECKLIST, "resolved_gaps": ["images-1"]}
        # Keeping both public needs a recorded reason
        assert admin_client.post(f"{url}/approve", json=ok).status_code == 400
        assert admin_client.post(f"{url}/approve", json={**ok, "publication": "web_only"}).status_code == 200

        # DOC-14: the PDF is retired for the public, and staff still have it
        res = admin_client.get(f"/api/notices/public/{notice}/attachment", follow_redirects=False)
        assert res.status_code == 303 and "/api/pdf/public/companions/notice/" in res.headers["location"]
        assert admin_client.get(f"/api/pdf/audit/notice/{notice}/file").status_code == 200
    finally:
        with pool.connection() as conn:
            conn.execute("DELETE FROM accessible_html_companions WHERE source_type = 'notice' AND source_id = %s", (notice,))
        admin_client.delete(f"/api/notices/{notice}")


# ------------------------------------------------------------------ DOC-12 / DOC-13 / DOC-17
def test_old_approvals_and_other_documents_do_not_open_the_gate(admin_client):
    good, bad = plain_pdf("The approved file."), plain_pdf("A different, unreviewed file.")
    clerk = {"role": "clerk", "username": "clerk"}
    with pool.connection() as conn:
        set_row = "UPDATE pdf_accessibility_settings SET publish_policy = 'strict' WHERE id = 1"
        conn.execute(set_row)
        conn.execute(
            "INSERT INTO accessible_html_companions (source_type, source_id, source_sha256, html_content, status) "
            "VALUES ('record', 987654, %s, '<p>x</p>', 'approved')",
            (hashlib.sha256(good).hexdigest(),),
        )
        try:
            assert pdf_companions.enforce_pdf_upload_policy(conn, clerk, "record", 987654, good)
            for source_id, raw in ((987654, bad), (0, good)):
                with pytest.raises(Exception) as refused:
                    pdf_companions.enforce_pdf_upload_policy(conn, clerk, "record", source_id, raw)
                assert refused.value.status_code == 422
        finally:
            conn.execute("DELETE FROM accessible_html_companions WHERE source_id = 987654")


def test_word_files_are_checked_and_old_formats_refused(admin_client):
    report = pdf_check.check_office_compliance(docx(), "rules.docx")
    assert statuses(report)["headings"] == "fail" and not report["compliant"]
    assert pdf_check.check_office_compliance(docx(3), "rules.docx")["summary"] == "Needs human review"
    record = admin_client.post("/api/records", json={"title": "Rules", "category": "Policy"}).json()["id"]
    try:
        set_policy(admin_client)
        url = f"/api/records/{record}/files"
        word = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        refused = admin_client.post(url, files={"file": ("rules.docx", docx(), word)})
        assert refused.status_code == 422 and "heading" in refused.json()["detail"]
        old = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 64
        for name, kind in (("rules.doc", "application/msword"), ("fees.xls", "application/vnd.ms-excel")):
            assert admin_client.post(url, files={"file": (name, old, kind)}).status_code == 422
        assert admin_client.post(url, files={"file": ("ok.docx", docx(3), word)}).status_code == 201
    finally:
        admin_client.delete(f"/api/records/{record}")


def test_exemption_needs_an_old_date_and_every_condition(admin_client):
    record = admin_client.post("/api/records", json={"title": "Old study", "category": "Report", "is_public": True}).json()["id"]
    try:
        res = admin_client.post(
            f"/api/records/{record}/files",
            files={"file": ("study.pdf", plain_pdf(), "application/pdf")},
            data={"override_reason": "Test upload of an untagged file"},
        )
        fid = res.json()["files"][0]["id"]
        with pool.connection() as conn:
            conn.execute("UPDATE repository_files SET created_at = '2021-03-01' WHERE id = %s", (fid,))
        url = f"/api/pdf/triage/record/{fid}"
        body = {
            "triage_status": "archived_exempt",
            "exempt_reason": "History only",
            "exemption_type": "archived_web",
            "document_date": "2020-05-01",
            "conditions": {"kept_for_reference": True, "unchanged_since_archiving": True},
        }
        assert admin_client.put(url, json={**body, "document_date": "2029-01-01"}).status_code == 400
        assert admin_client.put(url, json={**body, "conditions": {"kept_for_reference": True}}).status_code == 400
        assert admin_client.put(url, json=body).status_code == 200

        listed = admin_client.get("/api/pdf/public/archive?format=json").json()["items"]
        assert any(i["source_id"] == fid for i in listed)
        page = admin_client.get("/api/pdf/public/archive?format=html").text
        assert "Document archive" in page and "Archived document" in page
        public = admin_client.get("/api/records/public").json()
        files = [f for r in public if r["id"] == record for f in r["files"]]
        assert files[0]["archived"] is True
    finally:
        with pool.connection() as conn:
            conn.execute("DELETE FROM pdf_triage_status WHERE source_type = 'record'")
        admin_client.delete(f"/api/records/{record}")


# ------------------------------------------------------------------ DOC-20
def test_due_date_counts_business_days():
    friday = datetime(2026, 12, 18, 16, 0)
    assert remediation_requests.add_business_days(friday, 1).date().isoformat() == "2026-12-21"
    # Christmas Day is not one
    assert remediation_requests.add_business_days(friday, 5).date().isoformat() == "2026-12-28"


def test_request_emails_confirmation_and_result(admin_client, anon_client, monkeypatch):
    sent: list[tuple[list[str], str, str]] = []
    monkeypatch.setattr("app.mail.send_direct_email", lambda to, s, b, **kw: sent.append((to, s, b)) or 1)
    email = f"resident-{uuid.uuid4().hex[:8]}@example.com"
    url = "/api/pdf/public/remediation-requests"
    res = anon_client.post(url, json={"document_title": "BUY THINGS AT evil.example", "requester_email": email})
    assert res.status_code == 200, res.text
    assert res.json()["confirmation_emailed"] and res.json()["reply_possible"]
    assert sent[0][0] == [email] and "evil.example" not in sent[0][2]

    done = admin_client.patch(f"/api/pdf/remediation-requests/{res.json()['id']}", json={"status": "fulfilled", "resolution_note": "Sent by mail."})
    assert done.json()["result_emailed"] and len(sent) == 2

    phone = anon_client.post(url, json={"document_title": "Budget", "requester_phone": "555-0100"}).json()
    assert phone["reply_possible"] and not phone["confirmation_emailed"] and "requester_phone" not in phone
    listed = admin_client.get("/api/pdf/remediation-requests").json()["items"]
    assert next(row for row in listed if row["id"] == phone["id"])["requester_phone"] == "555-0100"
    assert anon_client.post(url, json={"document_title": "Budget"}).status_code == 400
    assert anon_client.post(url, json={"document_title": "Budget", "requester_email": "nope"}).status_code == 400


def test_staff_see_the_due_day_of_the_city_not_of_the_database(admin_client, anon_client):
    res = anon_client.post(
        "/api/pdf/public/remediation-requests", json={"document_title": "Budget", "requester_phone": "555-0100"}
    ).json()
    assert f"({res['sla_target_days']} business days," in res["message"]
    listed = admin_client.get("/api/pdf/remediation-requests").json()["items"]
    row = next(r for r in listed if r["id"] == res["id"])
    # Due at the end of the day in the city, which is already the next day in UTC.
    due = date.fromisoformat(row["due_date"])
    assert f"{due:%A, %B} {due.day}, {due.year}" in res["message"]
    assert row["due_date"] == res["due_date"]
    done = admin_client.patch(f"/api/pdf/remediation-requests/{res['id']}", json={"status": "in_progress"}).json()
    assert done["due_date"] == res["due_date"]


def test_compliance_date_starts_as_april_2028(admin_client):
    assert admin_client.get("/api/pdf/settings").json()["compliance_date"] == "2028-04-26"


def test_a_new_request_is_emailed_to_the_accessibility_contact(admin_client, anon_client, monkeypatch):
    sent: list[tuple[list[str], str, str, dict]] = []
    monkeypatch.setattr("app.mail.send_direct_email", lambda to, s, b, **kw: sent.append((to, s, b, kw)) or 1)
    set_policy(admin_client, contact_email="ada@city.example")
    try:
        res = anon_client.post(
            "/api/pdf/public/remediation-requests",
            json={"document_title": "BUY THINGS AT evil.example", "requester_phone": "555-0100", "notes": "evil.example"},
        ).json()
        [(to, subject, body, options)] = sent
        assert to == ["ada@city.example"] and subject.endswith(f"#{res['id']}")
        assert options["link_path"] == "/app/pdf-accessibility/requests"
        assert "evil.example" not in subject + body
    finally:
        set_policy(admin_client, contact_email="")


def test_the_ready_email_links_to_the_published_web_version(admin_client, anon_client, monkeypatch):
    sent: list[str] = []
    monkeypatch.setattr("app.mail.send_direct_email", lambda to, s, b, **kw: sent.append(b) or 1)
    monkeypatch.setattr("app.mail.get_app_base_url", lambda *a, **kw: "https://city.example")
    record = admin_client.post("/api/records", json={"title": "Water rates", "category": "Report", "is_public": True}).json()["id"]
    try:
        res = admin_client.post(
            f"/api/records/{record}/files",
            files={"file": ("rates.pdf", plain_pdf(), "application/pdf")},
            data={"override_reason": "Test upload of an untagged file"},
        )
        fid = res.json()["files"][0]["id"]

        def ask() -> int:
            return anon_client.post(
                "/api/pdf/public/remediation-requests",
                json={"document_title": "Water rates", "source_type": "record", "source_id": fid,
                      "requester_email": f"resident-{uuid.uuid4().hex[:8]}@example.com"},
            ).json()["id"]

        def fulfill(request_id: int) -> str:
            sent.clear()
            body = {"status": "fulfilled", "resolution_note": "We sent you a copy."}
            admin_client.patch(f"/api/pdf/remediation-requests/{request_id}", json=body)
            return sent[0]

        assert "https://city.example" not in fulfill(ask())
        with pool.connection() as conn:
            conn.execute(
                "INSERT INTO accessible_html_companions (source_type, source_id, title, language, html_content, status, published_at) "
                "VALUES ('record', %s, 'Water rates', 'en-US', '<p>Rates</p>', 'approved', now())",
                (fid,),
            )
        request_id = ask()
        listed = admin_client.get("/api/pdf/remediation-requests").json()["items"]
        path = f"/api/pdf/public/companions/record/{fid}?format=html"
        assert next(r for r in listed if r["id"] == request_id)["web_version_url"] == path
        assert f"Read the accessible version: https://city.example{path}" in fulfill(request_id)
        assert anon_client.get(path).status_code == 200
    finally:
        with pool.connection() as conn:
            conn.execute("DELETE FROM accessible_html_companions WHERE source_type = 'record'")
        admin_client.delete(f"/api/records/{record}")


# ------------------------------------------------------------------ DOC-22
def test_statement_is_honest_and_replaced_only_when_asked(admin_client, anon_client):
    old = "# Accessibility Statement\n\nThis public portal **fully conforms to WCAG 2.1 Level AA**."
    template = statement.statement_template()["body"]
    assert "fully conforms" not in template and "partially conforms" in template
    with pool.connection() as conn:
        before = conn.execute("SELECT body FROM city_pages WHERE slug = 'accessibility-statement'").fetchone()
        conn.execute(
            "INSERT INTO city_pages (slug, title, body, is_public) VALUES ('accessibility-statement', 'Accessibility', %s, TRUE) "
            "ON CONFLICT (slug) DO UPDATE SET body = EXCLUDED.body, is_public = TRUE",
            (old,),
        )
    try:
        warnings = admin_client.get("/api/pdf/settings").json()["warnings"]
        assert any("full conformance" in w for w in warnings)

        assert admin_client.post("/api/pages/accessibility-statement/use-current-template").status_code == 200
        set_policy(admin_client, contact_phone="", contact_email="")
        public = anon_client.get("/api/pages/public").json()["pages"]
        body = next(p["body"] for p in public if p["slug"] == "accessibility-statement")
        assert "not been published yet" in body and "{{" not in body

        results = anon_client.get("/api/pages/public/accessibility-results").json()
        passed = sum(c["result"] == "Passed" for c in results["criteria"])
        assert f"**WCAG 2.2**, the newer version, has {len(results['criteria'])} criteria: **{passed} passed**" in body
        assert results["tested_on"] in body and "not an independent audit" in body
        # A statement in the city's own words shows no results until staff ask for them.
        assert [p["slug"] for p in public if p.get("shows_test_results")] == ["accessibility-statement"]
        assert "shows_test_results" not in next((p for p in public if p["slug"] != "accessibility-statement"), {})

        set_policy(admin_client, contact_phone="555-0123", contact_email="ada@city.example")
        public = anon_client.get("/api/pages/public").json()["pages"]
        body = next(p["body"] for p in public if p["slug"] == "accessibility-statement")
        assert "555-0123" in body and "ada@city.example" in body
    finally:
        set_policy(admin_client, contact_phone="", contact_email="")
        with pool.connection() as conn:
            if before:
                conn.execute("UPDATE city_pages SET body = %s WHERE slug = 'accessibility-statement'", before)
            else:
                conn.execute("DELETE FROM city_pages WHERE slug = 'accessibility-statement'")


class AccessibleVersionsTests(unittest.TestCase):
    def test_parse_verapdf_json_compliant(self) -> None:
        raw = json.dumps({
            "report": {
                "jobs": [{
                    "validationResult": [{
                        "compliant": True,
                        "profileName": "PDF/UA-1",
                        "details": {"failedRules": 0, "failedChecks": 0, "ruleSummaries": []},
                    }],
                }],
            },
        })
        res = parse_verapdf_json(raw)
        self.assertTrue(res["available"])
        self.assertTrue(res["compliant"])
        self.assertEqual(res["failed_rules"], 0)
        self.assertEqual(res["issues"], [])

    def test_parse_verapdf_json_with_failures(self) -> None:
        raw = json.dumps({
            "report": {
                "jobs": [{
                    "validationResult": [{
                        "compliant": False,
                        "profileName": "PDF/UA-1",
                        "details": {
                            "failedRules": 1,
                            "failedChecks": 3,
                            "ruleSummaries": [{
                                "status": "failed",
                                "specification": "ISO 14289-1",
                                "clause": "7.1",
                                "testNumber": 1,
                                "description": "Missing PDF/UA metadata",
                                "failedChecks": 3,
                            }],
                        },
                    }],
                }],
            },
        })
        res = parse_verapdf_json(raw)
        self.assertFalse(res["compliant"])
        self.assertEqual(res["failed_rules"], 1)
        self.assertEqual(res["failed_checks"], 3)
        self.assertEqual(len(res["issues"]), 1)
        self.assertIn("7.1.1", res["issues"][0]["rule"])

    def test_validate_pdf_reports_unavailable_without_binary(self) -> None:
        with patch("app.pdf.verapdf.find_verapdf_binary", return_value=None):
            res = validate_pdf_with_verapdf(b"%PDF-1.4\n%%EOF")
        self.assertFalse(res["available"])
        self.assertIsNone(res["compliant"])
        self.assertIn("veraPDF is not installed", res["message"])

    def test_verapdf_gets_its_java_settings_and_no_passwords(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            program = Path(folder, "verapdf")
            program.write_text('#!/bin/sh\nprintf \'{"report": {"jobs": [{"validationResult": [{"profileName": "%s|%s"}]}]}}\' "$JAVA_OPTS" "$SESSION_SECRET"\n')
            program.chmod(0o755)
            with (
                patch("app.pdf.verapdf.find_verapdf_binary", return_value=str(program)),
                patch.dict(os.environ, {"JAVA_OPTS": "-Xmx512m", "SESSION_SECRET": "secret"}),
            ):
                self.assertEqual(validate_pdf_with_verapdf(b"%PDF-1.4")["profile"], "-Xmx512m|")

    def test_sanitize_strips_script_and_preserves_semantics(self) -> None:
        dirty = '<article><h1>Minutes</h1><script>alert(1)</script><p onclick="x()">Approved.</p></article>'
        clean = sanitize_accessible_html(dirty)
        self.assertNotIn("<script", clean)
        self.assertNotIn("onclick", clean)
        self.assertIn("<h1>Minutes</h1>", clean)
        self.assertIn("<p>Approved.</p>", clean)
        self.assertEqual(html_to_plain_text(clean), "Minutes Approved.")

    def test_list_public_companions_filters_visibility_and_rejects_bad_type(self) -> None:
        from app.pdf_accessibility.public_routes import list_public_companions
        from fastapi import HTTPException, Response

        class _FakeCursor:
            def __init__(self, rows):
                self._rows = rows

            def fetchall(self):
                return self._rows

        class _FakeConn:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def execute(self, sql, params=None):
                if "pdf_triage_status" in sql:
                    return _FakeCursor([db_row(source_type="agenda_packet", source_id=12)])
                return _FakeCursor([
                    db_row(source_type="agenda_packet", source_id=10, title="Visible Packet", status="approved", publication="alongside"),
                    db_row(source_type="agenda_packet", source_id=11, title="Hidden Draft Packet", status="approved", publication="alongside"),
                ])

        class _FakePool:
            def connection(self):
                return _FakeConn()

        resp = Response()
        with patch("app.pdf_accessibility.public_routes.pool", _FakePool()), patch(
            "app.pdf_accessibility.public_routes._is_parent_publicly_visible",
            side_effect=lambda _conn, _st, sid: sid in (10, 12),
        ):
            out = list_public_companions(resp, source_type="agenda_packet")
        self.assertEqual(
            out,
            {
                "items": [{
                    "source_type": "agenda_packet",
                    "source_id": 10,
                    "title": "Visible Packet",
                    "web_only": False,
                    "url": "/api/pdf/public/companions/agenda_packet/10",
                }],
                "updating": [],
                "archived": [{
                    "source_type": "agenda_packet", "source_id": 12,
                    "url": "/api/pdf/public/archive?format=html&document=agenda_packet:12",
                }],
            },
        )
        self.assertEqual(resp.headers.get("Cache-Control"), "public, max-age=30")

        with self.assertRaises(HTTPException) as ctx:
            list_public_companions(Response(), source_type="invalid_type")
        self.assertEqual(ctx.exception.status_code, 400)


def test_every_kind_of_stored_pdf_that_the_database_allows_has_its_features_rules():
    from app.modules import register_builtin_modules
    from app.pdf_accessibility.schema import TABLES
    from app.registry import find_stored_pdf_kind, stored_pdf_kinds

    register_builtin_modules()
    # A kind that is only checked has no web version or exemption, so the database never holds it in those tables.
    kinds = [kind.source_type for _, kind in stored_pdf_kinds() if not kind.check_only]
    assert [kind.source_type for _, kind in stored_pdf_kinds() if kind.check_only] == [
        "permit_document", "property_survey", "contractor_document", "complaint_document", "records_response"]
    listed = ",".join(f"'{kind}'" for kind in ("agenda_document", "agenda_packet", "agenda_minutes", "notice", "codification", "record"))
    assert "".join(TABLES.split()).count(f"source_typeIN({listed})") == 2
    assert kinds == ["agenda_document", "agenda_packet", "agenda_minutes", "notice", "codification", "record"]
    assert find_stored_pdf_kind("invalid_type") is None


def test_the_result_email_does_not_repeat_what_a_stranger_typed(admin_client, anon_client, monkeypatch):
    sent: list[str] = []
    monkeypatch.setattr("app.mail.send_direct_email", lambda to, s, b, **kw: sent.append(s + b) or 1)
    made = anon_client.post("/api/pdf/public/remediation-requests", json={
        "document_title": "Refund due at evil.example", "requester_email": f"victim-{uuid.uuid4().hex[:8]}@example.com"}).json()
    sent.clear()
    assert admin_client.patch(f"/api/pdf/remediation-requests/{made['id']}", json={"status": "declined"}).status_code == 200
    assert len(sent) == 1 and "evil.example" not in sent[0]


def test_many_requests_do_not_fill_the_citys_mailbox(admin_client, anon_client, monkeypatch):
    sent: list[str] = []
    monkeypatch.setattr("app.mail.send_direct_email", lambda to, s, b, **kw: sent.append(s) or 1)
    monkeypatch.setattr(remediation_requests, "_MAX_STAFF_EMAILS_PER_HOUR", 2)
    with pool.connection() as conn:
        conn.execute("DELETE FROM pdf_remediation_requests")
    set_policy(admin_client, contact_email="ada@city.example")
    try:
        for _ in range(4):
            assert anon_client.post("/api/pdf/public/remediation-requests", json={"document_title": "Budget", "requester_phone": "555-0100"}).status_code == 200
        assert len(sent) == 2
        with pool.connection() as conn:
            conn.execute("UPDATE pdf_remediation_requests SET created_at = now() - interval '2 hours'")
        assert anon_client.post("/api/pdf/public/remediation-requests", json={"document_title": "Budget", "requester_phone": "555-0100"}).status_code == 200
        assert len(sent) == 3
    finally:
        set_policy(admin_client, contact_email="")
