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
import json
import logging
from collections.abc import Callable

from fastapi import HTTPException

from ...processes.separate_process import WORKER, PdfJobError, run_job
from .agenda_pdf.legislative import render_model_body_html

logger = logging.getLogger(__name__)

MAX_PRINT_PACKET_BYTES = 150 * 1024 * 1024
MAX_PRINT_PACKET_PAGES = 1500
_ROOM_TO_GROW_BYTES = 20 * 1024 * 1024  # joining adds bookmarks and writes the objects anew
_TOO_LARGE = "Printable packet exceeds the size or page limit. Download individual attachments instead."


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
    skipped = skip_doc_ids or set()
    parts, titles = [packet_bytes], ["Agenda Packet"]
    total_bytes = len(packet_bytes)
    for item in agenda.get("items", []):
        for doc in item.get("documents", []):
            object_key = (doc.get("object_key") or "").strip()
            if doc.get("doc_type") != "PDF" or doc.get("id") in skipped or not object_key:
                continue
            if _load_generated_source(doc, fetch_doc_bytes) is not None:
                continue
            try:
                raw = fetch_doc_bytes(object_key)
            except Exception:
                logger.warning("Could not fetch PDF attachment %s for a printable packet", doc.get("filename"), exc_info=True)
                continue
            total_bytes += len(raw)
            if total_bytes > MAX_PRINT_PACKET_BYTES:
                raise HTTPException(status_code=413, detail=_TOO_LARGE)
            parts.append(raw)
            titles.append(f"{item['position']}.{doc['position']} {doc.get('title') or doc.get('filename') or 'Attachment'}")
    return _joined(parts, titles)


def _joined(parts: list[bytes], titles: list[str]) -> bytes:
    """The PDFs as one. A separate process reads them, because anyone may ask for a packet and a PDF can be made to use a great deal of memory."""
    try:
        left_out, made = run_job(
            WORKER, "joined", b"".join(parts), most_bytes=MAX_PRINT_PACKET_BYTES + _ROOM_TO_GROW_BYTES,
            sizes=[len(part) for part in parts], titles=titles, most_pages=MAX_PRINT_PACKET_PAGES,
        )
    except PdfJobError as exc:
        busy = exc.status_code == 503
        raise HTTPException(status_code=503 if busy else 413, detail=str(exc) if busy else _TOO_LARGE) from exc
    except ValueError as exc:  # more pages than allowed
        raise HTTPException(status_code=413, detail=_TOO_LARGE) from exc
    if left_out:
        logger.warning("Left out of a printable packet: %s", ", ".join(titles[n] for n in left_out))
    return made
