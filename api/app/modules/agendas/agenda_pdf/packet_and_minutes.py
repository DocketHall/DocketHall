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


from ....env import settings as env_settings
from ....pdf.lists import has_typed_list, typed_html
from ....pdf.separate_process import page_counts
from ....pdf.ua import blank, divider, qr_img_html

logger = logging.getLogger(__name__)
# Raise this whenever a packet template or converter changes, so stored finalized packets are rendered again.
# Approved minutes are deliberately left out of it (see _agenda_pdf_cache_key).
PDF_RENDERER_VERSION = 14
# Roughly 1500 pages of text; later attachments are listed with a note instead of being copied in.
_MAX_PACKET_HTML_CHARS = 4_000_000
_DATA_URI_RE = re.compile(r'data:[^"]+')
# A table cell and a letter of picture data take more or less memory than a letter of text does.
_CELL_RE = re.compile(r"<t[dh][ >]")
_CHARS_PER_CELL = 150
_PICTURE_CHARS_PER_CHAR = 15
# Closes the generated part of the meeting notes; kept in the text so a new draft replaces only that part.
MINUTES_DRAFT_END = "[End of auto-generated draft]"



from .doc_renderers import (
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
    render_pptx_body_html,
    render_pptx_pdf,
    render_text_pdf,
    render_xlsx_body_html,
    render_xlsx_pdf,
    text_blocks,
)
from .... import tenancy

def meeting_title(agenda: dict, kind: str, untitled: str = "Meeting Agenda") -> str:
    """For the title bar, with the date: every regular meeting of a body has the same name."""
    date = agenda.get("meeting_date")
    return f"{agenda.get('title') or untitled} — {kind}" + (f" ({date})" if date else "")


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


def _render_agenda_summary(  # noqa: C901, PLR0912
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
                rev_html = ""
                if item.get("revision_status") == "revised":
                    rev_html = ' <span class="badge-rev">[REVISED]</span>'
                elif item.get("revision_status") == "addendum":
                    rev_html = ' <span class="badge-add">[ADDENDUM]</span>'
                parts.append('<div class="item-block">')
                parts.append(f'<h3>{item["position"]}. {escape_html(item["title"])}{rev_html}</h3>')
                if item.get("description"):
                    parts.append(typed_html(item["description"], cls="item-meta"))
                for lbl, key in (
                    ("Presenter", "presenter"),
                    ("Recommended Motion", "recommended_motion"),
                    ("Fiscal Impact", "fiscal_impact"),
                ):
                    if item.get(key):
                        parts.append(typed_html(item[key], label=lbl, cls="item-meta"))
                docs = item.get("documents", [])
                if docs:
                    parts.append('<ul class="doc-list">')
                    for d in docs:
                        parts.append(f'<li>{item["position"]}.{d["position"]} {escape_html(d["title"])} [{escape_html(d["doc_type"])}]</li>')
                    parts.append("</ul>")
                parts.append("</div>")

    if prefs.get("footer_disclosures"):
        parts.append("<h2>Additional Notes &amp; Disclosures</h2>")
        parts.append(typed_html(prefs["footer_disclosures"], cls="notes"))

    sum_title = meeting_title(agenda, "Summary")
    return html_to_pdf_bytes("\n".join(parts), title=sum_title, include_page_numbers=include_page_numbers)


def render_single_document_pdf(item: dict, doc: dict, data: bytes) -> bytes:
    """Render any supported supporting document as a standalone PDF."""
    dtype = doc["doc_type"]
    if dtype == "PDF":
        return data
    if dtype == "TEXT":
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


def _pdf_attachment_html(agenda: dict, doc: dict, data: bytes, base_url: str) -> str:
    """A PDF is linked, never merged: merging would strip the tags from the whole packet."""
    count = page_counts([data])[0]
    kind = "PDF, page count unknown" if count is None else f"PDF, {count} page{'' if count == 1 else 's'}"
    title = escape_html(doc["title"] or doc["filename"])
    path = attachment_file_path(agenda.get("id"), doc.get("id"))
    out = [f"<p>This attachment is a separate file and is not copied into this packet ({kind}).</p>"]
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


def _attachment_html(agenda: dict, doc: dict, raw: bytes, base_url: str) -> str:
    dtype = doc["doc_type"]
    if dtype == "PDF":
        return _pdf_attachment_html(agenda, doc, raw, base_url)
    if dtype == "TEXT":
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


def _render_full_html_packet(  # noqa: C901, PLR0912, PLR0915
    agenda: dict,
    prefs: dict,
    logo_bytes: bytes | None,
    fetch_doc_bytes: Callable[[str], bytes],
    include_item_cover_sheets: bool = True,
    include_page_numbers: bool = True,
) -> bytes:
    """Render an entire Agenda Packet (TOC, item covers, attachments) as a single Tagged PDF/UA."""
    parts = [agenda_header_html(agenda, prefs, logo_bytes)]
    items = agenda.get("items", [])
    base_url = resolve_minutes_base_url()

    parts.append("<h2>Table of Contents</h2>")
    if not items:
        parts.append("<p>No agenda items.</p>")
    else:
        for sec, sec_items in _group_by_section(items):
            if sec:
                parts.append(f'<h3 style="margin-top:12px;margin-bottom:4px;color:#1e3a8a;text-transform:uppercase;font-size:10.5pt;">{escape_html(sec)}</h3>')
            parts.append('<ul class="toc">')
            for item in sec_items:
                docs = item.get("documents", [])
                changed = {"revised": " [REVISED]", "addendum": " [ADDENDUM]"}.get(str(item.get("revision_status")), "")
                label = f'{item["position"]}. {escape_html(item["title"])}{changed}'
                if include_item_cover_sheets or docs:
                    label = f'<a href="#item-{item["position"]}">{label}</a>{_page_of(f"#item-{item["position"]}")}'
                parts.append(f"<li>{label}")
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
            parts.append("</ul>")

    if prefs.get("footer_disclosures"):
        parts.append("<h2>Additional Notes &amp; Disclosures</h2>")
        parts.append(typed_html(prefs["footer_disclosures"], cls="notes"))

    embedded_size = 0
    for item in items:
        docs = item.get("documents", [])
        if include_item_cover_sheets:
            prefix_parts = [p for p in [prefs.get("city_name"), agenda.get("body")] if p]
            if item.get("section"):
                prefix_parts.append(item["section"])
            prefix = " — ".join(escape_html(p) for p in prefix_parts)
            kicker = f"{prefix} — AGENDA ITEM {item['position']}" if prefix else f"AGENDA ITEM {item['position']}"
            rev_tag = ""
            if item.get("revision_status") == "revised":
                rev_tag = ' <span class="badge-rev">[REVISED]</span>'
            elif item.get("revision_status") == "addendum":
                rev_tag = ' <span class="badge-add">[ADDENDUM]</span>'
            parts.append(f'<section id="item-{item["position"]}" style="page-break-before: always;">')
            parts.append(f'<p class="kicker">{kicker}</p>')
            parts.append(f'<h2>{item["position"]}. {escape_html(item["title"])}{rev_tag}</h2>')
            if item.get("description"):
                parts.append(typed_html(item["description"]))
            for lbl, key in (
                ("Presenter", "presenter"),
                ("Recommended Motion", "recommended_motion"),
                ("Fiscal Impact", "fiscal_impact"),
            ):
                if item.get(key):
                    parts.append(typed_html(item[key], label=lbl))
            parts.append("</section>")
        elif docs:
            parts.append(f'<h2 id="item-{item["position"]}">{item["position"]}. {escape_html(item["title"])}</h2>')

        for doc in docs:
            parts.append(f'<section id="doc-{item["position"]}-{doc["position"]}" style="page-break-before: always;">')
            parts.append(f'<h3>{item["position"]}.{doc["position"]} {escape_html(doc["title"])}</h3>')
            try:
                block, text, heavy = None, 0, 0
                if embedded_size < _MAX_PACKET_HTML_CHARS or doc["doc_type"] == "PDF":
                    block = _attachment_html(agenda, doc, fetch_doc_bytes(doc["object_key"]), base_url)
                    text, heavy = _sizes(block)
                # Text may run a little over the limit. Tables and pictures may not: they can run the server out of memory.
                if block is None or (heavy and doc["doc_type"] != "PDF" and embedded_size + text + heavy > _MAX_PACKET_HTML_CHARS):
                    parts.append(
                        "<p>Packet truncated: this attachment does not fit within the packet's size limit, so it is not "
                        "copied in. Ask the City Clerk for the file.</p>"
                    )
                else:
                    embedded_size += text + heavy
                    parts.append(block)
            except Exception:
                logger.warning("Failed to embed attachment %s (%s) into HTML packet", doc.get("filename"), doc.get("doc_type"), exc_info=True)
                parts.append(f'<p class="meta">Could not embed {escape_html(doc["doc_type"])} ({escape_html(doc["filename"])})</p>')
            parts.append("</section>")

    pkt_title = meeting_title(agenda, "Packet")
    return html_to_pdf_bytes("\n".join(parts), title=pkt_title, include_page_numbers=include_page_numbers)


def build_agenda_packet_pdf(
    agenda: dict,
    fetch_doc_bytes: Callable[[str], bytes],
    include_item_cover_sheets: bool = True,
    include_page_numbers: bool = True,
    preferences: dict | None = None,
    summary_only: bool = False,
) -> bytes:
    """Build a single tagged PDF with the Table of Contents, all items and their attachments in order."""
    prefs = preferences or {}
    logo_bytes: bytes | None = None
    if prefs.get("city_logo_key"):
        try:
            logo_bytes = fetch_doc_bytes(prefs["city_logo_key"])
        except Exception:
            logger.warning("Could not read the city logo", exc_info=True)
            logo_bytes = None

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
    )


def resolve_minutes_base_url() -> str:
    """Resolve the public base URL for minutes verification QR codes, respecting multi-tenant hosts."""
    app_base = env_settings.app_base_url.strip().rstrip("/")
    try:
        return tenancy.resolve_tenant_base_url()
    except Exception:
        logger.debug("Could not resolve tenant base URL for minutes QR URL", exc_info=True)
        return app_base


def build_minutes_pdf(  # noqa: C901, PLR0912, PLR0915
    agenda: dict,
    fetch_doc_bytes: Callable[[str], bytes],
    include_page_numbers: bool = True,
    preferences: dict | None = None,
    watermark_draft: bool = False,
) -> bytes:
    """Build a formatted Meeting Minutes Tagged PDF/UA via WeasyPrint."""
    prefs = preferences or {}
    logo_bytes: bytes | None = None
    if prefs.get("city_logo_key"):
        try:
            logo_bytes = fetch_doc_bytes(prefs["city_logo_key"])
        except Exception:
            logger.warning("Could not read the city logo", exc_info=True)
            logo_bytes = None

    kicker_text = "DRAFT MEETING MINUTES (PENDING APPROVAL)" if watermark_draft else "MEETING MINUTES (APPROVED)"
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

    items = agenda.get("items", [])
    if not items:
        parts.append("<p>No agenda items recorded.</p>")
    else:
        last_sec = None
        for item in items:
            sec = (item.get("section") or "").strip()
            if sec and sec != last_sec:
                parts.append(f'<h2>{escape_html(sec)}</h2>')
            last_sec = sec
            parts.append('<div class="item-block">')
            parts.append(f'<h3>{item["position"]}. {escape_html(item["title"])}</h3>')

            action_parts = []
            if item.get("minutes_action"):
                action_parts.append(f"<strong>Action:</strong> {escape_html(item['minutes_action'])}")
            if item.get("minutes_motion_by"):
                m_str = escape_html(item["minutes_motion_by"])
                if item.get("minutes_second_by"):
                    m_str += f" (Second: {escape_html(item['minutes_second_by'])})"
                action_parts.append(f"<strong>Motion:</strong> {m_str}")
            elif item.get("minutes_second_by"):
                action_parts.append(f"<strong>Second:</strong> {escape_html(item['minutes_second_by'])}")
            if item.get("minutes_vote"):
                action_parts.append(f"<strong>Vote:</strong> {escape_html(item['minutes_vote'])}")
            if action_parts:
                parts.append(f'<p class="item-meta">{divider().join(action_parts)}</p>')
            if item.get("minutes_notes"):
                parts.append(typed_html(item["minutes_notes"], cls="item-meta"))
            elif not action_parts:
                parts.append('<p class="item-meta"><em>No action or notes recorded.</em></p>')
            parts.append("</div>")

    if not watermark_draft:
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
        parts.append(
            '<div style="margin-top: 24px; padding: 12px 14px; border: 1px solid #cbd5e1; border-radius: 6px; background: #f8fafc; display: flex; justify-content: space-between; align-items: center; gap: 16px;">'
            '<div style="min-width: 0; overflow-wrap: anywhere;">'
            '<h2 style="margin: 0 0 4px; border: none; font-size: 10.5pt; color: inherit;">Official Clerk Attestation</h2>'
            f'<p class="item-meta">Approved public minutes for {city_label} (Meeting ID #{escape_html(str(aid or ""))}).</p>'
            f'<p class="item-meta" style="margin-top: 8px;">Attested by Municipal Clerk: {blank("16em")}</p>'
            f'{verify_line}'
            '</div>'
            f'{qr_html}'
            '</div>'
        )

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
        meta_bits.append(f"Meeting Date: {escape_html(meeting_date.strip())}")
    if effective_date.strip():
        meta_bits.append(f"Effective Date: {escape_html(effective_date.strip())}")
    meta_html = (
        f'<p style="color:#475569;font-size:9.5pt;margin:4pt 0 14pt;">{divider().join(meta_bits)}</p>'
        if meta_bits
        else ""
    )

    heading_line = f"{kind_label} NO. {raw_num}" if raw_num else kind_label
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
            '<div style="border-bottom:1px solid #334155;height:24pt;"></div>'
            f'<p style="margin:4pt 0 0;font-size:9.5pt;"><strong>{escape_html(signatory_primary or "Mayor")}</strong></p>'
            '</div>'
            '<div style="flex:1;min-width:0;overflow-wrap:anywhere;">'
            '<div style="border-bottom:1px solid #334155;height:24pt;"></div>'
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
    full_title = f"{heading_line if raw_num else kind_label.title()} — {title.strip()}"
    return html_to_pdf_bytes("\n".join(parts), title=full_title, include_page_numbers=True)
