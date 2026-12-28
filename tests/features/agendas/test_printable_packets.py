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
    assert anon_client.get(f"/api/agendas/public/{aid}/packet-print.pdf").status_code == 200
    assert viewer.get(f"/api/agendas/{aid}/packet-print.pdf").status_code == 200
