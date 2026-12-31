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

"""PDFs of the City Code: the whole published code, and one section with everything under it."""
from __future__ import annotations

import hashlib
import io
import json
import logging
from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlparse

from fastapi import HTTPException, Request

from ...registry.file_use import remove_unused_files
from ...values.dates import in_words
from ...db import pool
from ...env import settings as env_settings
from ...messages.mail import get_app_base_url
from ...pdf import lists, typesetting, ua
from ...pdf.lists import typed_html
from ...processes.separate_process import page_counts
from ...pdf.ua import divider, esc, render_pdf_ua
from ...registry import is_public_card_enabled
from ...processes.render_limits import render_gate
from ...db.rows import Row
from ...site_settings.queries import load_city_title
from ...storage import CODE_PDF, document_bucket, document_storage, open_stored_file, staged_object, StoredFile
from ...tenancy import get_current_tenant_slug, resolve_tenant_base_url, tenant_object_key
from . import body_html, queries
from .body_html import PrintedSize, code_body_html
from .published import section_publicly_visible
from .tree import descendants_in_reading_order, load_tree
from ...text.words import counted

logger = logging.getLogger(__name__)

_MAX_LINKED_PDF_BYTES = 100 * 1024 * 1024
_FULL_CODE_FOLDER = "codification/full_code/"
# Where each city's PDF of the whole code is stored, and what it was made from.
_FULL_CODE_KEYS: dict[str, tuple[tuple[str, str, str], str]] = {}
# The code that draws the PDF: a stored copy is made again after an update of DocketHall that changes it.
_DRAWN_BY = hashlib.sha256(b"".join(
    Path(source).read_bytes() for source in (__file__, body_html.__file__, lists.__file__, typesetting.__file__, ua.__file__)
)).hexdigest()


# ------------------------------------------------------------------ the whole code


def _attached_pdf_html(section_id: int, label: str, count: int | None, base_url: str) -> str:
    """A section whose text exists only as a PDF gets a link: merging it would strip the book's tags."""
    kind = "PDF" if count is None else f"PDF, {counted(count, 'page')}"
    path = f"/api/codification/sections/{section_id}/pdf"
    intro = f"<p>The full text of this section is a separate file ({kind}).</p>"
    if not base_url:
        return f'{intro}<p class="meta">File address on the city website: {esc(path)}</p>'
    url = esc(base_url + path)
    return f'{intro}<p><a href="{url}">Open {esc(label)} ({kind})</a></p><p class="meta">{url}</p>'


def _keys_shown_as_links(nodes: list[dict], sec_keys: dict[int, str]) -> Iterator[str]:
    """The stored PDFs of sections that have no text of their own, in reading order."""
    for sec in nodes:
        key = sec_keys.get(sec["id"], "")
        if key and not (sec.get("body") or "").strip():
            yield key
        yield from _keys_shown_as_links(sec.get("children") or [], sec_keys)


def _linked_page_counts(
    chapters: list[dict], sec_keys: dict[int, str], read_pdf: Callable[[str], bytes | None]
) -> dict[str, int | None]:
    """The number of pages in each PDF the book links to, by its storage key."""
    counted: list[str] = []

    def pdfs() -> Iterator[bytes]:
        for ch in chapters:
            for key in _keys_shown_as_links(ch.get("sections") or [], sec_keys):
                if data := read_pdf(key):
                    counted.append(key)
                    yield data

    counts = page_counts(pdfs())
    return dict(zip(counted, counts, strict=True))


def _adopted_html(ordinance: object, effective: date | str | None) -> str:
    """The ordinance and the day it took effect, leaving out whichever is not recorded."""
    said = [f"{label}: {esc(value)}" for label, value in (("Ordinance", ordinance), ("Effective", in_words(effective))) if value]
    return f'<p class="meta"><em>{divider().join(said)}</em></p>'


def _append_pdf_toc_and_html(
    nodes: list[dict],
    depth: int,
    toc_parts: list[str],
    body_parts: list[str],
    sec_keys: dict[int, str],
    base_url: str,
    linked_pages: dict[str, int | None],
    size: PrintedSize,
) -> None:
    htag = f"h{min(6, depth + 2)}"
    toc_parts.append("<ul>")
    for sec in nodes:
        label_prefix = "Article" if sec.get("node_type") == "article" else "Sec."
        label = f"{label_prefix} {sec['section_number']} — {sec['title']}"
        toc_parts.append(f'<li><a href="#sec-{sec["id"]}">{esc(label)}</a><span class="toc-page" data-to="#sec-{sec["id"]}"></span>')
        if sec.get("article") and depth == 0:
            body_parts.append(f'<p class="meta"><em>{esc(sec["article"])}</em></p>')
        body_parts.append(f'<{htag} id="sec-{sec["id"]}">{esc(label)}</{htag}>')
        if sec.get("ordinance_ref") or sec.get("effective_date"):
            body_parts.append(
                _adopted_html(sec.get("ordinance_ref"), sec.get("effective_date"))
            )
        if sec.get("summary"):
            body_parts.append(typed_html(sec["summary"], label="Summary"))
        body_txt = (sec.get("body") or "").strip()
        obj_key = sec_keys.get(sec["id"], "")
        has_children = bool(sec.get("children"))
        size.where = label
        if body_txt:
            body_parts.extend(code_body_html(body_txt, size))
        elif obj_key:
            body_parts.append(_attached_pdf_html(sec["id"], label, linked_pages.get(obj_key), base_url))
        elif not has_children:
            body_parts.append("<p><em>No body text recorded.</em></p>")

        if has_children:
            _append_pdf_toc_and_html(
                sec["children"], depth + 1, toc_parts, body_parts, sec_keys, base_url, linked_pages, size
            )
        toc_parts.append("</li>")
    toc_parts.append("</ul>")


def _book_title(city_title: str) -> str:
    return f"{city_title} — Municipal City Code" if city_title else "Municipal City Code"


def build_full_code_pdf(
    city_title: str,
    chapters: list[dict],
    sec_keys: dict[int, str],
    base_url: str,
    read_pdf: Callable[[str], bytes | None],
) -> bytes:
    """Render the published code as one tagged PDF with a linked contents list."""
    heading_title = _book_title(city_title)
    toc_parts: list[str] = [f"<h1>{esc(heading_title)}</h1>", "<h2>Table of Contents</h2>"]
    body_parts: list[str] = []
    size = PrintedSize()
    linked_pages = _linked_page_counts(chapters, sec_keys, read_pdf)

    if not chapters:
        toc_parts.append("<p>No published code chapters are currently available.</p>")
    else:
        toc_parts.append('<ul class="toc">')
        for ch in chapters:
            label = f"{ch['code_prefix']} — {ch['title']}"
            toc_parts.append(f'<li><a href="#ch-{ch["id"]}">{esc(label)}</a><span class="toc-page" data-to="#ch-{ch["id"]}"></span>')
            body_parts.append(f'<section class="page-break"><h1 id="ch-{ch["id"]}">{esc(label)}</h1>')
            if ch.get("description"):
                body_parts.append(typed_html(ch["description"]))
            if ch.get("sections"):
                _append_pdf_toc_and_html(
                    ch["sections"], 0, toc_parts, body_parts, sec_keys, base_url, linked_pages, size
                )
            else:
                body_parts.append("<p><em>No published sections.</em></p>")
            body_parts.append("</section>")
            toc_parts.append("</li>")
        toc_parts.append("</ul>")
    if size.left_out:  # said before the contents, so that nobody takes the book for the whole code
        website = f" at {esc(base_url)}" if base_url else ""
        toc_parts.insert(1, (
            "<p><strong>This PDF does not hold the whole City Code. Some tables are too large to print, in "
            f"{esc('; '.join(size.left_out))}.</strong> Read them on the city website{website}.</p>"
        ))

    return render_pdf_ua(
        heading_title,
        "".join(toc_parts) + "".join(body_parts),
        extra_css='.toc, .toc ul { list-style-type: none; } .toc li { margin-bottom: 4pt; } .toc-page::after { content: " (page " target-counter(attr(data-to url), page) ")"; }',
    )


def _reader_of_stored_pdfs(remaining: int) -> Callable[[str], bytes | None]:
    """Reads stored PDFs, up to this many bytes in all."""
    def read(obj_key: str) -> bytes | None:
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

    return read


def _open_full_code(key: str) -> StoredFile | None:
    try:
        return open_stored_file(key)
    except HTTPException:
        return None  # Not made yet.
    except Exception:
        logger.warning("Could not read the stored City Code PDF; making it again", exc_info=True)
        return None


def _store_full_code(key: str, made: bytes) -> None:
    """Keep the PDF in place of the city's earlier ones."""
    client, bucket = document_storage(), document_bucket()
    try:
        with staged_object(client, bucket, key, io.BytesIO(made), length=len(made), content_type="application/pdf"):
            pass
        stored = [obj.object_name for obj in client.list_objects(bucket, prefix=_FULL_CODE_FOLDER)]
    except Exception:
        logger.warning("Could not store the City Code PDF", exc_info=True)
        return
    remove_unused_files([name for name in stored if name != key])


def full_code_pdf() -> tuple[str, StoredFile | bytes]:
    """All published chapters and sections as one PDF, with its title. It is stored until something in it changes."""
    city = get_current_tenant_slug()
    base_url = resolve_tenant_base_url()
    with pool.connection() as conn:
        city_title = load_city_title(conn)
        # Read before the text: if the code changes in between, the next request looks again.
        made_from = (queries.code_version(conn), city_title, base_url)
    title = _book_title(city_title)
    known = _FULL_CODE_KEYS.get(city)
    if known and known[0] == made_from and (stored := _open_full_code(known[1])):
        return title, stored

    with pool.connection() as conn:
        chapters = load_tree(conn, published_only=True)
        sec_keys = queries.stored_pdf_keys(conn)
    fingerprint = hashlib.sha256(
        json.dumps(
            [_DRAWN_BY, city_title, chapters, sorted(sec_keys.items()), base_url], sort_keys=True, default=str,
        ).encode("utf-8")
    ).hexdigest()
    # The storage screen counts the file as in use while its first chapter exists.
    key = tenant_object_key(f"{_FULL_CODE_FOLDER}{chapters[0]['id'] if chapters else 0}_{fingerprint}.pdf")

    def build_and_store() -> bytes:
        made = build_full_code_pdf(city_title, chapters, sec_keys, base_url, _reader_of_stored_pdfs(_MAX_LINKED_PDF_BYTES))
        _store_full_code(key, made)
        return made

    stored = _open_full_code(key)
    if stored is None:
        made = render_gate.run(f"{city}:full_code:{fingerprint}", build_and_store, public=True)
        # Sent from storage, so that a slow reader does not keep it in memory.
        stored = _open_full_code(key)
        if stored is None:
            return title, made
    _FULL_CODE_KEYS[city] = (made_from, key)
    return title, stored


# ------------------------------------------------------------------ one section


class SectionText(NamedTuple):
    section_id: int
    row: Row
    below: list[tuple]
    is_public: bool
    files: dict[int, str]  # stored PDFs, by section
    base_url: str


def find_section(section_id: int, may_see_drafts: Callable[[], bool]) -> SectionText:
    """The section and what is under it. Drafts are found, and included, only for those who may see them."""
    with pool.connection() as conn:
        row = queries.section_with_chapter(conn, section_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Code section not found")
        is_public = is_public_card_enabled("codification") and section_publicly_visible(conn, section_id)
        if not is_public and not may_see_drafts():
            raise HTTPException(status_code=404, detail="Code section not found")
        below = descendants_in_reading_order(conn, section_id, include_drafts=not is_public)
        files = queries.stored_pdf_keys(conn) if below else {}
    files = {sec[-1]: files[sec[-1]] for sec in below if sec[-1] in files}
    return SectionText(section_id, row, below, is_public, files, resolve_tenant_base_url())


def open_uploaded_pdf(object_key: str) -> StoredFile:
    return open_stored_file(
        object_key, CODE_PDF.max_bytes, missing="Stored PDF not found", too_large="Stored PDF exceeds size limit"
    )


def trusted_link(section: SectionText, request: Request) -> str | None:
    """Where the text is, when the section only links to a PDF on a site the city trusts."""
    url = (section.row["source_pdf_url"] or "").strip()
    if (section.row["body"] or "").strip() or section.below or not url.lower().startswith(("http://", "https://")):
        return None
    target_host = (urlparse(url).hostname or "").strip().lower()
    app_host = (urlparse(get_app_base_url(request)).hostname or "").strip().lower()
    allowed_hosts = {h.strip().lower() for h in env_settings.codification_allowed_pdf_hosts.split(",") if h.strip()}
    if app_host:
        allowed_hosts.add(app_host)
    return url if target_host and target_host in allowed_hosts else None


def _build_section_pdf(section: SectionText) -> bytes:
    row = section.row
    size = PrintedSize()
    # A subsection with no text of its own is there only as a PDF, which is linked.
    files = {sec_id: section.files[sec_id] for *_, body, _o, _e, _d, sec_id in section.below
             if sec_id in section.files and not (body or "").strip()}
    read_pdf = _reader_of_stored_pdfs(_MAX_LINKED_PDF_BYTES)
    pages = _linked_page_counts(
        [{"sections": [{"id": sec_id} for sec_id in files]}], files, read_pdf
    )
    parts = [
        f'<p class="meta">{esc(row["code_prefix"] or "")} {esc(row["chapter_title"] or "")}</p>',
        f"<h1>Section {esc(row['section_number'] or '')} — {esc(row['title'] or '')}</h1>",
    ]
    if row["ordinance_ref"] or row["effective_date"]:
        parts.append(_adopted_html(row["ordinance_ref"], row["effective_date"]))
    if (row["body"] or "").strip():
        parts.extend(code_body_html(row["body"], size))
    elif not section.below:
        parts.append("<p><em>No body text recorded.</em></p>")

    for c_num, c_title, c_body, c_ord, c_eff, c_depth, c_id in section.below:
        htag = f"h{min(6, c_depth + 1)}"
        parts.append(f"<{htag}>Sec. {esc(c_num)} — {esc(c_title)}</{htag}>")
        if c_ord or c_eff:
            parts.append(_adopted_html(c_ord, c_eff))
        if (c_body or "").strip():
            parts.extend(code_body_html(c_body, size))
        elif c_id in files:
            parts.append(_attached_pdf_html(c_id, f"Sec. {c_num} — {c_title}", pages.get(files[c_id]), section.base_url))

    return render_pdf_ua(f"Section {row['section_number'] or ''} — {row['title'] or ''}", "".join(parts))


def section_pdf(section: SectionText) -> bytes:
    """The section and what is under it, made into a PDF."""
    made_from = [section.row, section.below, sorted(section.files.items()), section.base_url]
    content_hash = hashlib.sha256(json.dumps(made_from, default=str).encode("utf-8")).hexdigest()
    tenant_slug = get_current_tenant_slug()
    return render_gate.run(
        f"{tenant_slug}:section:{section.section_id}:{content_hash}",
        lambda: _build_section_pdf(section),
        public=section.is_public,
    )
