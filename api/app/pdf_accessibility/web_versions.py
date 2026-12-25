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

"""What a web version must be before it is published, and what its conversion left to check."""
from __future__ import annotations

import hashlib
from html.parser import HTMLParser
import re
from typing import Any

from fastapi import HTTPException
from psycopg.types.json import Jsonb

from ..db import pool
from ..rows import Conn, Row
from ..untrusted_text import storable_text
from .safe_html import conversion_fingerprint, html_to_plain_text

# A language tag such as en, es or zh-Hant. A screen reader ignores a name such as "English".
LANGUAGE_RE = re.compile(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{1,8})*")
# What the conversion writes where it could not carry something over, which a person has to replace
_UNFINISHED_TEXT = ("Image not copied: no description", "The text on this page could not be read.")
# The page has its own h1 and main, and a link or heading with nothing in it has no name
_EMPTY_ELEMENT_RE = re.compile(r"<(a|h[1-6])(?: [^<>]*)?>\s*</\1>", re.I)
_OWN_TAG_RE = re.compile(r"<(/?)(h1|main)(?=[\s>])", re.I)
# A table's tag and, when its caption has words in it, the start of that caption
_TABLE_RE = re.compile(r"<(/?)table(?=[\s>])[^<>]*>(\s*<caption(?=(?:\s[^<>]*)?>\s*[^<\s]))?", re.I)


def remember_conversion(source_type: str, source_id: int, result: dict[str, Any]) -> None:
    """Keep what the conversion produced, so that approving it unread can be refused (web_version_routes.py)."""
    made = conversion_fingerprint(result["html"])
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO pdf_conversions (source_type, source_id, html_sha256, source_sha256, used_ocr, warnings) "
            "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (source_type, source_id, html_sha256) DO UPDATE SET "
            "source_sha256 = EXCLUDED.source_sha256, used_ocr = EXCLUDED.used_ocr, warnings = EXCLUDED.warnings, created_at = now()",
            (source_type, source_id, made, result["source_sha256"], result["used_ocr"], Jsonb(result["warnings"])),
        )


_MAX_UNSURE_WORDS_PER_PAGE = 40


def unsure_word_warnings(unsure: dict[int, list[str]]) -> list[str]:
    """Every word that OCR may have misread, page by page. The general OCR warning names only the first few."""
    lines = []
    for page, words in sorted(unsure.items()):
        named = list(dict.fromkeys(storable_text(w) for w in words))
        more = f" and {len(named) - _MAX_UNSURE_WORDS_PER_PAGE} more" if len(named) > _MAX_UNSURE_WORDS_PER_PAGE else ""
        lines.append(f"Page {page}: check these words against the PDF: {', '.join(named[:_MAX_UNSURE_WORDS_PER_PAGE])}{more}.")
    return lines


def is_unedited_conversion(conn: Conn, source_type: str, source_id: int, html_content: str) -> bool:
    """Whether this reads the same as what the automatic conversion produced."""
    # The first hash is what conversions recorded before they kept a fingerprint of the content
    hashes = [hashlib.sha256(html_content.encode("utf-8")).hexdigest(), conversion_fingerprint(html_content)]
    return conn.execute(
        "SELECT 1 FROM pdf_conversions WHERE source_type = %s AND source_id = %s AND html_sha256 = ANY(%s)",
        (source_type, source_id, hashes),
    ).fetchone() is not None


def require_edited(conn: Conn, companion: Row, source_type: str, source_id: int) -> None:
    if is_unedited_conversion(conn, source_type, source_id, companion["html_content"]):
        raise HTTPException(
            status_code=400,
            detail=(
                "This web version reads the same as what the automatic conversion produced. "
                "Compare it with the PDF, correct it and save it before you approve it."
            ),
        )
    require_finished(companion)


def require_finished(companion: Row) -> None:
    if not companion["title"].strip():
        raise HTTPException(status_code=400, detail="The web version has no title. Save it with a title before you approve it.")
    text = html_to_plain_text(companion["html_content"])
    left = [phrase for phrase in _UNFINISHED_TEXT if phrase in text]
    if left:
        raise HTTPException(
            status_code=400,
            detail=(
                f'The web version still says "{left[0].rstrip(".")}". '
                "Replace that with what the PDF shows, or remove it if it is only decoration, and save it."
            ),
        )


class TableHeaderCheck(HTMLParser):
    """Finds data tables (2 rows by 2 columns or more) with no header cell."""

    def __init__(self) -> None:
        super().__init__()
        self.tables: list[dict[str, Any]] = []
        self.missing = 0
        self._in_header = False

    def handle_starttag(self, tag, attrs):
        if tag == "img" and self._in_header and dict(attrs).get("alt"):
            self.tables[-1]["th"] = True
        if tag == "table":
            self.tables.append({"rows": [], "th": False})
        elif self.tables and tag == "tr":
            self.tables[-1]["rows"].append(0)
        elif self.tables and tag in ("td", "th") and self.tables[-1]["rows"]:
            self.tables[-1]["rows"][-1] += 1
            self._in_header = tag == "th"

    def handle_data(self, data):
        if self._in_header and data.strip():
            self.tables[-1]["th"] = True  # an empty header cell names nothing

    def handle_endtag(self, tag):
        if tag in ("th", "tr", "table"):
            self._in_header = False
        if tag == "table" and self.tables:
            table = self.tables.pop()
            if not table["th"] and len(table["rows"]) >= 2 and max(table["rows"]) >= 2:
                self.missing += 1


def own_headings_and_links(body: str) -> str:
    body = _EMPTY_ELEMENT_RE.sub("", body)
    return _OWN_TAG_RE.sub(lambda m: f"<{m.group(1)}{'h2' if m.group(2).lower() == 'h1' else 'div'}", body)


def scrollable_tables(body: str) -> str:
    """A wide table scrolls by itself, with the keyboard too, so that the page fits a narrow screen."""
    depth = count = 0

    def wrap(tag: re.Match[str]) -> str:
        nonlocal depth, count
        if tag.group(1):
            depth -= 1
            return tag.group(0) if depth else f"{tag.group(0)}</div>"
        depth += 1
        if depth > 1:
            return tag.group(0)
        count += 1
        # The box takes the keyboard's focus, so it needs a name: the table's caption, or else its number
        name, caption_id = f'aria-label="Table {count}"', ""
        if tag.group(2):
            name, caption_id = f'aria-labelledby="table-name-{count}"', f' id="table-name-{count}"'
        return f'<div class="table-scroll" role="region" {name} tabindex="0">{tag.group(0)}{caption_id}'

    return _TABLE_RE.sub(wrap, body)
