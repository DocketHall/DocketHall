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

"""Municipal Codification module: recursive City Code tree, revisions, OCR/PDF/URL/ZIP bulk import, & reader."""
"""Municipal Codification core routes: tree, chapters, sections, PDF export."""
import base64
from datetime import datetime
import hashlib
import io
import json
import logging
import re
import threading
from collections.abc import Callable
from urllib.parse import urlparse, urlsplit
import uuid

logger = logging.getLogger(__name__)

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse, Response
from psycopg import sql
from pydantic import BaseModel, Field
from pypdf import PdfReader

from ..env import settings as env_settings
from ..agenda_pdf.office_html import NestedLists
from ..agenda_pdf.packet_and_minutes import PDF_RENDERER_VERSION
from ..pdf.ua import NO_DESCRIPTION_ALT, esc, is_placeholder_alt, render_pdf_ua
from ..audit import record_audit
from ..auth.sessions import current_user, require_permission
from ..auth.roles import has_permission
from ..auth.config import require_not_demo_mode
from ..blog_utils import MAX_IMAGE_DIMENSION, MAX_IMAGE_PIXELS, detect_safe_image_type, strip_image_metadata
from ..db import pool
from ..site_settings.queries import load_city_title
from ..mail import get_app_base_url
from ..registry import is_public_card_enabled, require_public_card_enabled
from ..render_limits import render_gate
from ..storage import document_bucket, document_storage, remove_storage_objects, safe_inline_media_type, staged_object
from ..subscriptions import notify_topic_subscribers
from ..tenancy import get_current_tenant_slug, resolve_tenant_base_url, tenant_object_key
from .schema import (
    MAX_CODE_PDF_BYTES,
    _ALLOWED_NODE_TYPES,
    _SAFE_FILENAME_RE,
)
from .. import storage
from .models import CodeOut
from ..rows import Conn, returned_row
from psycopg.errors import ForeignKeyViolation, UniqueViolation

router = APIRouter(prefix="/api/codification", tags=["codification"])
_MAX_CODIF_IMAGE_BYTES = 10 * 1024 * 1024


def _read_storage_limited(obj, max_bytes: int) -> bytes:
    """Read a MinIO/S3 object up to max_bytes while guaranteeing connection release."""
    try:
        data = obj.read(max_bytes + 1)
    finally:
        obj.close()
        obj.release_conn()
    if len(data) > max_bytes:
        raise ValueError("Stored object exceeds size limit")
    return data


def validate_optional_source_pdf_url(raw: str) -> str:
    """Validate optional source_pdf_url (must be empty or a clean http/https URL)."""
    val = (raw or "").strip()
    if not val:
        return ""
    if len(val) > 2000:
        raise HTTPException(status_code=400, detail="Source PDF URL is too long")
    if any(ord(c) < 32 or c == "\x7f" for c in val) or "\\" in val or "%5c" in val.lower():
        raise HTTPException(status_code=400, detail="Invalid source PDF URL")
    if any(ch.isspace() for ch in val):
        raise HTTPException(status_code=400, detail="Invalid source PDF URL")
    parsed = urlsplit(val)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise HTTPException(status_code=400, detail="Source PDF URL must use http:// or https://")
    return val


class ChapterIn(BaseModel):
    code_prefix: str = Field(..., min_length=1, max_length=64)
    title: str = Field(..., min_length=1, max_length=250)
    description: str = Field("", max_length=4000)
    sort_order: int = 0
    is_published: bool = True


class ChapterPatch(BaseModel):
    code_prefix: str | None = Field(None, max_length=64)
    title: str | None = Field(None, max_length=250)
    description: str | None = Field(None, max_length=4000)
    sort_order: int | None = None
    is_published: bool | None = None


class SectionIn(BaseModel):
    chapter_id: int
    parent_id: int | None = None
    node_type: str = Field(default="section", max_length=32)
    section_number: str = Field(..., min_length=1, max_length=64)
    article: str = Field(default="", max_length=200)
    title: str = Field(..., min_length=1, max_length=300)
    summary: str = Field("", max_length=4000)
    body: str = Field("", max_length=500000)
    ordinance_ref: str = Field("", max_length=120)
    effective_date: str = Field(default="", max_length=40)
    source_pdf_url: str = Field(default="", max_length=2000)
    sort_order: int = 0
    is_published: bool = False


class SectionPatch(BaseModel):
    parent_id: int | None = None
    node_type: str | None = Field(None, max_length=32)
    section_number: str | None = Field(None, max_length=64)
    article: str | None = Field(None, max_length=200)
    title: str | None = Field(None, max_length=300)
    summary: str | None = Field(None, max_length=4000)
    body: str | None = Field(None, max_length=500000)
    ordinance_ref: str | None = Field(None, max_length=120)
    effective_date: str | None = Field(None, max_length=40)
    source_pdf_url: str | None = Field(None, max_length=2000)
    sort_order: int | None = None
    is_published: bool | None = None
    change_summary: str = Field("", max_length=500)
    # The updated_at the editor loaded; a mismatch means someone else has saved since
    expected_updated_at: str | None = Field(None, max_length=64)


def norm_node_type(val: str | None) -> str:
    clean = (val or "section").strip().lower()
    return clean if clean in _ALLOWED_NODE_TYPES else "section"


_MD_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)\)")


def _neutralise_placeholder_alts(body: str | None) -> str:
    """Never publish alt text such as "alternative text" or a file name as if it described a picture."""
    return _MD_IMAGE_RE.sub(
        lambda m: f"![{NO_DESCRIPTION_ALT}]({m.group(2)})" if is_placeholder_alt(m.group(1)) else m.group(0),
        body or "",
    )


def _image_alt_warnings(body: str | None) -> list[str]:
    bad = [m.group(1).strip() for m in _MD_IMAGE_RE.finditer(body or "") if is_placeholder_alt(m.group(1))]
    if not bad:
        return []
    shown = ", ".join(f'"{alt}"' if alt else "(empty)" for alt in bad[:5])
    return [f"{len(bad)} image(s) need a real description of what they show. Current text: {shown}"]


def _load_tree(conn: Conn, published_only: bool, q: str = "") -> list[dict]:  # noqa: C901
    c_where = sql.SQL("WHERE is_published = TRUE ") if published_only else sql.SQL("")
    c_rows = conn.execute(
        sql.SQL(
            "SELECT id, code_prefix, title, description, sort_order, is_published "
            "FROM code_chapters {}ORDER BY sort_order ASC, code_prefix ASC"
        ).format(c_where)
    ).fetchall()

    s_where = sql.SQL("WHERE is_published = TRUE ") if published_only else sql.SQL("")
    s_rows = conn.execute(
        sql.SQL(
            "SELECT id, chapter_id, parent_id, node_type, section_number, article, title, summary, body, "
            "       ordinance_ref, effective_date, source_pdf_url, object_key, "
            "       sort_order, is_published, updated_at "
            "FROM code_sections {}ORDER BY sort_order ASC, section_number ASC, id ASC"
        ).format(s_where)
    ).fetchall()

    nodes_by_id: dict[int, dict] = {}
    ordered_nodes: list[dict] = []
    for s in s_rows:
        item = {
            "id": s["id"],
            "chapter_id": s["chapter_id"],
            "parent_id": s["parent_id"],
            "node_type": s["node_type"] or "section",
            "section_number": s["section_number"],
            "article": s["article"] or "",
            "title": s["title"],
            "summary": s["summary"],
            "body": _neutralise_placeholder_alts(s["body"]) if published_only else s["body"],
            "ordinance_ref": s["ordinance_ref"],
            "effective_date": s["effective_date"],
            "source_pdf_url": s["source_pdf_url"],
            "has_uploaded_pdf": bool(s["object_key"]),
            "sort_order": s["sort_order"],
            "is_published": bool(s["is_published"]),
            "updated_at": s["updated_at"].isoformat() if s["updated_at"] else None,
            "parent_pdf_section_id": None,
            "descendant_count": 0,
            "children": [],
        }
        nodes_by_id[item["id"]] = item
        ordered_nodes.append(item)

    roots_by_chap: dict[int, list[dict]] = {}
    for item in ordered_nodes:
        pid = item["parent_id"]
        if pid is None:
            roots_by_chap.setdefault(item["chapter_id"], []).append(item)
        elif pid in nodes_by_id:
            nodes_by_id[pid]["children"].append(item)
        # Orphaned children whose parent is unpublished are intentionally excluded

    def enrich_node(node: dict, inherited_pdf_id: int | None) -> int:
        own_pdf = node["has_uploaded_pdf"] or bool((node["source_pdf_url"] or "").strip())
        if not own_pdf and inherited_pdf_id is not None:
            node["parent_pdf_section_id"] = inherited_pdf_id
        next_pdf_id = node["id"] if own_pdf else inherited_pdf_id
        desc = len(node["children"])
        for ch_node in node["children"]:
            desc += enrich_node(ch_node, next_pdf_id)
        node["descendant_count"] = desc
        return desc

    ql = q.strip().lower()

    def filter_node(node: dict) -> dict | None:
        hay = (
            f"{node['section_number']} {node['article']} {node['title']} "
            f"{node['summary']} {node['body']} {node['ordinance_ref']}"
        ).lower()
        self_match = True if not ql else (ql in hay)
        kept_children: list[dict] = []
        for c in node["children"]:
            fc = filter_node(c)
            if fc is not None:
                kept_children.append(fc)
        if ql and not self_match and not kept_children:
            return None
        return {**node, "matched": self_match, "children": kept_children}

    out = []
    for c in c_rows:
        roots = roots_by_chap.get(c["id"], [])
        for r in roots:
            enrich_node(r, None)
        if ql:
            filtered_roots = [fr for r in roots if (fr := filter_node(r)) is not None]
            if not filtered_roots and ql not in f"{c['code_prefix']} {c['title']}".lower():
                continue
            c_secs = filtered_roots
        else:
            c_secs = roots
        out.append({
            "id": c["id"],
            "code_prefix": c["code_prefix"],
            "title": c["title"],
            "description": c["description"],
            "sort_order": c["sort_order"],
            "is_published": bool(c["is_published"]),
            "sections": c_secs,
        })
    return out


# ------------------------------------------------------------------ public endpoints
@router.get("/public", dependencies=[Depends(require_public_card_enabled("codification"))], response_model=CodeOut, response_model_exclude_unset=True)
def get_public_code(q: str = Query("", max_length=120)):
    with pool.connection() as conn:
        return {"chapters": _load_tree(conn, published_only=True, q=q)}


_CODIF_IMAGE_EXT_MIME = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "gif": "image/gif",
    "webp": "image/webp",
}
_SAFE_CODIF_IMAGE_RE = re.compile(r"^[a-f0-9]{12}\.(png|jpg|gif|webp)$")
_MD_IMAGE_LINE_RE = re.compile(r"^!\[([^\]]*)\]\(([^)\s]+)\)$")
_LOCAL_CODIF_IMG_URL_RE = re.compile(r"^/api/codification/images/(\d+)/([a-f0-9]{12}\.(?:png|jpg|gif|webp))$")


def _build_pdf_image_html(img_url: str, alt_text: str) -> str | None:
    m = _LOCAL_CODIF_IMG_URL_RE.match(img_url)
    if not m:
        return None
    sec_id, fname = m.group(1), m.group(2)
    key = tenant_object_key(f"codification/images/{sec_id}/{fname}")
    try:
        data = _read_storage_limited(document_storage().get_object(document_bucket(), key), _MAX_CODIF_IMAGE_BYTES)
        if not data:
            return None
        # Imported here: slow to load.
        from PIL import Image as PILImage

        PILImage.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
        with PILImage.open(io.BytesIO(data)) as im:
            w, h = im.size
            if (
                w <= 0
                or h <= 0
                or w > MAX_IMAGE_DIMENSION
                or h > MAX_IMAGE_DIMENSION
                or (w * h) > MAX_IMAGE_PIXELS
            ):
                return None
            out = io.BytesIO()
            im.convert("RGBA").save(out, format="PNG")
            b64 = base64.b64encode(out.getvalue()).decode("ascii")
        alt = esc(NO_DESCRIPTION_ALT if is_placeholder_alt(alt_text) else alt_text)
        return f'<figure style="text-align:center;margin:8pt 0;"><img src="data:image/png;base64,{b64}" alt="{alt}" style="max-width:6.2in;max-height:5.5in;" /></figure>'
    except Exception:
        logger.warning("Could not place a picture in the PDF", exc_info=True)
        return None


_CODE_TOP_NUM_RE = re.compile(r"^(\d+)\.\s+")
_CODE_ALPHA_RE = re.compile(r"^([a-z])\.\s+")
_CODE_ROMAN_RE = re.compile(r"^(i{1,3}|iv|vi{0,3}|ix|x)\.\s+", re.IGNORECASE)
_CODE_UPPER_RE = re.compile(r"^([A-Z])\.\s+")
_CODE_PAREN_NUM_RE = re.compile(r"^\((\d+)\)\s+")
_CODE_PAREN_ALPHA_RE = re.compile(r"^\(([a-z])\)\s+")
_CODE_PAREN_UPPER_RE = re.compile(r"^\(([A-Z])\)\s+")
_CODE_PAREN_ROMAN_RE = re.compile(r"^\((i{1,3}|iv|vi{0,3}|ix|x)\)\s+", re.IGNORECASE)
_CODE_BULLET_RE = re.compile(r"^[•\-\*]\s+")


def _code_paragraph_indent_level(line: str, state: dict[str, str | int]) -> int:  # noqa: C901
    """Return hanging-indent level (0-3) for municipal code outline paragraphs."""
    # Check multi-character roman numerals before single-letter alpha (e.g. 'ii.' vs 'a.')
    m_roman = _CODE_ROMAN_RE.match(line)
    if m_roman:
        roman_num = m_roman.group(1).lower()
        if len(roman_num) > 1:
            state["last_level"] = 2
            return 2
        if roman_num == "i" and state.get("last_alpha") != "h" and int(state.get("last_level", 0)) >= 1:
            state["last_level"] = 2
            return 2

    if _CODE_TOP_NUM_RE.match(line):
        state["last_level"] = 0
        state["last_alpha"] = ""
        return 0
    m_alpha = _CODE_ALPHA_RE.match(line)
    if m_alpha:
        state["last_alpha"] = m_alpha.group(1)
        state["last_level"] = 1
        return 1
    if _CODE_UPPER_RE.match(line):
        state["last_level"] = 2
        return 2
    if _CODE_PAREN_NUM_RE.match(line):
        lvl = 0 if int(state.get("last_level", 0)) == 0 else 2
        state["last_level"] = lvl
        return lvl
    if roman := _CODE_PAREN_ROMAN_RE.match(line):
        roman_num = roman.group(1).lower()
        if len(roman_num) > 1 or (roman_num == "i" and state.get("last_alpha") != "h" and int(state.get("last_level", 0)) >= 1):
            state["last_level"] = 2
            return 2
    m_pa = _CODE_PAREN_ALPHA_RE.match(line)
    if m_pa:
        state["last_alpha"] = m_pa.group(1)
        state["last_level"] = 1
        return 1
    if _CODE_PAREN_UPPER_RE.match(line):
        state["last_level"] = 2
        return 2
    if _CODE_BULLET_RE.match(line):
        return min(3, max(1, int(state.get("last_level", 0)) + 1))
    return int(state.get("last_level", 0))


_CODE_MARKER_RES = (
    _CODE_TOP_NUM_RE, _CODE_ALPHA_RE, _CODE_ROMAN_RE, _CODE_UPPER_RE, _CODE_PAREN_NUM_RE,
    _CODE_PAREN_ALPHA_RE, _CODE_PAREN_UPPER_RE, _CODE_PAREN_ROMAN_RE, _CODE_BULLET_RE,
)


_MD_TABLE_SEP_RE = re.compile(r"^\|?[\s:-]+\|[\s|:-]*$")


def _split_md_table_row(line: str) -> list[str]:
    trimmed = line.strip()
    if trimmed.startswith("|"):
        trimmed = trimmed[1:]
    if trimmed.endswith("|"):
        trimmed = trimmed[:-1]
    return [cell.strip() for cell in trimmed.split("|")]


def _render_code_body_html(body_txt: str) -> list[str]:  # noqa: C901, PLR0912, PLR0915
    """Render municipal code body text with outline indentation, Markdown tables, and embedded images."""
    out: list[str] = []
    lists = NestedLists(out)  # outline paragraphs; the legal numbering stays as typed
    state: dict[str, str | int] = {"last_level": 0, "last_alpha": ""}
    lines = (body_txt or "").splitlines()
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        if not stripped:
            i += 1
            continue
        if (
            "|" in stripped
            and i + 1 < len(lines)
            and _MD_TABLE_SEP_RE.match(lines[i + 1].strip())
        ):
            headers = _split_md_table_row(stripped)
            if headers:
                lists.close()
                i += 2
                rows: list[list[str]] = []
                while i < len(lines):
                    row_line = lines[i].strip()
                    if not row_line or "|" not in row_line:
                        break
                    cells = _split_md_table_row(row_line)
                    while len(cells) < len(headers):
                        cells.append("")
                    rows.append(cells[: len(headers)])
                    i += 1
                thead = "".join(f'<th scope="col">{esc(h)}</th>' for h in headers)
                tbody_parts = []
                for row in rows:
                    tds = "".join(f"<td>{esc(c)}</td>" for c in row)
                    tbody_parts.append(f"<tr>{tds}</tr>")
                tbody = "".join(tbody_parts)
                out.append(
                    f'<table class="data-table"><thead><tr>{thead}</tr></thead><tbody>{tbody}</tbody></table>'
                )
                continue
        img_m = _MD_IMAGE_LINE_RE.match(stripped)
        if img_m:
            lists.close()
            alt_txt, img_url = img_m.group(1).strip(), img_m.group(2).strip()
            img_html = _build_pdf_image_html(img_url, alt_txt)
            if img_html is not None:
                out.append(img_html)
            else:
                label = NO_DESCRIPTION_ALT if is_placeholder_alt(alt_txt) else alt_txt
                out.append(f"<p><em>[Figure: {esc(label)}]</em></p>")
            i += 1
            continue
        lvl = _code_paragraph_indent_level(stripped, state)
        if any(rx.match(stripped) for rx in _CODE_MARKER_RES):
            lists.add(lvl, "ol", esc(stripped))
        elif lvl > 0 and lists.stack:
            out.append(f"<p>{esc(stripped)}</p>")  # continuation of the item above
        else:
            lists.close()
            out.append(f"<p>{esc(stripped)}</p>")
        i += 1
    lists.close()
    return out


_MAX_LINKED_PDF_BYTES = 100 * 1024 * 1024


def _attached_pdf_html(section_id: int, label: str, data: bytes | None, base_url: str) -> str:
    """A section whose text exists only as a PDF gets a link: merging it would strip the book's tags."""
    kind = "PDF"
    if data:
        try:
            count = len(PdfReader(io.BytesIO(data)).pages)
            kind = f"PDF, {count} page{'' if count == 1 else 's'}"
        except Exception:
            logger.warning("Unable to count pages of the PDF for code section %s", section_id, exc_info=True)
    path = f"/api/codification/sections/{section_id}/pdf"
    intro = f"<p>The full text of this section is a separate file ({kind}).</p>"
    if not base_url:
        return f'{intro}<p class="meta">File address on the city website: {esc(path)}</p>'
    url = esc(base_url + path)
    return f'{intro}<p><a href="{url}">Open {esc(label)} ({kind})</a></p><p class="meta">{url}</p>'


def _append_pdf_toc_and_html(
    nodes: list[dict],
    depth: int,
    toc_parts: list[str],
    body_parts: list[str],
    sec_keys: dict[int, str],
    base_url: str,
    read_pdf: Callable[[str], bytes | None],
) -> None:
    htag = f"h{min(6, depth + 2)}"
    toc_parts.append("<ul>")
    for sec in nodes:
        label_prefix = "Article" if sec.get("node_type") == "article" else "Sec."
        label = f"{label_prefix} {sec['section_number']} — {sec['title']}"
        toc_parts.append(f'<li><a href="#sec-{sec["id"]}">{esc(label)}</a>')
        if sec.get("article") and depth == 0:
            body_parts.append(f'<p class="meta"><em>{esc(sec["article"])}</em></p>')
        body_parts.append(f'<{htag} id="sec-{sec["id"]}">{esc(label)}</{htag}>')
        if sec.get("ordinance_ref") or sec.get("effective_date"):
            body_parts.append(
                f'<p class="meta"><em>Ordinance: {esc(sec.get("ordinance_ref") or "—")} | Effective: {esc(sec.get("effective_date") or "—")}</em></p>'
            )
        if sec.get("summary"):
            body_parts.append(f"<p><strong>Summary:</strong> {esc(sec['summary'])}</p>")
        body_txt = (sec.get("body") or "").strip()
        obj_key = sec_keys.get(sec["id"], "")
        has_children = bool(sec.get("children"))
        if body_txt:
            body_parts.extend(_render_code_body_html(body_txt))
        elif obj_key:
            body_parts.append(_attached_pdf_html(sec["id"], label, read_pdf(obj_key), base_url))
        elif not has_children:
            body_parts.append("<p><em>No body text recorded.</em></p>")

        if has_children:
            _append_pdf_toc_and_html(
                sec["children"], depth + 1, toc_parts, body_parts, sec_keys, base_url, read_pdf
            )
        toc_parts.append("</li>")
    toc_parts.append("</ul>")


def build_full_code_pdf(
    city_title: str,
    chapters: list[dict],
    sec_keys: dict[int, str],
    base_url: str,
    read_pdf: Callable[[str], bytes | None],
) -> bytes:
    """Render the published code as one tagged PDF with a linked contents list."""
    heading_title = f"{city_title} — Municipal City Code" if city_title else "Municipal City Code"
    toc_parts: list[str] = [f"<h1>{esc(heading_title)}</h1>", "<h2>Table of Contents</h2>"]
    body_parts: list[str] = []

    if not chapters:
        toc_parts.append("<p>No published code chapters are currently available.</p>")
    else:
        toc_parts.append('<ul class="toc">')
        for ch in chapters:
            label = f"{ch['code_prefix']} — {ch['title']}"
            toc_parts.append(f'<li><a href="#ch-{ch["id"]}">{esc(label)}</a>')
            body_parts.append(f'<section class="page-break"><h1 id="ch-{ch["id"]}">{esc(label)}</h1>')
            if ch.get("description"):
                body_parts.append(f"<p>{esc(ch['description'])}</p>")
            if ch.get("sections"):
                _append_pdf_toc_and_html(
                    ch["sections"], 0, toc_parts, body_parts, sec_keys, base_url, read_pdf
                )
            body_parts.append("</section>")
            toc_parts.append("</li>")
        toc_parts.append("</ul>")

    return render_pdf_ua(
        heading_title,
        "".join(toc_parts) + "".join(body_parts),
        extra_css='.toc a::after { content: " (page " target-counter(attr(href url), page) ")"; }',
    )


_FULL_CODE_PDF_CACHE: dict[str, tuple[str, bytes]] = {}
_FULL_CODE_PDF_CACHE_LOCK = threading.Lock()


@router.get("/public/full.pdf", dependencies=[Depends(require_public_card_enabled("codification"))])
def get_full_code_pdf(download: bool = False):
    """Compile all published City Code chapters and hierarchical sections into a single PDF."""
    with pool.connection() as conn:
        chapters = _load_tree(conn, published_only=True, q="")
        city_title = load_city_title(conn)
        sec_keys = {
            r["id"]: r["object_key"]
            for r in conn.execute("SELECT id, object_key FROM code_sections WHERE object_key <> ''").fetchall()
        }

    tenant_slug = (get_current_tenant_slug() or "default").lower().strip()
    base_url = resolve_tenant_base_url()
    fingerprint = hashlib.sha256(
        json.dumps(
            {
                "city_title": city_title, "chapters": chapters, "sec_keys": sorted(sec_keys.items()),
                "base_url": base_url, "renderer": PDF_RENDERER_VERSION,
            },
            sort_keys=True,
            default=str,
        ).encode("utf-8")
    ).hexdigest()
    disp = "attachment" if download else "inline"
    headers = {
        "Content-Disposition": f'{disp}; filename="Municipal_City_Code.pdf"',
        "X-Content-Type-Options": "nosniff",
    }
    with _FULL_CODE_PDF_CACHE_LOCK:
        cached = _FULL_CODE_PDF_CACHE.get(tenant_slug)
        if cached and cached[0] == fingerprint:
            return Response(content=cached[1], media_type="application/pdf", headers=headers)

    def build_and_cache() -> bytes:
        remaining = _MAX_LINKED_PDF_BYTES

        def _read_pdf(obj_key: str) -> bytes | None:
            """Bytes for the page count, or None when unreadable or over the total budget."""
            nonlocal remaining
            if remaining <= 0:
                return None
            try:
                obj = document_storage().get_object(document_bucket(), obj_key)
                try:
                    raw = obj.read(remaining + 1)
                finally:
                    obj.close()
                    obj.release_conn()
            except Exception:
                logger.warning("Could not read stored PDF %s for the full City Code PDF", obj_key, exc_info=True)
                return None
            if len(raw) > remaining:
                return None
            remaining -= len(raw)
            return raw

        main_bytes = build_full_code_pdf(city_title, chapters, sec_keys, base_url, _read_pdf)
        with _FULL_CODE_PDF_CACHE_LOCK:
            if len(_FULL_CODE_PDF_CACHE) >= 8 and tenant_slug not in _FULL_CODE_PDF_CACHE:
                _FULL_CODE_PDF_CACHE.pop(next(iter(_FULL_CODE_PDF_CACHE)), None)
            _FULL_CODE_PDF_CACHE[tenant_slug] = (fingerprint, main_bytes)
        return main_bytes

    main_bytes = render_gate.run(f"{tenant_slug}:full_code:{fingerprint}", build_and_cache, public=True)
    return Response(content=main_bytes, media_type="application/pdf", headers=headers)


def _section_ancestors_published(conn: Conn, section_id: int) -> bool:
    row = conn.execute(
        "WITH RECURSIVE anc AS ("
        "  SELECT id, parent_id, is_published FROM code_sections WHERE id = %s "
        "  UNION ALL "
        "  SELECT cs.id, cs.parent_id, cs.is_published FROM code_sections cs JOIN anc ON cs.id = anc.parent_id"
        ") SELECT bool_and(is_published) FROM anc",
        (section_id,),
    ).fetchone()
    return bool(row and row[0])


def section_publicly_visible(conn: Conn, section_id: int) -> bool:
    """True when the section, every section above it, and its chapter are all published."""
    row = conn.execute(
        "SELECT c.is_published FROM code_sections s JOIN code_chapters c ON c.id = s.chapter_id WHERE s.id = %s",
        (section_id,),
    ).fetchone()
    return bool(row and row[0]) and _section_ancestors_published(conn, section_id)


_DESCENDANT_FIELDS = ("section_number", "title", "body", "ordinance_ref", "effective_date", "depth")


def _descendants_in_tree_order(conn: Conn, section_id: int, include_drafts: bool) -> list[tuple]:
    """Descendants of a section in reading order: each section is followed by its own children."""
    rows = conn.execute(
        "WITH RECURSIVE sub AS ("
        "  SELECT id, parent_id, section_number, title, body, ordinance_ref, effective_date, sort_order, 1 AS depth, ARRAY[id] AS path "
        "  FROM code_sections WHERE parent_id = %s AND (is_published = TRUE OR %s) "
        "  UNION ALL "
        "  SELECT cs.id, cs.parent_id, cs.section_number, cs.title, cs.body, cs.ordinance_ref, cs.effective_date, cs.sort_order, sub.depth + 1, sub.path || cs.id "
        "  FROM code_sections cs JOIN sub ON cs.parent_id = sub.id "
        "  WHERE (cs.is_published = TRUE OR %s) AND NOT (cs.id = ANY(sub.path)) AND sub.depth < 32"
        ") SELECT id, parent_id, section_number, title, body, ordinance_ref, effective_date, depth "
        "FROM sub ORDER BY sort_order, section_number, id",
        (section_id, include_drafts, include_drafts),
    ).fetchall()
    by_parent: dict[int, list[tuple]] = {}
    for row in rows:
        by_parent.setdefault(row["parent_id"], []).append(row)
    out: list[tuple] = []
    stack = list(reversed(by_parent.get(section_id, [])))
    while stack:
        row = stack.pop()
        out.append(tuple(row[column] for column in _DESCENDANT_FIELDS))
        stack.extend(reversed(by_parent.pop(row["id"], [])))
    return out


@router.get("/sections/{section_id}/pdf")
def get_section_pdf(section_id: int, request: Request):  # noqa: C901
    """Section PDF: open to everyone once published, and to code managers while it is a draft."""
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT s.section_number, s.title, s.body, s.ordinance_ref, s.effective_date, "
            "       s.source_pdf_url, s.object_key, c.code_prefix, c.title AS chapter_title, s.chapter_id "
            "FROM code_sections s JOIN code_chapters c ON c.id = s.chapter_id "
            "WHERE s.id = %s",
            (section_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Code section not found")
        is_public = is_public_card_enabled("codification") and section_publicly_visible(conn, section_id)
        if not is_public:
            user = current_user(request)
            if not user or not has_permission(user, "codification.manage"):
                raise HTTPException(status_code=404, detail="Code section not found")
        child_rows = _descendants_in_tree_order(conn, section_id, include_drafts=not is_public)

    draft_headers = {} if is_public else {"Cache-Control": "private, no-store"}
    safe_sec = _SAFE_FILENAME_RE.sub("_", str(row["section_number"] or "section")).strip("._") or "section"
    if row["object_key"]:
        resp = storage.get_object_or_404(document_bucket(), row["object_key"], detail="Stored PDF not found")
        try:
            data = storage.read_object_limited(resp, MAX_CODE_PDF_BYTES, detail="Stored PDF exceeds size limit")
        finally:
            resp.close()
            resp.release_conn()
        media_type, disp = safe_inline_media_type(data, "application/pdf")
        return Response(
            content=data,
            media_type=media_type,
            headers={
                "Content-Disposition": f'{disp}; filename="Section-{safe_sec}.pdf"',
                "X-Content-Type-Options": "nosniff",
                **draft_headers,
            },
        )

    src_url = (row["source_pdf_url"] or "").strip()
    if not (row["body"] or "").strip() and not child_rows and src_url.lower().startswith(("http://", "https://")):
        target_host = (urlparse(src_url).hostname or "").strip().lower()
        app_host = (urlparse(get_app_base_url(request, require_configured=True)).hostname or "").strip().lower()
        allowed_hosts = {
            h.strip().lower()
            for h in env_settings.codification_allowed_pdf_hosts.split(",")
            if h.strip()
        }
        if app_host:
            allowed_hosts.add(app_host)
        if target_host and target_host in allowed_hosts:
            return RedirectResponse(url=src_url, status_code=302)

    def render() -> bytes:
        parts = [
            f'<p class="meta">{esc(row["code_prefix"] or "")} {esc(row["chapter_title"] or "")}</p>',
            f"<h1>Section {esc(row['section_number'] or '')} — {esc(row['title'] or '')}</h1>",
        ]
        if row["ordinance_ref"] or row["effective_date"]:
            parts.append(f'<p class="meta">Ordinance: {esc(row["ordinance_ref"] or "—")} | Effective: {esc(row["effective_date"] or "—")}</p>')
        if (row["body"] or "").strip():
            parts.extend(_render_code_body_html(row["body"]))
        elif not child_rows:
            parts.append("<p>Full text available in the official City Code PDF.</p>")

        for c_num, c_title, c_body, c_ord, c_eff, c_depth in child_rows:
            htag = f"h{min(6, c_depth + 1)}"
            parts.append(f"<{htag}>Sec. {esc(c_num)} — {esc(c_title)}</{htag}>")
            if c_ord or c_eff:
                parts.append(f'<p class="meta"><em>Ordinance: {esc(c_ord or "—")} | Effective: {esc(c_eff or "—")}</em></p>')
            if (c_body or "").strip():
                parts.extend(_render_code_body_html(c_body))

        return render_pdf_ua(f"Section {row['section_number'] or ''} — {row['title'] or ''}", "".join(parts))

    content_hash = hashlib.sha256(json.dumps([row, child_rows], default=str).encode("utf-8")).hexdigest()
    tenant_slug = get_current_tenant_slug() or "default"
    pdf_bytes = render_gate.run(f"{tenant_slug}:section:{section_id}:{content_hash}", render, public=is_public)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="Section-{safe_sec}.pdf"',
            "X-Content-Type-Options": "nosniff",
            **draft_headers,
        },
    )


# ------------------------------------------------------------------ staff endpoints
@router.get("/admin")
def get_admin_code(q: str = "", _: dict = Depends(require_permission("codification.manage"))):
    with pool.connection() as conn:
        return {"chapters": _load_tree(conn, published_only=False, q=q)}


def add_chapter(body: ChapterIn, user: dict) -> dict:
    """Add a chapter to the City Code."""
    require_not_demo_mode("Creating code chapters")
    prefix = body.code_prefix.strip()
    title = body.title.strip()
    if not prefix or not title:
        raise HTTPException(status_code=400, detail="Code prefix and title are required")
    with pool.connection() as conn:
        try:
            row = returned_row(conn.execute(
                "INSERT INTO code_chapters (code_prefix, title, description, sort_order, is_published) "
                "VALUES (%s, %s, %s, %s, %s) "
                "RETURNING id, code_prefix, title, description, sort_order, is_published",
                (prefix, title, body.description.strip(), body.sort_order, body.is_published),
            ))
        except UniqueViolation:
            raise HTTPException(status_code=409, detail=f"Chapter prefix '{prefix}' already exists") from None
    record_audit(user["username"], "codification.chapter_created", "code_chapters", row["id"], f"Created chapter {row['code_prefix']}: {row['title']}")
    return {"id": row["id"], "code_prefix": row["code_prefix"], "title": row["title"], "description": row["description"], "sort_order": row["sort_order"], "is_published": bool(row["is_published"])}


@router.post("/chapters", status_code=201)
def create_chapter(body: ChapterIn, user: dict = Depends(require_permission("codification.manage"))):
    return add_chapter(body, user)


@router.patch("/chapters/{chapter_id}")
def update_chapter(chapter_id: int, body: ChapterPatch, user: dict = Depends(require_permission("codification.manage"))):
    require_not_demo_mode("Updating code chapters")
    with pool.connection() as conn:
        try:
            row = conn.execute(
                "UPDATE code_chapters SET "
                "code_prefix = COALESCE(%s, code_prefix), "
                "title = COALESCE(%s, title), "
                "description = COALESCE(%s, description), "
                "sort_order = COALESCE(%s, sort_order), "
                "is_published = COALESCE(%s, is_published) "
                "WHERE id = %s RETURNING id, code_prefix, title, description, sort_order, is_published",
                (
                    body.code_prefix.strip() if body.code_prefix is not None else None,
                    body.title.strip() if body.title is not None else None,
                    body.description.strip() if body.description is not None else None,
                    body.sort_order,
                    body.is_published,
                    chapter_id,
                ),
            ).fetchone()
        except UniqueViolation:
            raise HTTPException(status_code=409, detail="Chapter prefix already exists") from None
        if not row:
            raise HTTPException(status_code=404, detail="Chapter not found")
    record_audit(user["username"], "codification.chapter_updated", "code_chapters", row["id"], f"Updated chapter {row['code_prefix']}: {row['title']}")
    return {"id": row["id"], "code_prefix": row["code_prefix"], "title": row["title"], "description": row["description"], "sort_order": row["sort_order"], "is_published": bool(row["is_published"])}


def collect_section_image_keys(section_ids: list[int]) -> list[str]:
    """List inline image object keys stored under codification/images/{section_id}/."""
    if not section_ids:
        return []
    client = document_storage()
    bucket = document_bucket()
    out: list[str] = []
    for sid in section_ids:
        try:
            for obj in client.list_objects(bucket, prefix=tenant_object_key(f"codification/images/{sid}/"), recursive=True):
                key = getattr(obj, "object_name", "")
                if key:
                    out.append(key)
        except Exception:
            logger.warning("Failed listing codification images for section %s", sid, exc_info=True)
    return out


@router.delete("/chapters/{chapter_id}")
def delete_chapter(chapter_id: int, user: dict = Depends(require_permission("codification.manage"))):
    require_not_demo_mode("Deleting code chapters")
    with pool.connection() as conn, conn.transaction():
        chap = conn.execute(
            "SELECT id FROM code_chapters WHERE id = %s FOR UPDATE",
            (chapter_id,),
        ).fetchone()
        if not chap:
            raise HTTPException(status_code=404, detail="Chapter not found")
        sec_rows = conn.execute(
            "SELECT id, object_key FROM code_sections WHERE chapter_id = %s FOR UPDATE", (chapter_id,)
        ).fetchall()
        section_ids = [r["id"] for r in sec_rows]
        keys = [r["object_key"] for r in sec_rows if r["object_key"]]
        row = returned_row(conn.execute("DELETE FROM code_chapters WHERE id = %s RETURNING id, code_prefix, title", (chapter_id,)))
    keys.extend(collect_section_image_keys(section_ids))
    if keys:
        remove_storage_objects(keys)
    record_audit(user["username"], "codification.chapter_deleted", "code_chapters", chapter_id, f"Deleted chapter {row['code_prefix']}: {row['title']}")
    return {"deleted": True, "id": chapter_id}


def validate_parent_ref(conn: Conn, chapter_id: int, section_id: int | None, parent_id: int | None) -> None:
    if parent_id is None:
        return
    if section_id is not None and parent_id == section_id:
        raise HTTPException(status_code=400, detail="Section cannot be its own parent")
    seen: set[int] = set()
    cur_pid: int | None = parent_id
    while cur_pid is not None:
        if cur_pid in seen or (section_id is not None and cur_pid == section_id):
            raise HTTPException(status_code=400, detail="Parent assignment would create a hierarchy cycle")
        seen.add(cur_pid)
        prow = conn.execute(
            "SELECT chapter_id, parent_id FROM code_sections WHERE id = %s", (cur_pid,)
        ).fetchone()
        if not prow:
            raise HTTPException(status_code=404, detail="Parent section not found")
        if prow["chapter_id"] != chapter_id:
            raise HTTPException(status_code=400, detail="Parent section must belong to the same chapter")
        cur_pid = prow["parent_id"]


def add_section(body: SectionIn, user: dict, *, request: Request | None = None) -> dict:
    """Add a section to the City Code, and tell subscribers if residents can see it."""
    require_not_demo_mode("Creating code sections")
    sec_num = body.section_number.strip()
    title = body.title.strip()
    if not sec_num or not title:
        raise HTTPException(status_code=400, detail="Section number and title are required")
    clean_pdf_url = validate_optional_source_pdf_url(body.source_pdf_url)
    ntype = norm_node_type(body.node_type)
    with pool.connection() as conn, conn.transaction():
        validate_parent_ref(conn, body.chapter_id, None, body.parent_id)
        try:
            row = returned_row(conn.execute(
                "INSERT INTO code_sections "
                "(chapter_id, parent_id, node_type, section_number, article, title, summary, body, ordinance_ref, effective_date, source_pdf_url, sort_order, is_published) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id, updated_at",
                (
                    body.chapter_id, body.parent_id, ntype, sec_num, body.article.strip(), title, body.summary.strip(),
                    body.body.strip(), body.ordinance_ref.strip(), body.effective_date.strip(),
                    clean_pdf_url, body.sort_order, body.is_published,
                ),
            ))
        except UniqueViolation:
            raise HTTPException(status_code=409, detail=f"Section number '{sec_num}' already exists in this chapter") from None
        except ForeignKeyViolation:
            raise HTTPException(status_code=404, detail="Chapter not found") from None
        conn.execute(
            "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, new_body, edited_by) "
            "VALUES (%s, %s, %s, 'Section created', %s, %s)",
            (row["id"], body.ordinance_ref.strip(), body.effective_date.strip(), body.body.strip(), user["username"]),
        )
        now_visible = section_publicly_visible(conn, row["id"])
        if now_visible:
            notify_topic_subscribers(
                "codification",
                f"[DocketHall] City Code Added: § {sec_num} — {title}",
                f"Municipal Code Section {sec_num} ({title}) has been published.",
                link_path="/#codification",
                request=request,
                conn=conn,
            )
    record_audit(user["username"], "codification.section_created", "code_sections", row["id"], f"Created section {sec_num}: {title}")
    return {"id": row["id"], "section_number": sec_num, "title": title, "parent_id": body.parent_id, "node_type": ntype,
            "is_published": body.is_published, "updated_at": row["updated_at"].isoformat(),
            "warnings": _image_alt_warnings(body.body)}


@router.post("/sections", status_code=201)
def create_section(body: SectionIn, request: Request, user: dict = Depends(require_permission("codification.manage"))):
    return add_section(body, user, request=request)


_SECTION_COLS = (
    "id", "chapter_id", "parent_id", "node_type", "section_number", "article", "title", "summary", "body",
    "ordinance_ref", "effective_date", "source_pdf_url", "object_key", "sort_order", "is_published", "updated_at",
)
_SECTION_EDITABLE = frozenset(_SECTION_COLS) - {"id", "chapter_id", "object_key", "updated_at"}
_SECTION_TEXT_FIELDS = (
    "section_number", "article", "title", "summary", "body", "ordinance_ref", "effective_date",
)


def _select_section(conn: Conn, section_id: int, for_update: bool = False) -> dict | None:
    row = conn.execute(
        sql.SQL("SELECT {} FROM code_sections WHERE id = %s {}").format(
            sql.SQL(", ").join(map(sql.Identifier, _SECTION_COLS)),
            sql.SQL("FOR UPDATE" if for_update else ""),
        ),
        (section_id,),
    ).fetchone()
    return {column: row[column] for column in _SECTION_COLS} if row else None


def require_unchanged(stored_updated_at, expected: str | None) -> None:
    """Refuse (409) an edit based on an older copy of the section. ``expected`` is the updated_at the editor loaded."""
    if not expected:
        return
    try:
        if datetime.fromisoformat(expected) == stored_updated_at:
            return
    except ValueError:
        pass
    raise HTTPException(
        status_code=409,
        detail="Someone else changed this section after you opened it. Reload it to see their version, then make your changes again.",
    )


def apply_section_update(conn: Conn, section_id: int, changes: dict, user: dict) -> dict:  # noqa: C901
    """Apply a partial edit to a code section. Shared by the REST route and the AI assistant.

    ``changes`` holds only the fields being edited, plus optional ``change_summary`` and
    ``expected_updated_at``. Call it inside a transaction. A revision is written only when legal text
    changed or a summary was given, and an edit that changes nothing leaves the row untouched.
    Returns the section as the API presents it, with ``changed_fields`` and ``announce`` added; after
    the transaction commits, record the audit entry and pass the result to ``announce_section_update``.

    Raises HTTPException (400, 404, or 409 when ``expected_updated_at`` is stale) and lets psycopg's
    UniqueViolation through when the section number is taken.
    """
    if "parent_id" in changes:
        conn.execute(
            "SELECT id FROM code_chapters WHERE id = (SELECT chapter_id FROM code_sections WHERE id = %s) FOR UPDATE",
            (section_id,),
        )
    cur = _select_section(conn, section_id, for_update=True)
    if not cur:
        raise HTTPException(status_code=404, detail="Section not found")
    require_unchanged(cur["updated_at"], changes.get("expected_updated_at"))

    updates: dict = {}
    for key, val in changes.items():
        # A null means "not supplied" everywhere except parent_id, where it moves the section to the top level
        if key not in _SECTION_EDITABLE or (val is None and key != "parent_id"):
            continue
        if key == "node_type":
            val = norm_node_type(val)
        elif key == "source_pdf_url":
            val = validate_optional_source_pdf_url(val)
        elif isinstance(val, str):
            val = val.strip()
        if key in ("section_number", "title") and not val:
            raise HTTPException(status_code=400, detail="Section number and title are required")
        if val != cur[key]:
            updates[key] = val
    if "parent_id" in updates:
        validate_parent_ref(conn, cur["chapter_id"], section_id, updates["parent_id"])

    was_visible = section_publicly_visible(conn, section_id)
    new = cur
    if updates:
        conn.execute(
            sql.SQL("UPDATE code_sections SET {}, updated_at = now() WHERE id = %s").format(
                sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(k)) for k in updates)
            ),
            (*updates.values(), section_id),
        )
        new = _select_section(conn, section_id) or cur
    summary = str(changes.get("change_summary") or "").strip()
    text_changed = any(k in updates for k in _SECTION_TEXT_FIELDS)
    if text_changed or summary:
        conn.execute(
            "INSERT INTO code_revisions (section_id, ordinance_number, effective_date, change_summary, previous_body, new_body, edited_by) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (
                section_id, new["ordinance_ref"], new["effective_date"], summary or "Section updated",
                cur["body"], new["body"], user["username"],
            ),
        )
    now_visible = section_publicly_visible(conn, section_id)
    out = {k: new[k] for k in _SECTION_COLS if k != "object_key"}
    out.update(
        node_type=new["node_type"] or "section",
        article=new["article"] or "",
        has_uploaded_pdf=bool(new["object_key"]),
        updated_at=new["updated_at"].isoformat() if new["updated_at"] else None,
        changed_fields=sorted(updates),
        announce="" if not now_visible else "added" if not was_visible else "updated" if text_changed else "",
    )
    return out


def announce_section_update(section: dict, request: Request | None = None, *, conn: Conn | None = None) -> None:
    """Tell City Code subscribers about an edit residents can see. Call after the edit has committed."""
    if not section.get("announce"):
        return
    label = f"§ {section['section_number']} — {section['title']}"
    added = section["announce"] == "added"
    notify_topic_subscribers(
        "codification",
        f"[DocketHall] City Code {'Added' if added else 'Updated'}: {label}",
        f"Municipal Code Section {section['section_number']} ({section['title']}) "
        f"{'has been published' if added else 'was updated'}.",
        link_path="/#codification",
        request=request,
        conn=conn,
    )


def edit_section(section_id: int, body: SectionPatch, user: dict, *, request: Request | None = None) -> dict:
    """Save an edit to a code section, tell subscribers, and record it."""
    require_not_demo_mode("Updating code sections")
    changes = body.model_dump(include=body.model_fields_set)
    try:
        with pool.connection() as conn, conn.transaction():
            section = apply_section_update(conn, section_id, changes, user)
            announce_section_update(section, request, conn=conn)
    except UniqueViolation:
        raise HTTPException(status_code=409, detail="Section number already exists in this chapter") from None
    if section["changed_fields"]:
        record_audit(
            user["username"], "codification.section_updated", "code_sections", section_id,
            f"Updated section {section['section_number']}: {section['title']}",
        )
    result = {k: v for k, v in section.items() if k != "announce"}
    result["warnings"] = _image_alt_warnings(result.get("body"))
    return result


@router.patch("/sections/{section_id}")
def update_section(section_id: int, body: SectionPatch, request: Request, user: dict = Depends(require_permission("codification.manage"))):
    return edit_section(section_id, body, user, request=request)


@router.delete("/sections/{section_id}")
def delete_section(section_id: int, user: dict = Depends(require_permission("codification.manage"))):
    require_not_demo_mode("Deleting code sections")
    with pool.connection() as conn, conn.transaction():
        target = conn.execute(
            "SELECT chapter_id FROM code_sections WHERE id = %s FOR UPDATE",
            (section_id,),
        ).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="Section not found")
        conn.execute("SELECT id FROM code_chapters WHERE id = %s FOR UPDATE", (target[0],))
        sec_rows = conn.execute(
            "WITH RECURSIVE sub AS ("
            "  SELECT id, object_key FROM code_sections WHERE id = %s "
            "  UNION ALL "
            "  SELECT cs.id, cs.object_key FROM code_sections cs JOIN sub ON cs.parent_id = sub.id"
            ") SELECT id, object_key FROM sub",
            (section_id,),
        ).fetchall()
        section_ids = [r["id"] for r in sec_rows]
        keys = [r["object_key"] for r in sec_rows if r["object_key"]]
        row = returned_row(conn.execute("DELETE FROM code_sections WHERE id = %s RETURNING id, section_number, title", (section_id,)))
    keys.extend(collect_section_image_keys(section_ids))
    if keys:
        remove_storage_objects(keys)
    record_audit(user["username"], "codification.section_deleted", "code_sections", section_id, f"Deleted section {row['section_number']}: {row['title']}")
    return {"deleted": True, "id": section_id}


@router.post("/sections/{section_id}/images")
async def upload_section_image(
    section_id: int,
    file: UploadFile = File(...),
    user: dict = Depends(require_permission("codification.manage")),
):
    """Upload a PNG, JPEG, GIF, or WEBP image for embedding in a City Code section."""
    require_not_demo_mode("Uploading code section images")
    data = await file.read(10 * 1024 * 1024 + 1)
    if not data or len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image must be between 1 byte and 10 MB.")

    def _store_section_image() -> dict:
        with pool.connection() as conn:
            exists = conn.execute("SELECT 1 FROM code_sections WHERE id = %s", (section_id,)).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="Section not found")
        detected = detect_safe_image_type(data)
        if not detected:
            raise HTTPException(status_code=400, detail="Unsupported image format. Upload PNG, JPEG, GIF, or WEBP.")
        ext, mime = detected
        try:
            cleaned = strip_image_metadata(data, ext, strict=True)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        fname = f"{uuid.uuid4().hex[:12]}.{ext}"
        key = tenant_object_key(f"codification/images/{section_id}/{fname}")
        with staged_object(document_storage(), document_bucket(), key, io.BytesIO(cleaned), length=len(cleaned), content_type=mime):  # noqa: SIM117
            with pool.connection() as conn, conn.transaction():
                if not conn.execute("SELECT 1 FROM code_sections WHERE id = %s FOR SHARE", (section_id,)).fetchone():
                    raise HTTPException(status_code=404, detail="Section not found")
                record_audit(user["username"], "codification.section_image_uploaded", "code_sections", section_id, f"Uploaded image {fname} for section #{section_id}", conn=conn)
        return {
            "url": f"/api/codification/images/{section_id}/{fname}",
            "filename": fname,
            "content_type": mime,
        }

    return await run_in_threadpool(_store_section_image)


@router.get("/images/{section_id}/{filename}")
def serve_section_image(section_id: int, filename: str, request: Request):
    """Serve an uploaded City Code section image (public if section is published, or for managers)."""
    m = _SAFE_CODIF_IMAGE_RE.match(filename or "")
    if not m:
        raise HTTPException(status_code=404, detail="Image not found")
    ext = m.group(1)
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT s.is_published, c.is_published AS chapter_published "
            "FROM code_sections s JOIN code_chapters c ON c.id = s.chapter_id "
            "WHERE s.id = %s",
            (section_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Image not found")
        anc_pub = bool(row["is_published"] and row["chapter_published"]) and _section_ancestors_published(conn, section_id)
    is_public_visible = anc_pub and is_public_card_enabled("codification")
    if not is_public_visible:
        user = current_user(request)
        if not user or not has_permission(user, "codification.manage"):
            raise HTTPException(status_code=404, detail="Image not found")
    key = tenant_object_key(f"codification/images/{section_id}/{filename}")
    try:
        data = _read_storage_limited(document_storage().get_object(document_bucket(), key), _MAX_CODIF_IMAGE_BYTES)
    except Exception:
        logger.warning("Could not read a stored picture", exc_info=True)
        data = b""
    if not data:
        raise HTTPException(status_code=404, detail="Image not found")
    cache_hdr = "public, max-age=86400" if is_public_visible else "private, no-store"
    return Response(
        content=data,
        media_type=_CODIF_IMAGE_EXT_MIME.get(ext, "application/octet-stream"),
        headers={"Cache-Control": cache_hdr, "X-Content-Type-Options": "nosniff"},
    )
