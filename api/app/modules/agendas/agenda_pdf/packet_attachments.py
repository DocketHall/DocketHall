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

"""HTML formatting for agenda packet attachments, PDF links, and approved web versions."""
import re

from ....pdf.lists import typed_html
from ....pdf_accessibility.safe_html import sanitize_accessible_html
from ....processes.separate_process import page_counts
from ....text.words import counted
from .doc_renderers import (
    escape_html,
    image_attachment_html,
    render_csv_body_html,
    render_docx_body_html,
    render_markdown_body_html,
    render_pptx_body_html,
    render_xlsx_body_html,
    text_blocks,
)

_PRINT_PDF_NOTE_PREFIX = "Attached at the end of this print packet"
_COMPANION_LANDMARK_RE = re.compile(r"<(/?)(?:main|header|footer|nav|aside)(?=[\s>])[^>]*>", re.I)
_COMPANION_HEADING_RE = re.compile(r"<(/?)h([1-6])(?:\s[^<>]*)?>", re.I)
_COMPANION_EMPTY_RE = re.compile(r"<(a|h[1-6])(?: [^<>]*)?>\s*</\1>", re.I)


def attachment_file_path(agenda_id, doc_id) -> str:
    """Route that serves one PDF attachment, with the same visibility as the packet."""
    return f"/api/agendas/public/{agenda_id}/documents/{doc_id}/file"


def _inline_companion_html(raw_html: str) -> str:
    """Sanitize and nest an approved web version under the packet's h3 attachment heading."""
    cleaned = sanitize_accessible_html(raw_html)
    cleaned = _COMPANION_EMPTY_RE.sub("", cleaned)
    cleaned = _COMPANION_LANDMARK_RE.sub(lambda m: f"<{m.group(1)}div>", cleaned)
    level_stack: list[int] = []
    last_level: int | None = None

    def _remap_heading(m: re.Match[str]) -> str:
        nonlocal last_level
        if m.group(1):
            level = level_stack.pop() if level_stack else 4
            return f"</h{level}>"
        raw_level = int(m.group(2))
        target = min(6, 4 + raw_level - 1)
        level = 4 if last_level is None else min(target, last_level + 1, 6)
        last_level = level
        level_stack.append(level)
        return f"<h{level}>"

    cleaned = _COMPANION_HEADING_RE.sub(_remap_heading, cleaned).strip()
    if not cleaned:
        return ""
    return f'<div class="accessible-companion"><p class="meta"><strong>Accessible web version:</strong></p>{cleaned}</div>'


def _pdf_attachment_html(
    agenda: dict,
    doc: dict,
    data: bytes,
    base_url: str,
    *,
    for_print: bool = False,
    skip_print_merge: bool = False,
) -> str:
    """A PDF is linked, never merged: merging would strip the tags from the whole packet."""
    count = page_counts([data])[0]
    kind = "PDF, page count unknown" if count is None else f"PDF, {counted(count, 'page')}"
    title = escape_html(doc["title"] or doc["filename"])
    path = attachment_file_path(agenda.get("id"), doc.get("id"))
    if for_print and skip_print_merge:
        note = f"This attachment is archived and is not included in this print packet ({kind})."
    elif for_print:
        note = f"{_PRINT_PDF_NOTE_PREFIX} ({kind})."
    else:
        note = f"This attachment is a separate file and is not copied into this packet ({kind})."
    out = [f"<p>{note}</p>"]
    if base_url:
        url = escape_html(base_url + path)
        out.append(f'<p><a href="{url}">Open {title} ({kind})</a></p><p class="meta">{url}</p>')
    else:
        out.append(f'<p class="meta">File address on the city website: {escape_html(path)}</p>')
    accessible = doc.get("accessible_url")
    if accessible and base_url:
        out.append(f'<p><a href="{escape_html(base_url + accessible)}">Read the accessible web version of {title}</a></p>')
    elif accessible:
        out.append(f'<p class="meta">Accessible web version on the city website: {escape_html(accessible)}</p>')
    return "".join(out)


def _attachment_html(
    agenda: dict,
    doc: dict,
    raw: bytes,
    base_url: str,
    *,
    for_print: bool = False,
    skip_print_merge: bool = False,
) -> str:
    dtype = doc["doc_type"]
    if dtype == "PDF":
        return _pdf_attachment_html(agenda, doc, raw, base_url, for_print=for_print, skip_print_merge=skip_print_merge)
    if dtype == "TEXT":
        if (doc.get("filename") or "").lower().endswith(".md"):
            return render_markdown_body_html(raw, heading_tag="h4")
        blocks = text_blocks(raw) or ["(Empty text attachment)"]
        return "".join(typed_html(blk) for blk in blocks)
    if dtype in ("PNG", "JPG"):
        return image_attachment_html(doc, raw)
    if dtype == "CSV":
        return render_csv_body_html(raw)
    filename = escape_html(doc["filename"])
    if dtype == "XLSX":
        return f'<p class="meta">Spreadsheet: {filename}</p>' + render_xlsx_body_html(raw, heading_tag="h4")
    if dtype == "PPTX":
        return f'<p class="meta">Presentation: {filename}</p>' + render_pptx_body_html(raw, heading_tag="h4")
    return f'<p class="meta">Source file: {filename}</p>' + render_docx_body_html(raw, heading_tag="h4")
