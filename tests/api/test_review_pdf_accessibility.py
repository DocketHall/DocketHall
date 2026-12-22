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

"""API tests for PDF remediation, accessible versions, the audit list, and remediation requests."""
from __future__ import annotations

import io
import shutil

from PIL import Image, ImageDraw, ImageFont
import pymupdf
import pytest

from app import (  # pdf_check first, the order the application loads them in
    pdf_check,  # noqa: F401
    pdf_companions,
    pdf_remediate,
)
from app.db import pool

REASON = "Test upload of an untagged file"
CHECKLIST = {
    "numbers_dates_checked": True, "headings_tables_order_checked": True, "alt_text_checked": True,
    "keep_pdf_reason": "Signed original that cannot be re-created",
}


def text_pdf(text: str, lang: str = "") -> bytes:
    doc = pymupdf.open()
    doc.new_page().insert_text((60, 80), text)
    if lang:
        doc.set_language(lang)
    return doc.tobytes()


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


def attach(client, notice_id, pdf):
    res = client.post(
        f"/api/notices/{notice_id}/attachment",
        files={"file": ("notice.pdf", pdf, "application/pdf")},
        data={"override_reason": REASON},
    )
    assert res.status_code == 200, res.text


@pytest.fixture
def notice(admin_client):
    res = admin_client.post(
        "/api/notices",
        json={"title": "Hearing", "category": "public_notice", "body": "Hearing.", "is_published": True},
    )
    assert res.status_code in (200, 201), res.text
    nid = res.json()["id"]
    attach(admin_client, nid, text_pdf("The hearing on water rates is on March 3."))
    yield nid
    with pool.connection() as conn:
        conn.execute("DELETE FROM accessible_html_companions WHERE source_type = 'notice' AND source_id = %s", (nid,))
    admin_client.delete(f"/api/notices/{nid}")


def companion(nid):
    with pool.connection() as conn:
        return conn.execute(
            "SELECT status, source_sha256, source_object_key FROM accessible_html_companions "
            "WHERE source_type = 'notice' AND source_id = %s",
            (nid,),
        ).fetchone()


def save(client, nid, **extra):
    return client.put(f"/api/pdf/companions/notice/{nid}", json={"title": "Hearing", "html_content": "<p>March 3</p>", **extra})


def approve(client, nid, **extra):
    return client.post(f"/api/pdf/companions/notice/{nid}/approve", json={**CHECKLIST, **extra})


# ------------------------------------------------------------------ remediation
@pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract binary not installed")
def test_remediation_makes_every_scanned_page_searchable(admin_client):
    import base64

    pdf = scanned_pdf("Budget hearing notice", "Sidewalk repair notice", "Library closing notice")
    res = admin_client.post("/api/pdf/remediate", files={"file": ("scan.pdf", pdf, "application/pdf")})
    assert res.status_code == 200, res.text
    pages = pdf_text(base64.b64decode(res.json()["pdf_base64"]))
    assert "Budget" in pages[0] and "Sidewalk" in pages[1] and "Library" in pages[2]
    assert any("page(s) 1-3" in a for a in res.json()["actions_taken"])


def fake_extract(text, unread=()):
    return lambda *a, **kw: {"pages_text": [text], "unread_pages": list(unread), "warnings": []}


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
    assert any("Page(s) 1 still have no readable text" in a for a in actions)


def test_remediation_keeps_the_documents_own_language():
    from pypdf import PdfReader

    def lang(raw, **kw):
        out = pdf_remediate.remediate_pdf_bytes(raw, run_ocr=False, **kw)[0]
        return PdfReader(io.BytesIO(out)).root_object["/Lang"]

    spanish = text_pdf("Aviso de audiencia", lang="es")
    declared = PdfReader(io.BytesIO(spanish)).root_object["/Lang"]
    assert declared.lower().startswith("es")
    assert lang(spanish) == declared
    assert lang(text_pdf("Hearing")) == "en-US"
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
    assert approve(admin_client, notice, expected_updated_at=saved.json()["updated_at"]).status_code == 200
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
    assert approve(admin_client, notice, expected_updated_at=first["updated_at"]).status_code == 409
    assert companion(notice)[0] == "draft"


def test_accessible_version_needs_a_stored_pdf(admin_client):
    assert save(admin_client, 99999999).status_code == 404


def test_startup_confirms_or_retires_versions_without_a_hash(admin_client, notice):
    digest = save(admin_client, notice).json()["source_sha256"]
    approve(admin_client, notice)

    def reset(key_sql):
        with pool.connection() as conn:
            conn.execute(
                f"UPDATE accessible_html_companions SET source_sha256 = '', status = 'approved', source_object_key = {key_sql} "
                "WHERE source_type = 'notice' AND source_id = %s",
                (notice,),
            )

    reset("source_object_key")
    pdf_companions.bootstrap()
    assert companion(notice)[:2] == ("approved", digest)

    reset("'notices/older-file.pdf'")
    pdf_companions.bootstrap()
    assert companion(notice)[:2] == ("stale", "")
    pdf_companions.bootstrap()
    assert companion(notice)[:2] == ("stale", "")


# ------------------------------------------------------------------ audit list and requests
def test_audit_pages_reach_every_document(admin_client, notice):
    extra = []
    for _ in range(2):
        nid = admin_client.post(
            "/api/notices", json={"title": "Extra", "category": "public_notice", "body": "x", "is_published": True}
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
            admin_client.delete(f"/api/notices/{nid}")


def test_changing_a_request_status_keeps_its_note(admin_client, anon_client):
    req = anon_client.post("/api/pdf/public/remediation-requests", json={"document_title": "Budget"}).json()
    url = f"/api/pdf/remediation-requests/{req['id']}"
    admin_client.patch(url, json={"status": "in_progress", "resolution_note": "Called the resident."})
    assert admin_client.patch(url, json={"status": "fulfilled"}).json()["resolution_note"] == "Called the resident."
    assert admin_client.patch(url, json={"status": "fulfilled", "resolution_note": ""}).json()["resolution_note"] == ""
