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

"""The page on which a resident reads a web version."""
from __future__ import annotations

from functools import lru_cache
import html
import re
from typing import Any

from fastapi.responses import HTMLResponse

from ..values.dates import shown_date
from .br_paragraphs import rewrite_paragraphs
from .safe_html import TAG_STRIP_RE, sanitize_accessible_html
from .web_versions import own_headings_and_links, scrollable_tables
from ..text.words import counted

_OUTER_ARTICLE_RE = re.compile(r"^\s*<article[^>]*>(.*)</article>\s*$", re.I | re.S)
_LEADING_H1_RE = re.compile(r"^\s*<h1[^>]*>(.*?)</h1>\s*", re.I | re.S)


def _norm_text(raw: str) -> str:
    return " ".join(html.unescape(TAG_STRIP_RE.sub(" ", raw or "")).split()).lower()


@lru_cache(maxsize=16)
def _clean_companion_body_html(raw_body: str, page_title: str) -> str:
    body = sanitize_accessible_html(raw_body)
    m_art = _OUTER_ARTICLE_RE.match(body)
    if m_art:
        body = m_art.group(1).strip()
    m_h1 = _LEADING_H1_RE.match(body)
    if m_h1 and _norm_text(m_h1.group(1)) == _norm_text(page_title):
        body = body[m_h1.end():].strip()
    return scrollable_tables(rewrite_paragraphs(own_headings_and_links(body)))


def _render_companion_html_page(payload: dict[str, Any]) -> str:
    lang = html.escape(str(payload.get("language") or "en-US"), quote=True)
    raw_title = str(payload.get("title") or "Web version")
    title = html.escape(raw_title)
    safe_body = _clean_companion_body_html(str(payload.get("html_content") or ""), raw_title)
    pages = int(payload.get("source_page_count") or 0)
    meta_parts = []
    if pages:
        meta_parts.append(counted(pages, 'page'))
    if payload.get("used_ocr"):
        meta_parts.append("Text recognized from a scan")
    if payload.get("reviewed_at"):
        meta_parts.append(f"Reviewed {html.escape(shown_date(str(payload.get('reviewed_date') or payload['reviewed_at'])))}")
    meta_line = " &middot; ".join(meta_parts) or "Accessible copy of a document"
    web_only = payload.get("publication") == "web_only"
    kind = "Web page" if web_only else "Web version"
    archived_banner = ""
    if payload.get("is_archived_exempt"):
        label = html.escape(str(payload.get("archived_label") or "Archived reference document"))
        archived_banner = f'<p class="banner" role="note" lang="en"><strong>{label}</strong></p>'
    return (
        f'<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{title}</title>'
        '<style>'
        'body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;line-height:1.6;color:#0f172a;background:#f1f5f9;margin:0;padding:1.5rem 1rem;overflow-wrap:anywhere;}'
        'main{max-width:74ch;margin:0 auto;background:#fff;border:1px solid #cbd5e1;border-radius:10px;padding:1.75rem clamp(.75rem,5vw,2rem);box-shadow:0 1px 3px rgba(15,23,42,.06);}'
        '.skip{position:absolute;left:-9999px;}.skip:focus{position:static;display:inline-block;margin-bottom:.75rem;}'
        '.meta{color:#475569;font-size:.88rem;margin:.25rem 0 1.25rem;padding-bottom:.85rem;border-bottom:2px solid #e2e8f0;}'
        '.banner{background:#fffbeb;border-left:4px solid #d97706;padding:.6rem .85rem;border-radius:6px;margin:0 0 1rem;}'
        'section{margin:1rem 0;padding:1rem 1.25rem;border:1px solid #e2e8f0;border-radius:8px;background:#ffffff;}'
        'section>h2:first-child,section>h3:first-child{margin-top:0;font-size:1.05rem;color:#334155;border-bottom:1px solid #e2e8f0;padding-bottom:.35rem;margin-bottom:.75rem;}'
        '.table-scroll{overflow-x:auto;}pre{white-space:pre-wrap;}'
        'p{margin:.65rem 0;}'
        'ul,ol{margin:.5rem 0 .85rem 1.35rem;padding:0;}'
        'li{margin:.25rem 0;}'
        'ul ul{margin:.25rem 0 .35rem 1.25rem;}'
        'table{border-collapse:collapse;width:100%;margin:1rem 0;overflow-wrap:normal;}th,td{border:1px solid #cbd5e1;padding:.45rem .6rem;text-align:left;vertical-align:top;}'
        'th{background:#f1f5f9;}'
        'img{max-width:100%;height:auto;}figure{margin:1rem 0;}'
        'h1{margin:0;font-size:1.55rem;line-height:1.25;}h2{margin-top:1.35rem;}h3{margin-top:1.1rem;}'
        '@media print{body{background:#fff;padding:0;}main{border:0;box-shadow:none;padding:0;}}'
        '</style></head><body>'
        '<a class="skip" href="#companion-content" lang="en">Skip to main content</a>'
        f'<main id="companion-content"><h1>{title}</h1>'
        f'<p class="meta" lang="en">{kind} &middot; {meta_line}</p>'
        f'{archived_banner}'
        f'<article>{safe_body}</article></main></body></html>'
    )


_PUBLIC_PAGE_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
}


def _plain_public_page(title: str, body_html: str, language: str = "en-US") -> HTMLResponse:
    """A small self-contained page. ``body_html`` must already be escaped."""
    safe_title = html.escape(title)
    return HTMLResponse(
        content=(
            f'<!DOCTYPE html><html lang="{html.escape(language or "en-US", quote=True)}"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{safe_title}</title>"
            "<style>body{font-family:system-ui,sans-serif;line-height:1.6;color:#0f172a;background:#fff;margin:0;padding:1.5rem 1rem;}"
            "main{max-width:74ch;margin:0 auto;overflow-wrap:anywhere;}</style></head>"
            f"<body><main><h1>{safe_title}</h1>{body_html}</main></body></html>"
        ),
        headers=_PUBLIC_PAGE_HEADERS,
    )
