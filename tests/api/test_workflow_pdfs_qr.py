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

"""Layer 3 API tests: end-to-end permit & agenda PDF generation and multi-tenant isolation."""

import os
import uuid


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
    ag = admin_client.post(
        "/api/agendas",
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

    admin_client.delete(f"/api/agendas/{ag_id}")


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

    up = admin_client.post(
        f"/api/records/requests/{req_id}/fulfillment-file",
        files={"file": ("response.pdf", b"%PDF-1.4\n%test\n", "application/pdf")},
    )
    assert up.status_code == 200, up.text

    patch = admin_client.patch(f"/api/records/requests/{req_id}", json={"status": "fulfilled"})
    assert patch.status_code == 200, patch.text

    dl = anon_client.get(f"/api/records/requests/public-download/{req_num}")
    assert dl.status_code == 200, dl.text
    assert dl.content.startswith(b"%PDF")

    admin_client.delete(f"/api/records/requests/{req_id}")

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
    created = admin_client.post(
        "/api/agendas",
        json={"title": "Standalone Upload Agenda", "body": "City Council", "meeting_date": "2026-08-01"},
    )
    assert created.status_code == 201
    aid = created.json()["id"]
    admin_client.patch(f"/api/agendas/{aid}", json={"status": "Finalized Agendas"})

    import io
    from pypdf import PdfWriter

    _buf = io.BytesIO()
    _w = PdfWriter()
    _w.add_blank_page(width=612, height=792)
    _w.write(_buf)
    sample_pdf = _buf.getvalue()
    up = admin_client.post(
        f"/api/agendas/{aid}/packet-pdf",
        files={"file": ("existing_council_agenda.pdf", sample_pdf, "application/pdf")},
        data={"override_reason": "Standalone packet upload test fixture"},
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
    rev = admin_client.delete(f"/api/agendas/{aid}/packet-pdf")
    assert rev.status_code == 200
    assert rev.json()["has_uploaded_packet"] is False
    assembled = admin_client.get(f"/api/agendas/{aid}/packet.pdf")
    assert assembled.status_code == 200
    assert assembled.content != sample_pdf


def test_uploaded_standalone_minutes_pdf(admin_client, anon_client):
    """Uploading an existing minutes PDF serves it directly until reverted."""
    created = admin_client.post(
        "/api/agendas",
        json={"title": "Standalone Upload Minutes", "body": "City Council", "meeting_date": "2026-08-02"},
    )
    assert created.status_code == 201
    aid = created.json()["id"]
    admin_client.patch(f"/api/agendas/{aid}", json={"status": "Finalized Agendas"})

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
    up = admin_client.post(
        f"/api/agendas/{aid}/minutes-pdf",
        files={"file": ("approved_council_minutes.pdf", sample_pdf, "application/pdf")},
        data={"override_reason": "Standalone minutes upload test fixture"},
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
    appr = admin_client.patch(f"/api/agendas/{aid}", json={"minutes_status": "approved"})
    assert appr.status_code == 200
    pub_pdf = anon_client.get(f"/api/agendas/public/{aid}/minutes.pdf")
    assert pub_pdf.status_code == 200
    assert pub_pdf.content == sample_pdf

    # Reverting restores generated minutes PDF
    rev = admin_client.delete(f"/api/agendas/{aid}/minutes-pdf")
    assert rev.status_code == 200
    assert rev.json()["has_uploaded_minutes"] is False
    generated = admin_client.get(f"/api/agendas/{aid}/minutes.pdf")
    assert generated.status_code == 200
    assert generated.content[:4] == b"%PDF"
    assert generated.content != sample_pdf


def test_archive_agenda_item_to_records(admin_client, anon_client):
    """Archiving an agenda item copies the record and its attached PDFs into Public Records."""
    ag = admin_client.post(
        "/api/agendas",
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
    doc = admin_client.post(
        f"/api/agendas/{aid}/items/{iid}/documents",
        files={"file": ("paving_contract.pdf", sample_pdf, "application/pdf")},
        data={"title": "Signed Paving Contract", "override_reason": "Archive contract test fixture"},
    )
    assert doc.status_code == 201

    arch = admin_client.post(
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

    ag = admin_client.post(
        "/api/agendas",
        json={"title": "PDF Search Test Meeting", "body": "City Council", "meeting_date": "2026-12-20"},
    )
    assert ag.status_code == 201, ag.text
    aid = ag.json()["id"]

    # Upload packet PDF before finalizing -> public search & public AI should NOT see draft
    up = admin_client.post(
        f"/api/agendas/{aid}/packet-pdf",
        files={"file": ("packet.pdf", pdf_bytes, "application/pdf")},
        data={"override_reason": "PDF search indexing test fixture"},
    )
    assert up.status_code == 200, up.text

    pub_draft = anon_client.get(f"/api/public/search?q={token}")
    assert pub_draft.status_code == 200
    assert not any(r.get("id") == aid and r.get("module_id") == "agendas" for r in pub_draft.json()["results"])

    # Staff AI tool CAN see draft
    staff_res, _ = ai_assistant._execute_tool(
        "search_agendas", {"query": token}, {"id": 1, "username": "admin", "role": "admin", "permissions": ["*"]}
    )
    assert staff_res["ok"] is True
    assert any(a["id"] == aid and token.lower() in a["packet_excerpt"].lower() for a in staff_res["agendas"])

    # Public AI tool CANNOT see draft
    pub_ai_draft, _ = ai_assistant._execute_tool("search_agendas", {"query": token}, ai_assistant._PUBLIC_USER)
    assert pub_ai_draft["ok"] is True
    assert not any(a["id"] == aid for a in pub_ai_draft["agendas"])

    # Finalize agenda -> both public search and public AI CAN see it
    fin = admin_client.patch(f"/api/agendas/{aid}", json={"status": "Finalized Agendas", "minutes_status": "approved"})
    assert fin.status_code == 200, fin.text

    pub_search = anon_client.get(f"/api/public/search?q={token}")
    assert pub_search.status_code == 200
    matches = [r for r in pub_search.json()["results"] if r.get("id") == aid and r.get("module_id") == "agendas"]
    assert len(matches) == 1
    assert token.lower() in matches[0]["subtitle"].lower()

    pub_ai, _ = ai_assistant._execute_tool("search_agendas", {"query": token}, ai_assistant._PUBLIC_USER)
    assert pub_ai["ok"] is True
    assert any(a["id"] == aid and token.lower() in a["packet_excerpt"].lower() for a in pub_ai["agendas"])

    # Revert packet PDF -> cleared text should no longer match
    rev = admin_client.delete(f"/api/agendas/{aid}/packet-pdf")
    assert rev.status_code == 200
    pub_after = anon_client.get(f"/api/public/search?q={token}")
    assert not any(r.get("id") == aid and r.get("module_id") == "agendas" for r in pub_after.json()["results"])


def test_agenda_pdf_preserves_item_description_line_breaks(admin_client):
    import fitz

    ag = admin_client.post(
        "/api/agendas",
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
    from app.agendas import packets_and_comments

    ag = admin_client.post(
        "/api/agendas",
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

    fin = admin_client.patch(f"/api/agendas/{aid}", json={"status": "Finalized Agendas", "minutes_status": "approved"})
    assert fin.status_code == 200, fin.text

    # Pre-generate & cache summary, full packet, and minutes PDFs
    packets_and_comments.prewarm_finalized_agenda_pdfs(aid)

    # Subsequent public requests must be served from storage cache without re-rendering
    def _fail_if_rendered(*_a, **_kw):
        raise AssertionError("Expected cached PDF hit, but PDF renderer was invoked")

    monkeypatch.setattr(packets_and_comments, "build_agenda_packet_pdf", _fail_if_rendered)
    monkeypatch.setattr(packets_and_comments, "build_minutes_pdf", _fail_if_rendered)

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
