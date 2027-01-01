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

"""Generated pdfs."""

from __future__ import annotations

import base64
import io
import os
import unittest
import uuid
import zipfile
from unittest import mock
from unittest.mock import MagicMock, patch

from app.modules.agendas.agenda_pdf import build_minutes_pdf
from PIL import Image as PILImage
from pypdf import PdfReader
from tests.support.agendas import finalize
from tests.support.pdf_files import small_pdf
from tests.support.questions import agree


def _agenda_with_item(client) -> tuple[int, int]:
    res = agree(
        client, "POST", "/api/agendas",
        json={"title": f"Meeting {uuid.uuid4().hex[:6]}", "body": "City Council", "meeting_date": "2027-03-01"},
    )
    assert res.status_code == 201, res.text
    agenda_id = res.json()["id"]
    res = client.post(f"/api/agendas/{agenda_id}/items", json={"title": "Item", "section": "New Business"})
    return agenda_id, res.json()["items"][0]["id"]

def _upload(client, agenda_id, item_id, name, data, **fields):
    res = agree(
        client, "POST",
        f"/api/agendas/{agenda_id}/items/{item_id}/documents",
        files={"file": (name, data)},
        data={**fields}, reason="Test upload of an untagged file",
    )
    assert res.status_code == 201, res.text
    return [d for d in res.json()["items"][0]["documents"] if d["filename"] == name][0]

def _pdf() -> bytes:
    import pymupdf

    doc = pymupdf.open()
    doc.new_page()
    return doc.tobytes()

PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
    b"\x00\x00\x00\rIDATx\x9cc\xf8\xcf\xc0\xf0\x1f\x00\x05\x00\x01\xff\x89\x99=\x1d\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_pdf_attachment_is_public_only_once_the_agenda_is(admin_client, api_app):
    from fastapi.testclient import TestClient

    anon = TestClient(api_app)
    agenda_id, item_id = _agenda_with_item(admin_client)
    pdf = _upload(admin_client, agenda_id, item_id, "plan.pdf", _pdf())
    text = _upload(admin_client, agenda_id, item_id, "note.txt", b"Internal note")
    url = f"/api/agendas/public/{agenda_id}/documents/{pdf['id']}/file"

    assert anon.get(url).status_code == 404
    assert admin_client.get(url).status_code == 200  # staff previewing a draft packet

    res = agree(admin_client, "PATCH", f"/api/agendas/{agenda_id}", json={"status": "Finalized Agendas"}, reason="Test publish of an untagged file")
    assert res.status_code == 200, res.text
    res = anon.get(url)
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert res.content.startswith(b"%PDF-")
    # only PDFs, and only through their own agenda
    assert anon.get(f"/api/agendas/public/{agenda_id}/documents/{text['id']}/file").status_code == 404
    other_id, _ = _agenda_with_item(admin_client)
    assert anon.get(f"/api/agendas/public/{other_id}/documents/{pdf['id']}/file").status_code == 404


def test_publishing_needs_a_description_for_attached_pictures(admin_client):
    agenda_id, item_id = _agenda_with_item(admin_client)
    doc = _upload(admin_client, agenda_id, item_id, "site.png", PNG)

    res = agree(admin_client, "PATCH", f"/api/agendas/{agenda_id}", json={"status": "Finalized Agendas"}, reason="Test publish of an untagged file")
    assert res.status_code == 400 and "image description" in res.json()["detail"]
    res = admin_client.patch(f"/api/agendas/{agenda_id}", json={"scheduled_publish_at": "2030-01-01T00:00:00Z"})
    assert res.status_code == 400

    res = admin_client.patch(
        f"/api/agendas/{agenda_id}/items/{item_id}/documents/{doc['id']}",
        json={"alt_text": "Site plan with a 12 foot setback from Lake Street"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["items"][0]["documents"][0]["alt_text"].startswith("Site plan")
    res = agree(admin_client, "PATCH", f"/api/agendas/{agenda_id}", json={"status": "Finalized Agendas"}, reason="Test publish of an untagged file")
    assert res.status_code == 200, res.text


def test_notice_picture_needs_a_description_to_be_published(admin_client):
    title = f"Flyer {uuid.uuid4().hex[:6]}"
    published = agree(admin_client, "POST", "/api/notices", json={"title": title}).json()
    url = f"/api/notices/{published['id']}/attachment"
    res = admin_client.post(url, files={"file": ("flyer.png", PNG)})
    assert res.status_code == 400 and "image description" in res.json()["detail"]
    res = admin_client.post(url, files={"file": ("flyer.png", PNG)}, data={"alt_text": "Flyer: open house May 3"})
    assert res.status_code == 200 and res.json()["attachment_alt"] == "Flyer: open house May 3"

    draft = admin_client.post("/api/notices", json={"title": title, "is_published": False}).json()
    res = admin_client.post(f"/api/notices/{draft['id']}/attachment", files={"file": ("flyer.png", PNG)})
    assert res.status_code == 200, res.text
    res = agree(admin_client, "PATCH", f"/api/notices/{draft['id']}", json={"is_published": True})
    assert res.status_code == 400
    res = agree(admin_client, "PATCH",
        f"/api/notices/{draft['id']}", json={"is_published": True, "attachment_alt": "Flyer: open house May 3"}
    )
    assert res.status_code == 200, res.text


def test_placeholder_alt_text_is_warned_about_and_not_published(admin_client, api_app):
    from fastapi.testclient import TestClient

    prefix = f"Ch {uuid.uuid4().hex[:6]}"
    chapter = admin_client.post(
        "/api/codification/chapters", json={"code_prefix": prefix, "title": "Land", "is_published": True}
    ).json()
    res = agree(
        admin_client, "POST", "/api/codification/sections",
        json={
            "chapter_id": chapter["id"], "section_number": "900", "title": "Flood", "is_published": True,
            "body": "![alternative text](/api/codification/images/1/0123456789ab.png)",
        },
    )
    assert res.status_code == 201, res.text
    assert res.json()["warnings"]
    public = TestClient(api_app).get("/api/codification/public").json()
    body = [s["body"] for c in public["chapters"] if c["id"] == chapter["id"] for s in c["sections"]][0]
    assert "alternative text" not in body and "without a description" in body


def test_permit_application_to_pdf_workflow(applicant_client, admin_client):
    catalog = applicant_client.get("/api/permits/public/catalog")
    assert catalog.status_code == 200
    types = catalog.json().get("types") or catalog.json().get("permit_types") or []
    uses = catalog.json().get("uses") or []
    if not types or not uses:
        return  # No permit types/uses seeded in blank DB

    ptype_id = types[0]["id"]
    matching_uses = [u for u in uses if u.get("permit_type_id") in (None, ptype_id)]
    if not matching_uses:
        matching_uses = uses
    puse_id = matching_uses[0]["id"]
    ptype_id = matching_uses[0].get("permit_type_id") or ptype_id
    created = applicant_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype_id,
            "permit_use_id": puse_id,
            "applicant_name": "Test Resident",
            "applicant_email": "resident@example.com",
            "property_address": "456 Oak Ave",
            "description": "Deck replacement",
            "accepted_terms": True,
        },
    )
    assert created.status_code == 201, created.text
    permit_id = created.json()["id"]

    pdf = admin_client.get(f"/api/permits/{permit_id}/pdf")
    assert pdf.status_code == 200
    assert pdf.content[:4] == b"%PDF"


def test_agenda_minutes_and_pdf_export(admin_client):
    prefs = admin_client.get("/api/agendas/preferences").json()
    governing_body = (prefs.get("bodies") or ["City Council"])[0]
    ag = agree(
        admin_client, "POST", "/api/agendas",
        json={"title": f"PDF Test Meeting {uuid.uuid4().hex[:6]}", "body": governing_body, "meeting_date": "2026-12-20"},
    )
    assert ag.status_code == 201, ag.text
    ag_id = ag.json()["id"]

    pdf = admin_client.get(f"/api/agendas/{ag_id}/pdf")
    assert pdf.status_code in (200, 404)
    if pdf.status_code == 200:
        assert pdf.content[:4] == b"%PDF"

    minutes_pdf = admin_client.get(f"/api/agendas/{ag_id}/minutes.pdf")
    assert minutes_pdf.status_code == 200, minutes_pdf.text
    assert minutes_pdf.content[:4] == b"%PDF"

    compliance = admin_client.get(f"/api/agendas/{ag_id}/minutes.pdf/compliance")
    assert compliance.status_code == 200, compliance.text

    agree(admin_client, "DELETE", f"/api/agendas/{ag_id}")


def test_permit_certificate_of_occupancy_and_foia_fulfillment_upload(anon_client, applicant_client, admin_client):
    # FOIA public submission -> admin fulfillment file upload -> status fulfilled -> public download
    foia = anon_client.post(
        "/api/records/requests/public",
        json={
            "requester_name": "Alex Citizen",
            "requester_email": "alex@example.com",
            "subject": "Road Paving Records",
            "description": "2026 paving contract",
        },
    )
    assert foia.status_code == 201, foia.text
    req_num = foia.json()["request_number"]
    reqs = admin_client.get("/api/records/requests").json()
    req_id = next(r["id"] for r in reqs if r["request_number"] == req_num)

    up = agree(
        admin_client, "POST", f"/api/records/requests/{req_id}/fulfillment-file",
        files={"file": ("response.pdf", small_pdf("test"), "application/pdf")},
    )
    assert up.status_code == 200, up.text

    patch = admin_client.patch(f"/api/records/requests/{req_id}", json={"status": "fulfilled"})
    assert patch.status_code == 200, patch.text

    dl = anon_client.get(f"/api/records/requests/public-download/{req_num}")
    assert dl.status_code == 200, dl.text
    assert dl.content.startswith(b"%PDF")

    agree(admin_client, "DELETE", f"/api/records/requests/{req_id}")

    # Certificate of Occupancy PDF on a permit
    catalog = applicant_client.get("/api/permits/public/catalog").json()
    types = catalog.get("types") or catalog.get("permit_types") or []
    uses = catalog.get("uses") or []
    if types and uses:
        puse_id = uses[0]["id"]
        ptype_id = uses[0].get("permit_type_id") or types[0]["id"]
        created = applicant_client.post(
            "/api/permits",
            json={
                "permit_type_id": ptype_id,
                "permit_use_id": puse_id,
                "applicant_name": "CO Resident",
                "applicant_email": "co@example.com",
                "property_address": "789 Pine Ln",
                "description": "New garage",
                "accepted_terms": True,
            },
        )
        assert created.status_code == 201, created.text
        pid = created.json()["id"]
        co_pdf = admin_client.get(f"/api/permits/{pid}/certificate-of-occupancy")
        assert co_pdf.status_code in (200, 400)
        if co_pdf.status_code == 200:
            assert co_pdf.content[:4] == b"%PDF"


def test_multi_tenant_isolation_when_enabled(admin_client):
    if os.environ.get("MULTI_TENANT", "").strip().lower() != "true":
        return
    slug = f"city_{uuid.uuid4().hex[:6]}"
    res = admin_client.post(
        "/api/platform/tenants",
        json={"slug": slug, "name": f"City of {slug}"},
    )
    assert res.status_code in (201, 403)


def test_uploaded_standalone_agenda_packet_pdf(admin_client, anon_client):
    """Uploading an existing agenda PDF serves it directly until reverted."""
    created = agree(
        admin_client, "POST", "/api/agendas",
        json={"title": "Standalone Upload Agenda", "body": "City Council", "meeting_date": "2026-08-01"},
    )
    assert created.status_code == 201
    aid = created.json()["id"]
    agree(admin_client, "PATCH", f"/api/agendas/{aid}", json={"status": "Finalized Agendas"})

    import io

    from pypdf import PdfWriter

    _buf = io.BytesIO()
    _w = PdfWriter()
    _w.add_blank_page(width=612, height=792)
    _w.write(_buf)
    sample_pdf = _buf.getvalue()
    up = agree(
        admin_client, "POST",
        f"/api/agendas/{aid}/packet-pdf",
        files={"file": ("existing_council_agenda.pdf", sample_pdf, "application/pdf")},
        reason="Standalone packet upload test fixture",
    )
    assert up.status_code == 200
    assert up.json()["has_uploaded_packet"] is True
    assert up.json()["uploaded_packet_name"] == "existing_council_agenda.pdf"

    # Both staff and public packet.pdf return the exact uploaded PDF bytes
    staff_pdf = admin_client.get(f"/api/agendas/{aid}/packet.pdf")
    assert staff_pdf.status_code == 200
    assert staff_pdf.content == sample_pdf

    pub_pdf = anon_client.get(f"/api/agendas/public/{aid}/packet.pdf")
    assert pub_pdf.status_code == 200
    assert pub_pdf.content == sample_pdf

    # Reverting restores assembled PDF generation
    rev = agree(admin_client, "DELETE", f"/api/agendas/{aid}/packet-pdf")
    assert rev.status_code == 200
    assert rev.json()["has_uploaded_packet"] is False
    assembled = admin_client.get(f"/api/agendas/{aid}/packet.pdf")
    assert assembled.status_code == 200
    assert assembled.content != sample_pdf


def test_uploaded_standalone_minutes_pdf(admin_client, anon_client):
    """Uploading an existing minutes PDF serves it directly until reverted."""
    created = agree(
        admin_client, "POST", "/api/agendas",
        json={"title": "Standalone Upload Minutes", "body": "City Council", "meeting_date": "2026-08-02"},
    )
    assert created.status_code == 201
    aid = created.json()["id"]
    agree(admin_client, "PATCH", f"/api/agendas/{aid}", json={"status": "Finalized Agendas"})

    bad = admin_client.post(
        f"/api/agendas/{aid}/minutes-pdf",
        files={"file": ("not_a_pdf.txt", b"hello world", "text/plain")},
    )
    assert bad.status_code == 400

    import io

    from pypdf import PdfWriter

    _buf = io.BytesIO()
    _w = PdfWriter()
    _w.add_blank_page(width=612, height=792)
    _w.write(_buf)
    sample_pdf = _buf.getvalue()
    up = agree(
        admin_client, "POST",
        f"/api/agendas/{aid}/minutes-pdf",
        files={"file": ("approved_council_minutes.pdf", sample_pdf, "application/pdf")},
        reason="Standalone minutes upload test fixture",
    )
    assert up.status_code == 200
    assert up.json()["has_uploaded_minutes"] is True
    assert up.json()["uploaded_minutes_name"] == "approved_council_minutes.pdf"

    detail = admin_client.get(f"/api/agendas/{aid}")
    assert detail.status_code == 200
    assert detail.json()["has_uploaded_minutes"] is True
    assert detail.json()["uploaded_minutes_name"] == "approved_council_minutes.pdf"

    # Both staff and public minutes.pdf return the exact uploaded PDF bytes
    staff_pdf = admin_client.get(f"/api/agendas/{aid}/minutes.pdf")
    assert staff_pdf.status_code == 200
    assert staff_pdf.content == sample_pdf

    # Approve minutes before verifying public access to uploaded minutes.pdf
    appr = agree(admin_client, "PATCH", f"/api/agendas/{aid}", json={"minutes_status": "approved"})
    assert appr.status_code == 200
    pub_pdf = anon_client.get(f"/api/agendas/public/{aid}/minutes.pdf")
    assert pub_pdf.status_code == 200
    assert pub_pdf.content == sample_pdf

    # Reverting restores generated minutes PDF
    rev = agree(admin_client, "DELETE", f"/api/agendas/{aid}/minutes-pdf")
    assert rev.status_code == 200
    assert rev.json()["has_uploaded_minutes"] is False
    generated = admin_client.get(f"/api/agendas/{aid}/minutes.pdf")
    assert generated.status_code == 200
    assert generated.content[:4] == b"%PDF"
    assert generated.content != sample_pdf


def test_archive_agenda_item_to_records(admin_client, anon_client):
    """Archiving an agenda item copies the record and its attached PDFs into Public Records."""
    ag = agree(
        admin_client, "POST", "/api/agendas",
        json={"title": "Contract Approval Meeting", "body": "City Council", "meeting_date": "2026-08-15"},
    )
    assert ag.status_code == 201
    aid = ag.json()["id"]

    it = admin_client.post(
        f"/api/agendas/{aid}/items",
        json={"title": "Approve Paving Contract", "section": "New Business", "description": "2026 street paving."},
    )
    assert it.status_code == 201
    iid = it.json()["items"][0]["id"]

    import io

    from pypdf import PdfWriter

    _buf = io.BytesIO()
    _w = PdfWriter()
    _w.add_blank_page(width=612, height=792)
    _w.write(_buf)
    sample_pdf = _buf.getvalue()
    doc = agree(
        admin_client, "POST",
        f"/api/agendas/{aid}/items/{iid}/documents",
        files={"file": ("paving_contract.pdf", sample_pdf, "application/pdf")},
        data={"title": "Signed Paving Contract"}, reason="Archive contract test fixture",
    )
    assert doc.status_code == 201
    finalize(admin_client, aid)

    arch = agree(admin_client, "POST",
        f"/api/agendas/{aid}/items/{iid}/archive-to-records",
        json={"category": "Contract", "doc_number": "CTR-2026-99", "counterparty": "Midwest Paving", "is_public": True},
    )
    assert arch.status_code == 201
    data = arch.json()
    assert data["copied_files"] == 1
    assert data["category"] == "Contract"

    pub_recs = anon_client.get("/api/records/public").json()
    matched = [r for r in pub_recs if r["id"] == data["record_id"]]
    assert len(matched) == 1
    assert matched[0]["doc_number"] == "CTR-2026-99"
    assert len(matched[0]["files"]) == 1
    fid = matched[0]["files"][0]["id"]
    dl = anon_client.get(f"/api/records/public/files/{fid}/download")
    assert dl.status_code == 200
    assert dl.content == sample_pdf


def test_search_uploaded_agenda_pdf_public_and_ai(anon_client, admin_client):
    import fitz
    from app import ai_assistant

    token = f"ZirconiumMain{uuid.uuid4().hex[:6]}"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), f"Resolution approving {token} infrastructure replacement project.")
    pdf_bytes = doc.tobytes()
    doc.close()

    ag = agree(
        admin_client, "POST", "/api/agendas",
        json={"title": "PDF Search Test Meeting", "body": "City Council", "meeting_date": "2026-12-20"},
    )
    assert ag.status_code == 201, ag.text
    aid = ag.json()["id"]

    # Upload packet PDF before finalizing -> public search & public AI should NOT see draft
    up = agree(
        admin_client, "POST",
        f"/api/agendas/{aid}/packet-pdf",
        files={"file": ("packet.pdf", pdf_bytes, "application/pdf")},
        reason="PDF search indexing test fixture",
    )
    assert up.status_code == 200, up.text

    pub_draft = anon_client.get(f"/api/public/search?q={token}")
    assert pub_draft.status_code == 200
    assert not any(r.get("id") == aid and r.get("module_id") == "agendas" for r in pub_draft.json()["results"])

    # Staff AI tool CAN see draft
    staff_res, _ = ai_assistant.execute_tool(
        "search_agendas", {"query": token}, {"id": 1, "username": "admin", "role": "admin", "permissions": ["*"]}
    )
    assert staff_res["ok"] is True
    assert any(a["id"] == aid and token.lower() in a["packet_excerpt"].lower() for a in staff_res["agendas"])

    # Public AI tool CANNOT see draft
    pub_ai_draft, _ = ai_assistant.execute_tool("search_agendas", {"query": token}, ai_assistant.PUBLIC_USER)
    assert pub_ai_draft["ok"] is True
    assert not any(a["id"] == aid for a in pub_ai_draft["agendas"])

    # Finalize agenda -> both public search and public AI CAN see it
    fin = agree(admin_client, "PATCH", f"/api/agendas/{aid}", json={"status": "Finalized Agendas", "minutes_status": "approved"})
    assert fin.status_code == 200, fin.text

    pub_search = anon_client.get(f"/api/public/search?q={token}")
    assert pub_search.status_code == 200
    matches = [r for r in pub_search.json()["results"] if r.get("id") == aid and r.get("module_id") == "agendas"]
    assert len(matches) == 1
    assert token.lower() in matches[0]["subtitle"].lower()

    pub_ai, _ = ai_assistant.execute_tool("search_agendas", {"query": token}, ai_assistant.PUBLIC_USER)
    assert pub_ai["ok"] is True
    assert any(a["id"] == aid and token.lower() in a["packet_excerpt"].lower() for a in pub_ai["agendas"])

    # Revert packet PDF -> cleared text should no longer match
    rev = agree(admin_client, "DELETE", f"/api/agendas/{aid}/packet-pdf")
    assert rev.status_code == 200
    pub_after = anon_client.get(f"/api/public/search?q={token}")
    assert not any(r.get("id") == aid and r.get("module_id") == "agendas" for r in pub_after.json()["results"])


def test_agenda_pdf_preserves_item_description_line_breaks(admin_client):
    import fitz

    ag = agree(
        admin_client, "POST", "/api/agendas",
        json={"title": "Line Break PDF Meeting", "body": "City Council", "meeting_date": "2026-12-22"},
    )
    assert ag.status_code == 201, ag.text
    aid = ag.json()["id"]

    it = admin_client.post(
        f"/api/agendas/{aid}/items",
        json={
            "title": "Wildwood Park Excavation",
            "section": "New Business",
            "description": "First paragraph line.\n\nSecond paragraph line.",
        },
    )
    assert it.status_code == 201, it.text

    pdf_res = admin_client.get(f"/api/agendas/{aid}/packet.pdf")
    assert pdf_res.status_code == 200, pdf_res.text
    doc = fitz.open(stream=pdf_res.content, filetype="pdf")
    try:
        full_text = "\n".join(page.get_text("text") for page in doc)
    finally:
        doc.close()
    assert "First paragraph line.\n" in full_text
    assert "Second paragraph line." in full_text
    assert "First paragraph line. Second paragraph line." not in full_text


def test_finalized_agenda_pdf_caching_and_invalidation(admin_client, anon_client, monkeypatch):
    import fitz
    from app.modules.agendas import packets

    ag = agree(
        admin_client, "POST", "/api/agendas",
        json={"title": "Cached Packet Meeting", "body": "City Council", "meeting_date": "2026-12-23"},
    )
    assert ag.status_code == 201, ag.text
    aid = ag.json()["id"]

    it = admin_client.post(
        f"/api/agendas/{aid}/items",
        json={"title": "Original Cached Item", "section": "New Business"},
    )
    assert it.status_code == 201, it.text
    item_id = it.json()["items"][-1]["id"]

    fin = agree(admin_client, "PATCH", f"/api/agendas/{aid}", json={"status": "Finalized Agendas", "minutes_status": "approved"})
    assert fin.status_code == 200, fin.text

    # Pre-generate & cache summary, full packet, and minutes PDFs
    packets.make_agenda_pdfs(aid)

    # Subsequent public requests must be served from storage cache without re-rendering
    def _fail_if_rendered(*_a, **_kw):
        raise AssertionError("Expected cached PDF hit, but PDF renderer was invoked")

    monkeypatch.setattr(packets, "build_agenda_packet_pdf", _fail_if_rendered)
    monkeypatch.setattr(packets, "build_minutes_pdf", _fail_if_rendered)

    for url in (
        f"/api/agendas/public/{aid}/packet.pdf",
        f"/api/agendas/public/{aid}/packet.pdf?summary=1",
        f"/api/agendas/public/{aid}/minutes.pdf",
    ):
        r = anon_client.get(url)
        assert r.status_code == 200, url
        assert r.content[:4] == b"%PDF"
        assert "public, max-age=60" in (r.headers.get("cache-control") or "")

    # Updating an item must invalidate the fingerprint and re-render with the new title
    monkeypatch.undo()
    upd = admin_client.patch(
        f"/api/agendas/{aid}/items/{item_id}",
        json={"title": "Updated Cached Item"},
    )
    assert upd.status_code == 200, upd.text

    r2 = anon_client.get(f"/api/agendas/public/{aid}/packet.pdf?summary=1")
    assert r2.status_code == 200
    doc = fitz.open(stream=r2.content, filetype="pdf")
    try:
        txt = "\n".join(p.get_text("text") for p in doc)
    finally:
        doc.close()
    assert "Updated Cached Item" in txt

    # Cached agenda PDFs must NOT be included in backup archives
    import io
    import zipfile
    exp = admin_client.get("/api/backup/export")
    assert exp.status_code == 200
    with zipfile.ZipFile(io.BytesIO(exp.content), "r") as zf:
        assert not any("pdf_cache" in name for name in zf.namelist())


class GeneratedPdfsTests(unittest.TestCase):
    def test_zip_budget_and_weasyprint_url_fetcher_guards(self):
        from app.pdf.typesetting import restricted_weasyprint_url_fetcher
        from app.modules.agendas.agenda_pdf.doc_renderers import _read_zip_xml
        from app.modules.agendas.office_files import check_unpacked_size

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("xl/sheet1.xml", b"A" * 2048)
        raw_zip = buf.getvalue()

        with self.assertRaises(ValueError):
            check_unpacked_size(raw_zip, max_part_bytes=1024, max_total_bytes=4096)
        with self.assertRaises(ValueError):
            check_unpacked_size(raw_zip, max_part_bytes=4096, max_total_bytes=1024)
        check_unpacked_size(raw_zip, max_part_bytes=4096, max_total_bytes=4096)

        with zipfile.ZipFile(io.BytesIO(raw_zip), "r") as zf:
            with mock.patch("app.modules.agendas.agenda_pdf.doc_renderers.MAX_PART_BYTES", 1024):
                with self.assertRaises(ValueError):
                    _read_zip_xml(zf, "xl/sheet1.xml")

        for blocked_url in (
            "file:///sample/local.txt",
            "http://example.invalid/resource",
            "https://example.com/pixel.png",
            "ftp://example.com/file",
        ):
            with self.assertRaises(ValueError):
                restricted_weasyprint_url_fetcher(blocked_url)

    def test_pdf_renderer_truncation_and_error_sanitization(self):
        try:
            from app.modules.agendas.agenda_pdf import doc_renderers
            from pypdf import PdfReader
        except ImportError:
            self.skipTest("PDF dependencies not installed in local python environment")

        def _pdf_text(data: bytes) -> str:
            reader = PdfReader(io.BytesIO(data))
            return "\n".join(page.extract_text() or "" for page in reader.pages)

        item = {"position": 1}
        doc = {"position": 1, "title": "Deck", "filename": "deck.pptx"}

        # Malformed inputs produce generic notices without raw exception text
        txt_pptx = _pdf_text(doc_renderers.render_pptx_pdf(item, doc, b"not-a-zip"))
        self.assertIn("[Unable to read PPTX attachment]", txt_pptx)
        self.assertNotIn("BadZipFile", txt_pptx)

        txt_xlsx = _pdf_text(doc_renderers.render_xlsx_pdf(item, {**doc, "filename": "bad.xlsx"}, b"not-a-zip"))
        self.assertIn("[Unable to read XLSX attachment]", txt_xlsx)
        self.assertNotIn("BadZipFile", txt_xlsx)

        txt_img = _pdf_text(doc_renderers.render_image_pdf(item, {**doc, "filename": "bad.png"}, b"not-an-image"))
        self.assertIn("[Unable to embed image attachment]", txt_img)
        self.assertNotIn("UnidentifiedImageError", txt_img)

        # Slide cap truncates excess slides
        orig_slides = doc_renderers._MAX_PPTX_SLIDES
        orig_rows = doc_renderers._MAX_TABLE_ROWS
        try:
            doc_renderers._MAX_PPTX_SLIDES = 2
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for i in range(1, 5):
                    xml = (
                        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
                        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                        f"<a:p><a:r><a:t>SlideBody{i}</a:t></a:r></a:p></p:sld>"
                    )
                    zf.writestr(f"ppt/slides/slide{i}.xml", xml)
            txt_slides = _pdf_text(doc_renderers.render_pptx_pdf(item, doc, buf.getvalue()))
            self.assertIn("SlideBody1", txt_slides)
            self.assertIn("SlideBody2", txt_slides)
            self.assertNotIn("SlideBody3", txt_slides)
            self.assertIn("truncated to first 2 slides", txt_slides)

            # CSV row cap truncates excess rows
            doc_renderers._MAX_TABLE_ROWS = 5
            csv_data = "\n".join(["ColA,ColB"] + [f"Row{i},Val{i}" for i in range(1, 20)]).encode("utf-8")
            txt_csv = _pdf_text(doc_renderers.render_csv_pdf(item, {**doc, "filename": "a.csv"}, csv_data))
            self.assertIn("Row1", txt_csv)
            self.assertNotIn("Row15", txt_csv)
            self.assertIn("truncated to first 5 rows", txt_csv)
        finally:
            doc_renderers._MAX_PPTX_SLIDES = orig_slides
            doc_renderers._MAX_TABLE_ROWS = orig_rows

    def test_esc_escapes_quotes_preventing_html_attribute_breakout(self):
        from app.modules.agendas.agenda_pdf.doc_renderers import escape_html

        payload = 'photo" style="position:fixed" data-x=\'1\''
        escaped = escape_html(payload)
        self.assertNotIn('"', escaped)
        self.assertNotIn("'", escaped)
        self.assertIn("&quot;", escaped)
        self.assertIn("&#x27;", escaped)

    def test_image_pixel_cap_and_downsampling(self):
        from app.modules.agendas.agenda_pdf import doc_renderers

        self.assertLessEqual(PILImage.MAX_IMAGE_PIXELS, 40_000_000)

        img = PILImage.new("RGB", (3200, 2400), color=(10, 20, 30))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        b64 = doc_renderers._image_bytes_to_png_b64(buf.getvalue())
        out_bytes = base64.b64decode(b64)
        with PILImage.open(io.BytesIO(out_bytes)) as out_im:
            self.assertLessEqual(out_im.width, 2000)
            self.assertLessEqual(out_im.height, 2000)

    def test_minutes_qr_url_resolves_tenant_domain_in_multitenant_mode(self):
        from app.modules.agendas.agenda_pdf.packet_and_minutes import resolve_minutes_base_url
        from app.tenancy import tenant_context

        env = {
            "APP_BASE_URL": "https://portal.example.com",
            "MULTI_TENANT": "true",
            "TENANT_BASE_DOMAIN": "example.com",
        }
        with patch.dict(os.environ, env, clear=False):
            with tenant_context("oak_ridge", "tenant_oak_ridge"):
                mock_conn = MagicMock()
                mock_conn.__enter__.return_value = mock_conn
                mock_conn.execute.return_value.fetchone.return_value = {"custom_domain": "oakridge.gov"}
                with patch("app.tenancy.pool.reading", return_value=mock_conn):
                    self.assertEqual(resolve_minutes_base_url(), "https://oakridge.gov")

                mock_conn.execute.return_value.fetchone.return_value = {"custom_domain": ""}
                with patch("app.tenancy.pool.reading", return_value=mock_conn):
                    self.assertEqual(resolve_minutes_base_url(), "https://oak-ridge.example.com")

    def test_minutes_pdf_draft_watermark_vs_approved(self):
        sample_agenda = {
            "title": "Regular Council Meeting",
            "body": "City Council",
            "meeting_date": "2026-12-01",
            "meeting_time": "18:30",
            "minutes_attendance": "Present: Mayor, Councilmembers",
            "minutes_notes": "Called to order at 6:30 PM.",
            "items": [
                {
                    "position": 1,
                    "title": "Approve Consent Agenda",
                    "section": "Consent",
                    "minutes_action": "Approved",
                    "minutes_motion_by": "Lee",
                    "minutes_second_by": "Patel",
                    "minutes_vote": "5-0",
                    "minutes_notes": "",
                }
            ],
        }
        draft_pdf = build_minutes_pdf(sample_agenda, lambda _: b"", watermark_draft=True)
        approved_pdf = build_minutes_pdf(sample_agenda, lambda _: b"", watermark_draft=False)
        self.assertTrue(draft_pdf.startswith(b"%PDF"))
        self.assertTrue(approved_pdf.startswith(b"%PDF"))

        draft_text = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(draft_pdf)).pages)
        approved_text = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(approved_pdf)).pages)
        self.assertIn("DRAFT", draft_text)
        self.assertNotIn("DRAFT", approved_text)
        self.assertIn("APPROVED", approved_text)
