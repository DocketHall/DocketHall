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

"""Inline generated legislative docs into HTML packets and merge PDFs for printing."""
import io
import json
import logging
from collections.abc import Callable

from fastapi import HTTPException

from .agenda_pdf.legislative import render_model_body_html

logger = logging.getLogger(__name__)

MAX_PRINT_PACKET_BYTES = 150 * 1024 * 1024
MAX_PRINT_PACKET_PAGES = 1500


def _load_generated_source(doc: dict, fetch_doc_bytes: Callable[[str], bytes]) -> dict | None:
    """Return the parsed sidecar metadata of a template-generated PDF, or None."""
    object_key = (doc.get("object_key") or "").strip()
    if not object_key:
        return None
    try:
        raw = fetch_doc_bytes(f"{object_key}.source.json")
        meta = json.loads(raw.decode("utf-8"))
    except Exception:
        return None
    return meta if isinstance(meta, dict) else None


def inline_generated_doc_html(doc: dict, fetch_doc_bytes: Callable[[str], bytes]) -> str | None:
    """If this PDF was generated from a template, return its tagged HTML body so it renders inline."""
    meta = _load_generated_source(doc, fetch_doc_bytes)
    if meta is None:
        return None
    body_html = render_model_body_html(
        number_line=str(meta.get("number_line") or ""),
        title=str(meta.get("title") or doc.get("title") or ""),
        body=str(meta.get("body") or ""),
        signatory_primary=str(meta.get("signatory_primary") or "Mayor"),
        signatory_secondary=str(meta.get("signatory_secondary") or "City Clerk"),
        attested=str(meta.get("attested") or "Attested"),
        heading_level=4,
    )
    return f'<div class="legislative-doc">{body_html}</div>'


def merge_packet_with_attachments(
    packet_bytes: bytes,
    agenda: dict,
    fetch_doc_bytes: Callable[[str], bytes],
    *,
    skip_doc_ids: set[int] | None = None,
) -> bytes:
    """Concatenate the packet PDF and every attached PDF in item order for single-job printing.

    Preserves 100% of each PDF's visual formatting and adds outline bookmarks per attachment.
    """
    from pypdf import PdfReader, PdfWriter

    skipped = skip_doc_ids or set()
    writer = PdfWriter()
    packet_reader = PdfReader(io.BytesIO(packet_bytes))
    writer.append(packet_reader)
    writer.add_outline_item(title="Agenda Packet", page_number=0)
    total_bytes = len(packet_bytes)

    for item in agenda.get("items", []):
        for doc in item.get("documents", []):
            if doc.get("doc_type") != "PDF":
                continue
            if doc.get("id") in skipped:
                continue
            object_key = (doc.get("object_key") or "").strip()
            if not object_key:
                continue
            if _load_generated_source(doc, fetch_doc_bytes) is not None:
                continue
            try:
                raw = fetch_doc_bytes(object_key)
                reader = PdfReader(io.BytesIO(raw))
                if total_bytes + len(raw) > MAX_PRINT_PACKET_BYTES or (
                    len(writer.pages) + len(reader.pages) > MAX_PRINT_PACKET_PAGES
                ):
                    raise HTTPException(
                        status_code=413,
                        detail="Printable packet exceeds the size or page limit. Download individual attachments instead.",
                    )
                start_page = len(writer.pages)
                writer.append(reader)
                total_bytes += len(raw)
                label = f"{item['position']}.{doc['position']} {doc.get('title') or doc.get('filename') or 'Attachment'}"
                writer.add_outline_item(title=label, page_number=start_page)
            except HTTPException:
                raise
            except Exception:
                logger.warning(
                    "Could not merge PDF attachment %s into printable packet",
                    doc.get("filename"),
                    exc_info=True,
                )

    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
