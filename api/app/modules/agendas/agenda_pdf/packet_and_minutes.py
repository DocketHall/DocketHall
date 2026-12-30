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

"""Generate a combined PDF agenda packet (Table of Contents + items + supporting docs)."""
import logging
import re
from collections.abc import Callable


from ....dates import in_words
from ....env import settings as env_settings
from ....pdf.lists import has_typed_list, typed_html
from ....pdf_accessibility.safe_html import sanitize_accessible_html
from ....separate_process import page_counts
from ....pdf.ua import blank, divider, qr_img_html
from ..vote_rules import roll_call_words

logger = logging.getLogger(__name__)
# Raise this whenever a packet template or converter changes, so stored finalized packets are rendered again.
# Approved minutes are deliberately left out of it (see _agenda_pdf_cache_key).
PDF_RENDERER_VERSION = 27  # harmless: any new number has the stored packets drawn again
_PRINT_PDF_NOTE_PREFIX = "Attached at the end of this print packet"
_COMPANION_LANDMARK_RE = re.compile(r"<(/?)(?:main|header|footer|nav|aside)(?=[\s>])[^>]*>", re.I)
_COMPANION_HEADING_RE = re.compile(r"<(/?)h([1-6])(?:\s[^<>]*)?>", re.I)
_COMPANION_EMPTY_RE = re.compile(r"<(a|h[1-6])(?: [^<>]*)?>\s*</\1>", re.I)
# Roughly 1500 pages of text; later attachments are listed with a note instead of being copied in.
_MAX_PACKET_HTML_CHARS = 4_000_000
_DATA_URI_RE = re.compile(r'data:[^"]+')
# A table cell and a letter of picture data take more or less memory than a letter of text does.
_CELL_RE = re.compile(r"<t[dh][ >]")
_CHARS_PER_CELL = 150
_PICTURE_CHARS_PER_CHAR = 15
# Closes the generated part of the meeting notes; kept in the text so a new draft replaces only that part.
MINUTES_DRAFT_END = "[End of auto-generated draft]"



from .legislative import render_model_pdf
from ..packet_merge import inline_generated_doc_html
from .doc_renderers import (
    DRAFT_MINUTES,
    agenda_header_html,
    escape_html,
    esc_multiline,
    html_to_pdf_bytes,
    image_attachment_html,
    render_csv_body_html,
    render_csv_pdf,
    render_docx_body_html,
    render_docx_pdf,
    render_image_pdf,
    render_markdown_body_html,
    render_markdown_pdf,
    render_pptx_body_html,
    render_pptx_pdf,
    render_text_pdf,
    render_xlsx_body_html,
    render_xlsx_pdf,
    text_blocks,
)
from .... import tenancy
from ....words import counted

def meeting_title(agenda: dict, kind: str, untitled: str = "Meeting Agenda") -> str:
    """For the title bar, with the date: every regular meeting of a body has the same name. A name may give it already."""
    name, day = agenda.get("title") or untitled, str(agenda.get("meeting_date") or "")
    given = day in name or in_words(day) in name
    return f"{name} — {kind}" + ("" if given else f" ({in_words(day)})")


def _page_of(anchor: str) -> str:
    """Where the contents list prints a page number: beside the link, or a screen reader meets it as a second link."""
    return f'<span class="toc-page" data-to="{anchor}"></span>'


def _group_by_section(records: list[dict], *, key: str = "section") -> list[tuple[str, list[dict]]]:
    """Group items/entries by section name while preserving first-seen section order."""
    grouped: dict[str, list[dict]] = {}
    for rec in records:
        sec = (rec.get(key) or "").strip()
        grouped.setdefault(sec, []).append(rec)
    return list(grouped.items())


def _revision_badge(item: dict) -> str:
    if item.get("revision_status") == "revised":
        return ' <span class="badge-rev">[REVISED]</span>'
    if item.get("revision_status") == "addendum":
        return ' <span class="badge-add">[ADDENDUM]</span>'
    return ""


def _item_fields_html(item: dict, **style: str) -> list[str]:
    fields = (("Presenter", "presenter"), ("Recommended Motion", "recommended_motion"), ("Fiscal Impact", "fiscal_impact"))
    return [typed_html(item[key], label=label, **style) for label, key in fields if item.get(key)]


def _disclosures_html(prefs: dict) -> list[str]:
    if not prefs.get("footer_disclosures"):
        return []
    return ["<h2>Additional Notes &amp; Disclosures</h2>", typed_html(prefs["footer_disclosures"], cls="notes")]


def _summary_item_html(item: dict) -> list[str]:
    parts = ['<div class="item-block">']
    parts.append(f'<h3>{item["position"]}. {escape_html(item["title"])}{_revision_badge(item)}</h3>')
    if item.get("description"):
        parts.append(typed_html(item["description"], cls="item-meta"))
    parts += _item_fields_html(item, cls="item-meta")
    docs = item.get("documents", [])
    if docs:
        parts.append('<ul class="doc-list">')
        for d in docs:
            parts.append(f'<li>{item["position"]}.{d["position"]} {escape_html(d["title"])} [{escape_html(d["doc_type"])}]</li>')
        parts.append("</ul>")
    parts.append("</div>")
    return parts


def _render_agenda_summary(
    agenda: dict,
    prefs: dict,
    logo_bytes: bytes | None = None,
    include_page_numbers: bool = True,
) -> bytes:
    """Render an Agenda-Only Summary PDF as Tagged PDF/UA via WeasyPrint."""
    parts = [agenda_header_html(agenda, prefs, logo_bytes)]
    items = agenda.get("items", [])
    if not items:
        parts.append("<p>No agenda items.</p>")
    else:
        for sec, sec_items in _group_by_section(items):
            if sec:
                parts.append(f'<h2>{escape_html(sec)}</h2>')
            for item in sec_items:
                parts += _summary_item_html(item)

    parts += _disclosures_html(prefs)

    sum_title = meeting_title(agenda, "Summary")
    return html_to_pdf_bytes("\n".join(parts), title=sum_title, include_page_numbers=include_page_numbers)


def render_single_document_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    """Render any supported supporting document as a standalone PDF."""
    dtype = doc["doc_type"]
    if dtype == "PDF":
        return data
    if dtype == "TEXT":
        if (doc.get("filename") or "").lower().endswith(".md"):
            return render_markdown_pdf(item, doc, data)
        return render_text_pdf(item, doc, data)
    if dtype == "XLSX":
        return render_xlsx_pdf(item, doc, data)
    if dtype == "CSV":
        return render_csv_pdf(item, doc, data)
    if dtype == "PPTX":
        return render_pptx_pdf(item, doc, data)
    if dtype in ("PNG", "JPG"):
        return render_image_pdf(item, doc, data)
    return render_docx_pdf(item, doc, data)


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


def _sizes(block: str) -> tuple[int, int]:
    """What an attachment adds towards the size limit: its text, then its tables and pictures."""
    text = len(_DATA_URI_RE.sub("", block))
    return text, len(_CELL_RE.findall(block)) * _CHARS_PER_CELL + (len(block) - text) // _PICTURE_CHARS_PER_CHAR


def _contents_entry_html(item: dict, include_item_cover_sheets: bool) -> list[str]:
    docs = item.get("documents", [])
    changed = {"revised": " [REVISED]", "addendum": " [ADDENDUM]"}.get(str(item.get("revision_status")), "")
    label = f'{item["position"]}. {escape_html(item["title"])}{changed}'
    if include_item_cover_sheets or docs:
        label = f'<a href="#item-{item["position"]}">{label}</a>{_page_of(f"#item-{item["position"]}")}'
    parts = [f"<li>{label}"]
    if docs:
        parts.append("<ul>")
        for d in docs:
            parts.append(
                f'<li><a href="#doc-{item["position"]}-{d["position"]}">'
                f'{item["position"]}.{d["position"]} {escape_html(d["title"])} [{escape_html(d["doc_type"])}]</a>'
                f'{_page_of(f"#doc-{item["position"]}-{d["position"]}")}</li>'
            )
        parts.append("</ul>")
    parts.append("</li>")
    return parts


def _contents_html(items: list[dict], include_item_cover_sheets: bool) -> list[str]:
    parts = ["<h2>Table of Contents</h2>"]
    if not items:
        parts.append("<p>No agenda items.</p>")
        return parts
    for sec, sec_items in _group_by_section(items):
        if sec:
            parts.append(f'<h3 style="margin-top:12px;margin-bottom:4px;color:#1e3a8a;text-transform:uppercase;font-size:10.5pt;">{escape_html(sec)}</h3>')
        parts.append('<ul class="toc">')
        for item in sec_items:
            parts += _contents_entry_html(item, include_item_cover_sheets)
        parts.append("</ul>")
    return parts


def _cover_sheet_html(agenda: dict, prefs: dict, item: dict) -> list[str]:
    prefix_parts = [p for p in [prefs.get("city_name"), agenda.get("body")] if p]
    if item.get("section"):
        prefix_parts.append(item["section"])
    prefix = " — ".join(escape_html(p) for p in prefix_parts)
    kicker = f"{prefix} — AGENDA ITEM {item['position']}" if prefix else f"AGENDA ITEM {item['position']}"
    parts = [f'<section id="item-{item["position"]}" style="page-break-before: always;">']
    parts.append(f'<p class="kicker">{kicker}</p>')
    parts.append(f'<h2>{item["position"]}. {escape_html(item["title"])}{_revision_badge(item)}</h2>')
    if item.get("description"):
        parts.append(typed_html(item["description"]))
    parts += _item_fields_html(item)
    parts.append("</section>")
    return parts


def _embedded_attachment(
    agenda: dict,
    doc: dict,
    fetch_doc_bytes: Callable[[str], bytes],
    base_url: str,
    embedded_size: int,
    *,
    for_print: bool = False,
    skip_print_merge: bool = False,
) -> tuple[str, int]:
    """What the packet shows for one attachment, and how much that adds towards the size limit."""
    try:
        block, text, heavy = None, 0, 0
        if doc["doc_type"] == "PDF":
            inline = inline_generated_doc_html(doc, fetch_doc_bytes)
            if inline is not None:
                text, heavy = _sizes(inline)
                return inline, text + heavy
        if embedded_size < _MAX_PACKET_HTML_CHARS or doc["doc_type"] == "PDF":
            block = _attachment_html(
                agenda, doc, fetch_doc_bytes(doc["object_key"]), base_url,
                for_print=for_print, skip_print_merge=skip_print_merge,
            )
            text, heavy = _sizes(block)
        # Text may run a little over the limit. Tables and pictures may not: they can run the server out of memory.
        if block is None or (heavy and doc["doc_type"] != "PDF" and embedded_size + text + heavy > _MAX_PACKET_HTML_CHARS):
            return (
                "<p>Packet truncated: this attachment does not fit within the packet's size limit, so it is not "
                "copied in. Ask the City Clerk for the file.</p>"
            ), 0
        added = text + heavy
        if doc["doc_type"] == "PDF" and doc.get("accessible_html"):
            companion = _inline_companion_html(doc["accessible_html"])
            if companion:
                c_text, c_heavy = _sizes(companion)
                if embedded_size + added + c_text + c_heavy <= _MAX_PACKET_HTML_CHARS:
                    block += companion
                    added += c_text + c_heavy
        return block, added
    except Exception:
        logger.warning("Failed to embed attachment %s (%s) into HTML packet", doc.get("filename"), doc.get("doc_type"), exc_info=True)
        return f'<p class="meta">Could not embed {escape_html(doc["doc_type"])} ({escape_html(doc["filename"])})</p>', 0


def _render_full_html_packet(
    agenda: dict,
    prefs: dict,
    logo_bytes: bytes | None,
    fetch_doc_bytes: Callable[[str], bytes],
    include_item_cover_sheets: bool = True,
    include_page_numbers: bool = True,
    *,
    for_print: bool = False,
    skip_print_doc_ids: set[int] | None = None,
) -> bytes:
    """Render an entire Agenda Packet (TOC, item covers, attachments) as a single Tagged PDF/UA."""
    parts = [agenda_header_html(agenda, prefs, logo_bytes)]
    items = agenda.get("items", [])
    base_url = resolve_minutes_base_url()
    skipped = skip_print_doc_ids or set()

    parts += _contents_html(items, include_item_cover_sheets)
    parts += _disclosures_html(prefs)

    embedded_size = 0
    has_merged_pdfs = False
    for item in items:
        docs = item.get("documents", [])
        if include_item_cover_sheets:
            parts += _cover_sheet_html(agenda, prefs, item)
        elif docs:
            parts.append(f'<h2 id="item-{item["position"]}">{item["position"]}. {escape_html(item["title"])}</h2>')

        for doc in docs:
            parts.append(f'<section id="doc-{item["position"]}-{doc["position"]}" style="page-break-before: always;">')
            parts.append(f'<h3>{item["position"]}.{doc["position"]} {escape_html(doc["title"])}</h3>')
            block, added = _embedded_attachment(
                agenda, doc, fetch_doc_bytes, base_url, embedded_size,
                for_print=for_print, skip_print_merge=doc.get("id") in skipped,
            )
            if for_print and block.startswith(f"<p>{_PRINT_PDF_NOTE_PREFIX}"):
                has_merged_pdfs = True
            embedded_size += added
            parts.append(block)
            parts.append("</section>")

    pkt_title = meeting_title(agenda, "Packet")
    page_prefix = "Agenda Packet — Page " if for_print and has_merged_pdfs else "Page "
    return html_to_pdf_bytes(
        "\n".join(parts), title=pkt_title, include_page_numbers=include_page_numbers, page_number_prefix=page_prefix,
    )


def _city_logo(prefs: dict, fetch_doc_bytes: Callable[[str], bytes]) -> bytes | None:
    if not prefs.get("city_logo_key"):
        return None
    try:
        return fetch_doc_bytes(prefs["city_logo_key"])
    except Exception:
        logger.warning("Could not read the city logo", exc_info=True)
        return None


def build_agenda_packet_pdf(
    agenda: dict,
    fetch_doc_bytes: Callable[[str], bytes],
    include_item_cover_sheets: bool = True,
    include_page_numbers: bool = True,
    preferences: dict | None = None,
    summary_only: bool = False,
    *,
    for_print: bool = False,
    skip_print_doc_ids: set[int] | None = None,
) -> bytes:
    """Build a single tagged PDF with the Table of Contents, all items and their attachments in order."""
    prefs = preferences or {}
    logo_bytes = _city_logo(prefs, fetch_doc_bytes)

    if summary_only:
        return _render_agenda_summary(
            agenda,
            prefs,
            logo_bytes,
            include_page_numbers=include_page_numbers,
        )
    return _render_full_html_packet(
        agenda,
        prefs,
        logo_bytes,
        fetch_doc_bytes,
        include_item_cover_sheets=include_item_cover_sheets,
        include_page_numbers=include_page_numbers,
        for_print=for_print,
        skip_print_doc_ids=skip_print_doc_ids,
    )


def resolve_minutes_base_url() -> str:
    """Resolve the public base URL for minutes verification QR codes, respecting multi-tenant hosts."""
    app_base = env_settings.app_base_url.strip().rstrip("/")
    try:
        return tenancy.resolve_tenant_base_url()
    except Exception:
        logger.debug("Could not resolve tenant base URL for minutes QR URL", exc_info=True)
        return app_base


def _minutes_actions(item: dict) -> list[str]:
    """What was done on an item: the ordinance it is, the action, who moved and seconded it, and who voted how."""
    actions = []
    if item.get("ordinance_number"):
        actions.append(f"<strong>Ordinance or resolution:</strong> {escape_html(item['ordinance_number'])}")
    if item.get("minutes_action"):
        actions.append(f"<strong>Action:</strong> {escape_html(item['minutes_action'])}")
    if item.get("minutes_motion_by"):
        m_str = escape_html(item["minutes_motion_by"])
        if item.get("minutes_second_by"):
            m_str += f" (Second: {escape_html(item['minutes_second_by'])})"
        actions.append(f"<strong>Motion:</strong> {m_str}")
    elif item.get("minutes_second_by"):
        actions.append(f"<strong>Second:</strong> {escape_html(item['minutes_second_by'])}")
    if item.get("minutes_vote"):
        actions.append(f"<strong>Vote:</strong> {escape_html(item['minutes_vote'])}")
    if roll_call := roll_call_words(item.get("minutes_roll_call")):
        actions.append(f"<strong>Roll call:</strong> {escape_html(roll_call)}")
    return actions


def _minutes_items_html(items: list[dict]) -> list[str]:
    if not items:
        return ["<p>No agenda items were recorded.</p>"]
    parts: list[str] = []
    last_sec = None
    for item in items:
        sec = (item.get("section") or "").strip()
        if sec and sec != last_sec:
            parts.append(f'<h2>{escape_html(sec)}</h2>')
        last_sec = sec
        parts.append('<div class="item-block">')
        parts.append(f'<h3>{item["position"]}. {escape_html(item["title"])}</h3>')

        action_parts = _minutes_actions(item)
        if action_parts:
            parts.append(f'<p class="item-meta">{divider().join(action_parts)}</p>')
        if item.get("minutes_notes"):
            parts.append(typed_html(item["minutes_notes"], cls="item-meta"))
        elif not action_parts:
            parts.append('<p class="item-meta"><em>No action or notes recorded.</em></p>')
        parts.append("</div>")
    return parts


def _has_minutes(agenda: dict) -> bool:
    """Whether anything is recorded that a clerk could attest to."""
    return bool(agenda.get("items") or agenda.get("minutes_attendance") or agenda.get("minutes_notes"))


def _attestation_html(agenda: dict, prefs: dict) -> str:
    """The clerk's signature block, with the address and QR code that verify approved minutes.

    Empty minutes have the address and the code, but nothing to sign: a clerk cannot attest to an empty page.
    """
    signed = _has_minutes(agenda)
    aid = agenda.get("id")
    base_url = resolve_minutes_base_url()
    verify_url = f"{base_url}/agendas/{aid}" if (base_url and aid) else (f"/agendas/{aid}" if aid else "")
    city_label = escape_html(prefs.get("city_title") or "Municipality")
    qr_html = ""
    if verify_url:
        qr_html = qr_img_html(
            verify_url, f"QR code: verify the approved minutes of meeting {aid} at {verify_url}", size_pt=54
        )
    verify_line = f'<p class="item-meta">Verify online: {escape_html(verify_url)}</p>' if verify_url else ""
    return (
        '<div style="margin-top: 24px; padding: 12px 14px; border: 1px solid #cbd5e1; border-radius: 6px; background: #f8fafc; display: flex; justify-content: space-between; align-items: center; gap: 16px;">'
        '<div style="min-width: 0; overflow-wrap: anywhere;">'
        + ('<h2 style="margin: 0 0 4px; border: none; font-size: 10.5pt; color: inherit;">Official Clerk Attestation</h2>' if signed else "")
        + f'<p class="item-meta">Approved public minutes for {city_label} (Meeting ID #{escape_html(str(aid or ""))}).</p>'
        + (f'<p class="item-meta" style="margin-top: 8px;">Attested by Municipal Clerk: {blank("16em", "Signature")}</p>' if signed else "")
        + f'{verify_line}'
        '</div>'
        f'{qr_html}'
        '</div>'
    )


def build_minutes_pdf(
    agenda: dict,
    fetch_doc_bytes: Callable[[str], bytes],
    include_page_numbers: bool = True,
    preferences: dict | None = None,
    watermark_draft: bool = False,
) -> bytes:
    """Build a formatted Meeting Minutes Tagged PDF/UA via WeasyPrint."""
    prefs = preferences or {}
    logo_bytes = _city_logo(prefs, fetch_doc_bytes)

    kicker_text = DRAFT_MINUTES if watermark_draft else "MEETING MINUTES (APPROVED)"
    parts = [
        f'<p class="kicker" style="color: #1d4ed8;">{escape_html(kicker_text)}</p>',
        agenda_header_html(agenda, prefs, logo_bytes),
    ]

    if agenda.get("minutes_attendance"):
        parts.append("<h2>Attendance &amp; Roll Call</h2>")
        parts.append(typed_html(agenda["minutes_attendance"]))
    if agenda.get("minutes_notes"):
        parts.append("<h2>General Meeting Notes</h2>")
        notes = "\n".join(ln for ln in agenda["minutes_notes"].splitlines() if ln.strip() != MINUTES_DRAFT_END)
        parts.append(typed_html(notes))

    parts += _minutes_items_html(agenda.get("items", []))

    if not watermark_draft:
        parts.append(_attestation_html(agenda, prefs))

    # The title bar is where a listener learns that these minutes are a draft
    min_title = meeting_title(agenda, "Draft Minutes" if watermark_draft else "Minutes", "Meeting")
    return html_to_pdf_bytes(
        "\n".join(parts),
        title=min_title,
        include_page_numbers=include_page_numbers,
        watermark_draft=watermark_draft,
    )


def render_legislative_document_pdf(
    *,
    city_name: str,
    doc_kind: str,
    doc_number: str,
    title: str,
    body: str,
    meeting_date: str = "",
    effective_date: str = "",
    signatory_primary: str = "Mayor",
    signatory_secondary: str = "City Clerk",
) -> bytes:
    """Render a formal municipal Resolution, Ordinance, Proclamation, or Memo as a Tagged PDF."""
    kind_labels = {
        "resolution": "RESOLUTION",
        "ordinance": "ORDINANCE",
        "proclamation": "PROCLAMATION",
        "memo": "MEMORANDUM",
    }
    kind_label = kind_labels.get((doc_kind or "").lower(), "DOCUMENT")
    city_esc = escape_html((city_name or "Municipality").strip())
    raw_num = doc_number.strip()
    title_esc = escape_html(title.strip())

    meta_bits = []
    if meeting_date.strip():
        meta_bits.append(f"Meeting Date: {escape_html(in_words(meeting_date.strip()))}")
    if effective_date.strip():
        meta_bits.append(f"Effective Date: {escape_html(in_words(effective_date.strip()))}")
    meta_html = (
        f'<p style="color:#475569;font-size:9.5pt;margin:4pt 0 14pt;">{divider().join(meta_bits)}</p>'
        if meta_bits
        else ""
    )

    heading_line = f"{kind_label} NO. {raw_num}" if raw_num else kind_label
    full_title = f"{heading_line if raw_num else kind_label.title()} — {title.strip()}"
    if (doc_kind or "").lower() in ("resolution", "ordinance"):
        return render_model_pdf(
            number_line=heading_line, title=title.strip(), body=body, document_title=full_title,
            attested="Attested" if (doc_kind or "").lower() == "resolution" else "Attested:",  # as each model has it
            signatory_primary=signatory_primary or "Mayor", signatory_secondary=signatory_secondary or "City Clerk",
        )

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body.strip()) if p.strip()]

    def _fmt_para(raw_p: str) -> str:
        s = raw_p.strip()
        centered = False
        if s.lower().startswith("[center]"):
            centered = True
            s = s[8:]
            if s.lower().endswith("[/center]"):
                s = s[:-9]
            s = s.strip()
        is_list = has_typed_list(s)
        escaped = typed_html(s) if is_list else esc_multiline(s)
        escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
        align = "center" if centered else "justify"
        if is_list:
            return escaped
        return f'<p style="margin:0 0 10pt;text-align:{align};">{escaped}</p>'

    body_html = "\n".join(_fmt_para(p) for p in paragraphs)

    sig_html = ""
    if (doc_kind or "").lower() != "memo":
        sig_html = (
            '<div style="margin-top:28pt;display:flex;justify-content:space-between;gap:24pt;page-break-inside:avoid;">'
            '<div style="flex:1;min-width:0;overflow-wrap:anywhere;">'
            '<div data-tag="Form" title="Signature" style="border-bottom:1px solid #334155;height:24pt;"></div>'
            f'<p style="margin:4pt 0 0;font-size:9.5pt;"><strong>{escape_html(signatory_primary or "Mayor")}</strong></p>'
            '</div>'
            '<div style="flex:1;min-width:0;overflow-wrap:anywhere;">'
            '<div data-tag="Form" title="Signature" style="border-bottom:1px solid #334155;height:24pt;"></div>'
            f'<p style="margin:4pt 0 0;font-size:9.5pt;"><strong>Attest: {escape_html(signatory_secondary or "City Clerk")}</strong></p>'
            '</div>'
            '</div>'
        )

    hdr_align = "left" if (doc_kind or "").lower() == "memo" else "center"
    if meta_bits and hdr_align == "center":
        meta_html = f'<p style="color:#475569;font-size:9.5pt;margin:4pt 0 14pt;text-align:center;">{divider().join(meta_bits)}</p>'
    parts = [
        f'<p style="text-transform:uppercase;letter-spacing:1.2px;font-size:9.5pt;color:#1e3a8a;font-weight:700;margin:0 0 4pt;text-align:{hdr_align};">{city_esc}</p>',
        # One heading: the subject names the document, and starts no section of its own.
        f'<h1 style="font-size:15pt;border-bottom:1px solid #cbd5e1;padding-bottom:6pt;margin:0 0 8pt;text-align:{hdr_align};">'
        f'{escape_html(heading_line)} <br><span style="font-size:12pt;color:#0f172a;">{title_esc}</span></h1>',
        meta_html,
        body_html,
        sig_html,
    ]
    return html_to_pdf_bytes("\n".join(parts), title=full_title, include_page_numbers=True)
