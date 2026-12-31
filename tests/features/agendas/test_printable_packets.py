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

"""Generated documents appear inline in packet.pdf, and packet-print.pdf merges attached PDFs with access checks."""

import io
import json

import pymupdf
import pytest
from pypdf import PdfReader

from app.modules.agendas.agenda_pdf import packet_and_minutes
from app.modules.agendas.packet_merge import inline_generated_doc_html, merge_packet_with_attachments
from tests.support.agendas import finalize, make_agenda
from tests.support.platform import sign_up


def _pdf_text(pdf: bytes) -> str:
    return " ".join(" ".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(pdf)).pages).split())


def _one_page_pdf(label: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), label)
    return doc.tobytes()


def test_generated_document_renders_inline_in_packet_without_double_city_prefix(admin_client):
    admin_client.put("/api/agendas/preferences", json={"city_name": "City of Birchwood"})
    agenda = make_agenda(admin_client, "Winter Resolution")
    item_id = agenda["items"][0]["id"]

    made = admin_client.post(
        f"/api/agendas/{agenda['id']}/items/{item_id}/generate-document",
        json={
            "doc_kind": "resolution",
            "doc_number": "2027-01",
            "title": "Snow Routes",
            "body": "Adopted by {{city_name_caps}} for winter maintenance.",
        },
    )
    assert made.status_code == 201, made.text

    packet = admin_client.get(f"/api/agendas/{agenda['id']}/packet.pdf")
    assert packet.status_code == 200
    text = _pdf_text(packet.content)
    assert "CITY OF BIRCHWOOD" not in text
    assert "Adopted by BIRCHWOOD for winter maintenance." in text
    assert "separate file" not in text


def test_inline_generated_doc_html_returns_none_without_object_key():
    called = []

    def fetch(key: str) -> bytes:
        called.append(key)
        return json.dumps({"title": "Unexpected", "body": "Should not load"}).encode("utf-8")

    assert inline_generated_doc_html({"doc_type": "PDF", "object_key": ""}, fetch) is None
    assert inline_generated_doc_html({"doc_type": "PDF", "object_key": "   "}, fetch) is None
    assert called == []


def test_non_pdf_attachment_is_not_treated_as_inline_generated_doc(monkeypatch):
    monkeypatch.setattr(packet_and_minutes, "html_to_pdf_bytes", lambda html, **_: html)
    checked = []

    def spy(doc, _fetch):
        checked.append(doc["doc_type"])
        return "<div class='legislative-doc'>Inline text</div>"

    monkeypatch.setattr(packet_and_minutes, "inline_generated_doc_html", spy)

    agenda = {
        "id": 1,
        "title": "Meeting",
        "items": [
            {
                "position": 1,
                "title": "Notes",
                "documents": [
                    {"id": 1, "position": 1, "title": "Note", "filename": "note.txt", "doc_type": "TEXT", "object_key": "k1"},
                ],
            }
        ],
    }
    html = packet_and_minutes.build_agenda_packet_pdf(agenda, lambda _key: b"Plain note body")
    assert "Plain note body" in html
    assert checked == []


def test_inline_generated_doc_counts_both_text_and_heavy_size(monkeypatch):
    block = "<table><tr><td>Cell</td></tr></table>"
    monkeypatch.setattr(packet_and_minutes, "inline_generated_doc_html", lambda _doc, _fetch: block)

    doc = {"id": 1, "position": 1, "title": "Res", "filename": "res.pdf", "doc_type": "PDF", "object_key": "k1"}
    html, added = packet_and_minutes._embedded_attachment({"id": 1}, doc, lambda _k: b"", "", 0)
    text, heavy = packet_and_minutes._sizes(block)
    assert html == block
    assert heavy > 0
    assert added == text + heavy


def test_merge_packet_with_attachments_appends_only_pdfs_with_bookmarks():
    base = _one_page_pdf("Base Packet")
    extra_pdf = _one_page_pdf("Attached Resolution")
    agenda = {
        "items": [
            {
                "position": 1,
                "documents": [
                    {"position": 1, "doc_type": "TEXT", "object_key": "txt-1", "title": "Text Note"},
                    {"position": 2, "doc_type": "PDF", "object_key": "pdf-1", "title": "Attached Res"},
                ],
            }
        ]
    }
    files = {"txt-1": b"Not a PDF", "pdf-1": extra_pdf}

    merged = merge_packet_with_attachments(base, agenda, files.__getitem__)
    reader = PdfReader(io.BytesIO(merged))
    assert len(reader.pages) == 2
    assert "Base Packet" in (reader.pages[0].extract_text() or "")
    assert "Attached Resolution" in (reader.pages[1].extract_text() or "")
    outline_titles = [item.title for item in reader.outline if hasattr(item, "title")]
    assert outline_titles == ["Agenda Packet", "1.2 Attached Res"]


def test_print_packet_access_follows_finalization_and_manage_permission(admin_client, anon_client):
    agenda = make_agenda(admin_client, "Budget")
    aid = agenda["id"]
    viewer = sign_up("non_admin_staff", "agendas.view")
    manager = sign_up("non_admin_staff", "agendas.manage")

    assert anon_client.get(f"/api/agendas/public/{aid}/packet-print.pdf").status_code == 403
    assert viewer.get(f"/api/agendas/{aid}/packet-print.pdf").status_code == 403
    assert manager.get(f"/api/agendas/{aid}/packet-print.pdf").status_code == 200

    finalize(admin_client, aid)
    pub_resp = anon_client.get(f"/api/agendas/public/{aid}/packet-print.pdf")
    assert pub_resp.status_code == 200
    assert pub_resp.headers.get("vary") == "Host"
    cd = pub_resp.headers.get("content-disposition", "")
    assert cd.count("filename=") == 1
    assert viewer.get(f"/api/agendas/{aid}/packet-print.pdf").status_code == 200


def test_public_print_packet_hides_attachments_on_uploaded_packet_and_archived_docs(admin_client, anon_client):
    from tests.support.payments import sql
    from tests.support.questions import agree

    agenda = make_agenda(admin_client, "Redacted Packet")
    aid = agenda["id"]
    item_id = agenda["items"][0]["id"]

    attached = agree(
        admin_client,
        "POST",
        f"/api/agendas/{aid}/items/{item_id}/documents",
        reason="Test attachment for printable packet verification",
        files={"file": ("secret_raw.pdf", _one_page_pdf("Withheld Raw Attachment"), "application/pdf")},
        data={"title": "Raw Attachment"},
    )
    assert attached.status_code == 201, attached.text
    doc_id = attached.json()["items"][0]["documents"][0]["id"]

    uploaded = agree(
        admin_client,
        "POST",
        f"/api/agendas/{aid}/packet-pdf",
        reason="Test replacement packet for printable packet verification",
        files={"file": ("published_packet.pdf", _one_page_pdf("Replacement Official Packet"), "application/pdf")},
    )
    assert uploaded.status_code == 200, uploaded.text
    finalize(admin_client, aid)

    pub_resp = anon_client.get(f"/api/agendas/public/{aid}/packet-print.pdf")
    assert pub_resp.status_code == 200
    text = _pdf_text(pub_resp.content)
    assert "Replacement Official Packet" in text
    assert "Withheld Raw Attachment" not in text

    # Revert to assembled packet and mark the attachment as archived_web; public print packet omits it.
    reverted = admin_client.delete(f"/api/agendas/{aid}/packet-pdf")
    assert reverted.status_code in (200, 409)
    sql("UPDATE agendas SET uploaded_packet_key = '' WHERE id = %s", aid)
    sql(
        "INSERT INTO pdf_triage_status (source_type, source_id, triage_status, exemption_type, exempt_reason) "
        "VALUES ('agenda_document', %s, 'archived_exempt', 'archived_web', 'Historic reference')",
        doc_id,
    )
    pub_resp_archived = anon_client.get(f"/api/agendas/public/{aid}/packet-print.pdf")
    assert pub_resp_archived.status_code == 200
    assert "Withheld Raw Attachment" not in _pdf_text(pub_resp_archived.content)


def test_merge_packet_with_attachments_enforces_page_limit(monkeypatch):
    import pytest
    from fastapi import HTTPException
    from app.modules.agendas import packet_merge

    monkeypatch.setattr(packet_merge, "MAX_PRINT_PACKET_PAGES", 1)
    base = _one_page_pdf("Base")
    extra = _one_page_pdf("Extra")
    agenda = {"items": [{"position": 1, "documents": [{"id": 1, "position": 1, "doc_type": "PDF", "object_key": "k1"}]}]}
    with pytest.raises(HTTPException) as exc:
        packet_merge.merge_packet_with_attachments(base, agenda, lambda _k: extra)
    assert exc.value.status_code == 413


def test_generated_doc_sidecar_kept_by_storage_and_removed_with_doc(admin_client):
    from app.registry import file_use
    from app.backup import storage_admin
    from app.db import pool
    from app.storage import document_bucket, document_storage

    agenda = make_agenda(admin_client, "Sidecar Check")
    aid = agenda["id"]
    item_id = agenda["items"][0]["id"]
    made = admin_client.post(
        f"/api/agendas/{aid}/items/{item_id}/generate-document",
        json={"doc_kind": "resolution", "doc_number": "2027-99", "title": "Sidecar Test", "body": "Body text."},
    )
    assert made.status_code == 201, made.text
    doc = made.json()["items"][0]["documents"][0]
    sidecar = f"{doc['object_key']}.source.json"

    with pool.connection() as conn:
        assert file_use.unused_files(conn, [sidecar]) == []
        refs, _ = storage_admin._collect_referenced_keys(conn)
        assert sidecar in refs
        # Audit entry recorded for generation
        row = conn.execute(
            "SELECT action FROM core_audit_log WHERE action = 'agenda.document_generated' AND target_id = %s",
            (str(doc["id"]),),
        ).fetchone()
        assert row is not None

    # Deleting the document cleans up the sidecar as well
    from tests.support.questions import agree

    deleted = agree(admin_client, "DELETE", f"/api/agendas/{aid}/items/{item_id}/documents/{doc['id']}")
    assert deleted.status_code == 200
    assert sidecar not in {o.object_name for o in document_storage().list_objects(document_bucket(), recursive=True)}


def test_public_print_packet_honors_archived_packet_and_reuses_cache(admin_client, anon_client, monkeypatch):
    from app.modules.agendas import packet_merge
    from tests.support.payments import sql
    from tests.support.questions import agree

    agenda = make_agenda(admin_client, "Cached Print Packet")
    aid = agenda["id"]
    item_id = agenda["items"][0]["id"]
    attached = agree(
        admin_client,
        "POST",
        f"/api/agendas/{aid}/items/{item_id}/documents",
        reason="Test attachment for cached print packet verification",
        files={"file": ("attach.pdf", _one_page_pdf("Cached Attachment"), "application/pdf")},
        data={"title": "Cached Attachment"},
    )
    assert attached.status_code == 201, attached.text
    finalize(admin_client, aid)

    first = anon_client.get(f"/api/agendas/public/{aid}/packet-print.pdf")
    assert first.status_code == 200
    assert "host" in first.headers.get("vary", "").lower()

    def _boom(*_args, **_kwargs):
        raise AssertionError("should reuse cached print packet")

    monkeypatch.setattr(packet_merge, "merge_packet_with_attachments", _boom)
    second = anon_client.get(f"/api/agendas/public/{aid}/packet-print.pdf")
    assert second.status_code == 200
    assert second.content == first.content

    uploaded = agree(
        admin_client,
        "POST",
        f"/api/agendas/{aid}/packet-pdf",
        reason="Test uploaded packet archive redirect",
        files={"file": ("archived_packet.pdf", _one_page_pdf("Archived Official Packet"), "application/pdf")},
    )
    assert uploaded.status_code == 200, uploaded.text
    sql(
        "INSERT INTO pdf_triage_status (source_type, source_id, triage_status, exemption_type, exempt_reason) "
        "VALUES ('agenda_packet', %s, 'archived_exempt', 'archived_web', 'Historic packet')",
        aid,
    )
    archived = anon_client.get(f"/api/agendas/public/{aid}/packet-print.pdf", follow_redirects=False)
    assert archived.status_code == 303
    assert "location" in archived.headers


def test_merge_packet_with_attachments_skips_inlined_generated_pdfs():
    base = _one_page_pdf("Base Packet")
    gen_pdf = _one_page_pdf("Generated Resolution Standalone")
    bad_sidecar_pdf = _one_page_pdf("Bad Sidecar Attachment")
    uploaded_pdf = _one_page_pdf("Uploaded Exhibit")
    agenda = {
        "items": [
            {
                "position": 1,
                "documents": [
                    {"position": 1, "doc_type": "PDF", "object_key": "gen-1", "title": "Generated Res"},
                    {"position": 2, "doc_type": "PDF", "object_key": "bad-1", "title": "Bad Sidecar PDF"},
                    {"position": 3, "doc_type": "PDF", "object_key": "pdf-1", "title": "Uploaded Exhibit"},
                ],
            }
        ]
    }
    files = {
        "gen-1": gen_pdf,
        "gen-1.source.json": json.dumps({"title": "Generated Res", "body": "Body"}).encode("utf-8"),
        "bad-1": bad_sidecar_pdf,
        "bad-1.source.json": b"[]",
        "pdf-1": uploaded_pdf,
    }

    merged = merge_packet_with_attachments(base, agenda, files.__getitem__)
    reader = PdfReader(io.BytesIO(merged))
    assert len(reader.pages) == 3
    full_text = " ".join(p.extract_text() or "" for p in reader.pages)
    assert "Generated Resolution Standalone" not in full_text
    assert "Bad Sidecar Attachment" in full_text
    assert "Uploaded Exhibit" in full_text
    outline_titles = [item.title for item in reader.outline if hasattr(item, "title")]
    assert outline_titles == ["Agenda Packet", "1.2 Bad Sidecar PDF", "1.3 Uploaded Exhibit"]


def test_print_packet_does_not_duplicate_generated_document_and_keeps_uploaded_pdf(admin_client):
    from tests.support.questions import agree

    agenda = make_agenda(admin_client, "Culvert Bidding")
    aid = agenda["id"]
    item_id = agenda["items"][0]["id"]
    unique_phrase = "UniqueCulvertPhrase2027"

    made = admin_client.post(
        f"/api/agendas/{aid}/items/{item_id}/generate-document",
        json={
            "doc_kind": "resolution",
            "doc_number": "2027-42",
            "title": "Culvert Award",
            "body": (
                "[center]**RESOLUTION NO. {{doc_number}}**[/center]\n\n"
                "[title]{{title}}[/title]\n\n"
                "**Section 1.**\n\n"
                f"WHEREAS, {unique_phrase} authorizes advertisement for bids."
            ),
        },
    )
    assert made.status_code == 201, made.text

    attached = agree(
        admin_client,
        "POST",
        f"/api/agendas/{aid}/items/{item_id}/documents",
        reason="Standalone uploaded exhibit for print packet deduplication test",
        files={"file": ("exhibit_a.pdf", _one_page_pdf("Uploaded Exhibit A"), "application/pdf")},
        data={"title": "Exhibit A"},
    )
    assert attached.status_code == 201, attached.text

    packet_resp = admin_client.get(f"/api/agendas/{aid}/packet.pdf")
    print_resp = admin_client.get(f"/api/agendas/{aid}/packet-print.pdf")
    assert packet_resp.status_code == 200
    assert print_resp.status_code == 200

    packet_reader = PdfReader(io.BytesIO(packet_resp.content))
    print_reader = PdfReader(io.BytesIO(print_resp.content))
    assert len(print_reader.pages) == len(packet_reader.pages) + 1

    print_text = _pdf_text(print_resp.content)
    assert print_text.count(unique_phrase) == 1
    assert "Uploaded Exhibit A" in print_text

    outline_titles = [item.title for item in print_reader.outline if hasattr(item, "title")]
    assert "Agenda Packet" in outline_titles
    assert "1.2 Exhibit A" in outline_titles
    assert not any(t.startswith("1.1 ") for t in outline_titles)

    comp = admin_client.get(f"/api/agendas/{aid}/packet.pdf/compliance")
    assert comp.status_code == 200
    assert comp.json()["compliant"] is True
    assert comp.json()["score"] == 100


def test_inline_generated_doc_uses_nested_headings_and_packet_includes_legislative_styles(monkeypatch, tmp_path):
    from app.modules.agendas.agenda_pdf import doc_renderers
    from app.modules.agendas.agenda_pdf.legislative import INLINE_LEGISLATIVE_CSS
    from scripts.validate_pdf_ua_tree import validate_pdf

    meta = {
        "number_line": "RESOLUTION NO. 2027-01",
        "title": "Snow Routes",
        "body": (
            "[center]**RESOLUTION NO. 2027-01**[/center]\n\n"
            "[title]A Resolution Establishing Snow Routes[/title]\n\n"
            "**Section 1.**\n\n"
            "Routes are adopted."
        ),
        "signatory_primary": "Mayor",
        "signatory_secondary": "City Clerk",
        "attested": "Attested",
    }
    block = inline_generated_doc_html(
        {"doc_type": "PDF", "object_key": "gen-1", "title": "Snow Routes"},
        lambda _key: json.dumps(meta).encode("utf-8"),
    )
    assert block is not None
    assert block.startswith('<div class="legislative-doc">')
    assert '<h4><span class="number">RESOLUTION NO. 2027-01</span> ' in block and "<h1>" not in block
    assert "<h5>" in block and "<h2>" not in block
    assert 'class="signatures"' in block
    assert 'class="line"' in block

    captured = []
    real_typeset = doc_renderers.typeset

    def spy_typeset(html: str) -> bytes:
        captured.append(html)
        return real_typeset(html)

    monkeypatch.setattr(doc_renderers, "typeset", spy_typeset)

    agenda = {
        "id": 1,
        "title": "Winter Meeting",
        "items": [
            {
                "position": 1,
                "title": "Snow Routes",
                "documents": [
                    {"id": 1, "position": 1, "title": "2027-01 — Snow Routes", "filename": "2027-01.pdf", "doc_type": "PDF", "object_key": "gen-1"},
                ],
            }
        ],
    }
    pdf = packet_and_minutes.build_agenda_packet_pdf(
        agenda,
        lambda _key: json.dumps(meta).encode("utf-8"),
    )
    assert captured and INLINE_LEGISLATIVE_CSS in captured[0]
    pdf_path = tmp_path / "packet.pdf"
    pdf_path.write_bytes(pdf)
    report = validate_pdf(pdf_path, use_verapdf=False)
    assert report["skipped_headings"] == []


def test_draft_pdf_upload_allowed_in_strict_mode_and_gated_at_publish(admin_client):
    from tests.support.questions import agree

    assert admin_client.put("/api/pdf/settings", json={"publish_policy": "strict"}).status_code == 200
    clerk = sign_up("non_admin_staff", "agendas.manage")
    agenda = make_agenda(admin_client, "Scanned Quote")
    aid = agenda["id"]
    item_id = agenda["items"][0]["id"]

    # Clerk can save an untagged PDF to a draft agenda without hitting a 422 wall.
    up = clerk.post(
        f"/api/agendas/{aid}/items/{item_id}/documents",
        files={"file": ("vendor_quote.pdf", _one_page_pdf("Vendor Quote"), "application/pdf")},
        data={"title": "Vendor Quote"},
    )
    assert up.status_code == 201, up.text
    assert up.json()["upload_check"]["reason"] == "needs_fix_before_publish"
    doc = up.json()["items"][0]["documents"][0]
    assert doc["needs_accessibility_fix"] is True
    assert doc["has_web_version"] is False

    # Clerk is blocked from publishing or scheduling until the PDF is fixed or given a web version.
    refused = clerk.patch(f"/api/agendas/{aid}", json={"status": "Finalized Agendas"})
    assert refused.status_code == 422
    assert "Vendor Quote" in refused.json()["detail"]

    sched = clerk.patch(f"/api/agendas/{aid}", json={"scheduled_publish_at": "2090-01-01T12:00:00Z"})
    assert sched.status_code == 422

    # Approving an accessible web version clears the flag and unblocks publishing.
    comp_url = f"/api/pdf/companions/agenda_document/{doc['id']}"
    assert admin_client.put(comp_url, json={"title": "Vendor Quote", "html_content": "<h1>Quote Details</h1><p>Total: $500.</p>"}).status_code == 200
    app = admin_client.post(
        f"{comp_url}/approve",
        json={
            "numbers_dates_checked": True,
            "headings_tables_order_checked": True,
            "alt_text_checked": True,
            "publication": "alongside",
            "keep_pdf_reason": "Original signed quote kept for reference",
        },
    )
    assert app.status_code == 200, app.text

    loaded = clerk.get(f"/api/agendas/{aid}").json()["items"][0]["documents"][0]
    assert loaded["has_web_version"] is True
    assert loaded["needs_accessibility_fix"] is False

    pub = agree(clerk, "PATCH", f"/api/agendas/{aid}", json={"status": "Finalized Agendas"}, reason="Approved web version attached")
    assert pub.status_code == 200, pub.text


def test_approved_web_version_is_inlined_in_packet_and_print_packet_has_clear_wording(admin_client, tmp_path):
    from scripts.validate_pdf_ua_tree import validate_pdf
    from tests.support.questions import agree

    agenda = make_agenda(admin_client, "Bridge Report")
    aid = agenda["id"]
    item_id = agenda["items"][0]["id"]

    up = agree(
        admin_client,
        "POST",
        f"/api/agendas/{aid}/items/{item_id}/documents",
        files={"file": ("bridge.pdf", _one_page_pdf("Raw Bridge Scan"), "application/pdf")},
        data={"title": "Bridge Report"},
        reason="Test upload for inline companion verification",
    )
    assert up.status_code == 201, up.text
    doc_id = up.json()["items"][0]["documents"][0]["id"]

    comp_url = f"/api/pdf/companions/agenda_document/{doc_id}"
    assert admin_client.put(
        comp_url,
        json={
            "title": "Bridge Report",
            "html_content": "<h1>Inspection Summary</h1><p>UniqueCompanionText2027</p><h3>Findings</h3><p>Bridge is sound.</p>",
        },
    ).status_code == 200
    assert admin_client.post(
        f"{comp_url}/approve",
        json={
            "numbers_dates_checked": True,
            "headings_tables_order_checked": True,
            "alt_text_checked": True,
            "publication": "alongside",
            "keep_pdf_reason": "Keep stamped PDF alongside accessible web version",
        },
    ).status_code == 200

    pkt = admin_client.get(f"/api/agendas/{aid}/packet.pdf")
    assert pkt.status_code == 200
    pkt_text = _pdf_text(pkt.content)
    assert "This attachment is a separate file and is not copied into this packet" in pkt_text
    assert "Accessible web version:" in pkt_text
    assert "UniqueCompanionText2027" in pkt_text

    pdf_path = tmp_path / "companion_packet.pdf"
    pdf_path.write_bytes(pkt.content)
    assert validate_pdf(pdf_path, use_verapdf=False)["skipped_headings"] == []

    print_pkt = admin_client.get(f"/api/agendas/{aid}/packet-print.pdf")
    assert print_pkt.status_code == 200
    print_text = _pdf_text(print_pkt.content)
    assert "Attached at the end of this print packet" in print_text
    assert "not copied into this packet" not in print_text
    assert "Agenda Packet — Page " in print_text


def test_markdown_attachment_renders_formatted_html_without_raw_markers(tmp_path):
    from app.modules.agendas.agenda_pdf.markdown_html import render_markdown_body_html
    from scripts.validate_pdf_ua_tree import validate_pdf

    md = (
        b"# Project Milestones\n\n"
        b"### Skipped Level Heading\n\n"
        b"- **Jan 19:** Public hearing with *notes* and `code_val`\n"
        b"- [City site](https://example.com) and [bad](javascript:alert(1))\n\n"
        b"1. First step\n"
        b"2. Second step\n\n"
        b"> Quoted policy note\n"
    )

    html = render_markdown_body_html(md, heading_tag="h4")
    assert "<h4>Project Milestones</h4>" in html
    assert "<h5>Skipped Level Heading</h5>" in html
    assert "<strong>Jan 19:</strong>" in html
    assert "<em>notes</em>" in html
    assert "<code>code_val</code>" in html
    assert '<a href="https://example.com">City site</a>' in html
    assert "javascript:" not in html
    assert "<blockquote>" in html
    assert "#" not in html.replace("<h4>", "").replace("</h4>", "").replace("<h5>", "").replace("</h5>", "")
    assert "**" not in html

    agenda = {
        "id": 1,
        "title": "MD Packet",
        "items": [
            {
                "position": 1,
                "title": "Schedule",
                "documents": [
                    {"id": 1, "position": 1, "title": "Milestones", "filename": "milestones.md", "doc_type": "TEXT", "object_key": "md-1"},
                ],
            }
        ],
    }
    pdf = packet_and_minutes.build_agenda_packet_pdf(agenda, lambda _key: md)
    text = _pdf_text(pdf)
    assert "Project Milestones" in text
    assert "# Project Milestones" not in text
    assert "**Jan 19:**" not in text
    pdf_path = tmp_path / "md_packet.pdf"
    pdf_path.write_bytes(pdf)
    assert validate_pdf(pdf_path, use_verapdf=False)["skipped_headings"] == []


def _packet_of(*keys):
    return {"items": [{"position": 1, "documents": [
        {"id": n, "position": n, "doc_type": "PDF", "object_key": key, "title": key} for n, key in enumerate(keys, 1)]}]}


def test_a_damaged_attachment_is_left_out_of_the_print_packet():
    files = {"broken": b"%PDF-1.7 junk", "good": _one_page_pdf("Good one")}
    merged = PdfReader(io.BytesIO(merge_packet_with_attachments(_one_page_pdf("Base"), _packet_of("broken", "good"), files.__getitem__)))
    assert len(merged.pages) == 2
    assert [item.title for item in merged.outline] == ["Agenda Packet", "1.2 good"]


def test_a_packet_is_never_made_without_the_agenda_itself():
    from app.processes.separate_process import UnreadablePdfError

    with pytest.raises(UnreadablePdfError):
        merge_packet_with_attachments(b"%PDF-1.7 junk", _packet_of("good"), lambda _key: _one_page_pdf("Good one"))


def test_attachments_are_joined_outside_the_web_server(monkeypatch):
    import pypdf

    def fail(*_args, **_kwargs):
        raise AssertionError("read in the web server")

    base, extra = _one_page_pdf("Base"), _one_page_pdf("Extra")
    with monkeypatch.context() as patched:
        patched.setattr(pypdf, "PdfReader", fail)
        merged = merge_packet_with_attachments(base, _packet_of("a"), lambda _key: extra)
    assert len(PdfReader(io.BytesIO(merged)).pages) == 2


def test_a_print_packet_past_a_limit_is_refused_with_advice(monkeypatch):
    import pytest
    from fastapi import HTTPException
    from app.processes import separate_process
    from app.modules.agendas import packet_merge

    base, extra = _one_page_pdf("Base"), _one_page_pdf("Extra")

    def refused():
        with pytest.raises(HTTPException) as exc:
            packet_merge.merge_packet_with_attachments(base, _packet_of("a"), lambda _key: extra)
        return exc.value.status_code, exc.value.detail

    with monkeypatch.context() as patched:
        patched.setattr(packet_merge, "MAX_PRINT_PACKET_BYTES", len(base) + len(extra) - 1)
        assert refused()[0] == 413
    with monkeypatch.context() as patched:
        patched.setattr(separate_process, "_MEMORY_BYTES", 60 * 1024 * 1024)
        assert refused()[0] == 413
    monkeypatch.setattr(separate_process, "_WAIT_SECONDS", 0)
    with separate_process._slots, separate_process._slots:
        status, detail = refused()
    assert status == 503 and "try again" in detail


@pytest.mark.parametrize("kind", ["packet", "packet_print"])
def test_a_stored_packet_is_made_again_when_an_attachments_description_changes(api_app, kind):
    from app.modules.agendas.packets import _agenda_pdf_cache_key

    def key(**document):
        return _agenda_pdf_cache_key({"id": 1, "items": [{"id": 2, "documents": [{"id": 3, "sha256": "x", **document}]}]}, {}, kind)

    assert key() == key(alt_text="")
    assert len({key(), key(alt_text="A map"), key(accessible_url="/web/3"), key(accessible_updated_at="2026-01-02")}) == 4
