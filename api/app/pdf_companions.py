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

"""Persistence and human-review workflow for Accessible HTML Companions alongside PDFs."""
from __future__ import annotations

import html
from html.parser import HTMLParser
import logging
import re
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from .audit import record_audit
from .auth import require_not_demo_mode, require_permission
from .db import pool

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/pdf", tags=["pdf"])

_VALID_SOURCE_TYPES = (
    "agenda_document",
    "agenda_packet",
    "agenda_minutes",
    "notice",
    "codification",
    "record",
)
_VALID_METHODS = ("ocr_deterministic", "ai_draft", "manual")
_MAX_HTML_BYTES = 2 * 1024 * 1024  # 2 MiB per companion

COMPANIONS_SCHEMA = """
CREATE TABLE IF NOT EXISTS accessible_html_companions (
    id                  BIGSERIAL PRIMARY KEY,
    source_type         TEXT NOT NULL CHECK (source_type IN ('agenda_document', 'agenda_packet', 'agenda_minutes', 'notice', 'codification', 'record')),
    source_id           BIGINT NOT NULL,
    source_object_key   TEXT NOT NULL DEFAULT '',
    source_sha256       TEXT NOT NULL DEFAULT '',
    source_page_count   INTEGER NOT NULL DEFAULT 0,
    title               TEXT NOT NULL DEFAULT '',
    language            TEXT NOT NULL DEFAULT 'en-US',
    html_content        TEXT NOT NULL,
    plain_text          TEXT NOT NULL DEFAULT '',
    generation_method   TEXT NOT NULL DEFAULT 'ocr_deterministic'
                        CHECK (generation_method IN ('ocr_deterministic', 'ai_draft', 'manual')),
    used_ocr            BOOLEAN NOT NULL DEFAULT FALSE,
    ai_model            TEXT NOT NULL DEFAULT '',
    review_notes        JSONB NOT NULL DEFAULT '[]'::jsonb,
    status              TEXT NOT NULL DEFAULT 'draft'
                        CHECK (status IN ('draft', 'approved', 'stale', 'archived')),
    reviewed_by         TEXT NOT NULL DEFAULT '',
    reviewed_at         TIMESTAMPTZ,
    published_at        TIMESTAMPTZ,
    created_by          TEXT NOT NULL DEFAULT '',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (source_type, source_id)
);
CREATE INDEX IF NOT EXISTS idx_a11y_companions_status
    ON accessible_html_companions (status, source_type);
CREATE INDEX IF NOT EXISTS idx_a11y_companions_source_sha
    ON accessible_html_companions (source_sha256)
    WHERE source_sha256 <> '';
"""


def bootstrap() -> None:
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(424310)")
        conn.execute(COMPANIONS_SCHEMA)


_ALLOWED_A11Y_TAGS = frozenset({
    "article", "section", "header", "footer", "main", "nav", "aside",
    "h1", "h2", "h3", "h4", "h5", "h6",
    "p", "br", "hr", "ul", "ol", "li", "dl", "dt", "dd",
    "table", "caption", "thead", "tbody", "tfoot", "tr", "th", "td",
    "strong", "b", "em", "i", "u", "small", "blockquote", "pre", "code",
    "figure", "figcaption", "a", "span", "div",
})
_VOID_A11Y_TAGS = frozenset({"br", "hr"})
_DROP_CONTENT_TAGS = frozenset({"script", "style", "iframe", "object", "embed", "svg", "math"})
_ALLOWED_A11Y_ATTRS = frozenset({"scope", "colspan", "rowspan", "aria-label", "lang", "class", "href"})
_TAG_STRIP_RE = re.compile(r"<[^>]+>")


class _SemanticHtmlSanitizer(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._out: list[str] = []
        self._skip_depth = 0
        self._open_stack: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = (tag or "").lower()
        if t in _DROP_CONTENT_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth or t not in _ALLOWED_A11Y_TAGS:
            return
        clean_attrs: list[str] = []
        for k, v in attrs:
            ak = (k or "").lower()
            if ak not in _ALLOWED_A11Y_ATTRS or v is None:
                continue
            val = v.strip()
            if ak == "href":
                low = val.lower()
                if not (low.startswith("http://") or low.startswith("https://") or low.startswith("mailto:") or low.startswith("#")):
                    continue
            elif ak == "scope" and val.lower() not in ("col", "row", "colgroup", "rowgroup"):
                continue
            elif ak in ("colspan", "rowspan") and not val.isdigit():
                continue
            clean_attrs.append(f' {ak}="{html.escape(val, quote=True)}"')
        if t in _VOID_A11Y_TAGS:
            self._out.append(f"<{t}{''.join(clean_attrs)} />")
        else:
            self._out.append(f"<{t}{''.join(clean_attrs)}>")
            self._open_stack.append(t)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if (tag or "").lower() in _DROP_CONTENT_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_endtag(self, tag: str) -> None:
        t = (tag or "").lower()
        if t in _DROP_CONTENT_TAGS:
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if self._skip_depth or t not in _ALLOWED_A11Y_TAGS or t in _VOID_A11Y_TAGS:
            return
        if t in self._open_stack:
            while self._open_stack:
                top = self._open_stack.pop()
                self._out.append(f"</{top}>")
                if top == t:
                    break

    def handle_data(self, data: str) -> None:
        if not self._skip_depth and data:
            self._out.append(html.escape(data))

    def get_html(self) -> str:
        while self._open_stack:
            self._out.append(f"</{self._open_stack.pop()}>")
        return "".join(self._out).strip()


def sanitize_accessible_html(raw_html: str) -> str:
    """Strip unsafe tags, attributes, and URLs from semantic companion HTML."""
    s = _SemanticHtmlSanitizer()
    s.feed(raw_html or "")
    s.close()
    return s.get_html()


def html_to_plain_text(safe_html: str) -> str:
    txt = _TAG_STRIP_RE.sub(" ", safe_html or "")
    return " ".join(html.unescape(txt).split())


def mark_companion_stale_if_changed(conn, source_type: str, source_id: int, new_sha256: str) -> bool:
    """Mark an approved/draft companion stale when its source PDF content changes."""
    if not new_sha256 or source_type not in _VALID_SOURCE_TYPES:
        return False
    cur = conn.execute(
        "UPDATE accessible_html_companions "
        "SET status = 'stale', updated_at = now() "
        "WHERE source_type = %s AND source_id = %s "
        "AND source_sha256 <> '' AND source_sha256 <> %s "
        "AND status IN ('approved', 'draft') "
        "RETURNING id",
        (source_type, source_id, new_sha256),
    ).fetchone()
    return cur is not None


def _validate_source_type(source_type: str) -> str:
    st = (source_type or "").strip().lower()
    if st not in _VALID_SOURCE_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported PDF source type")
    return st


def _row_to_companion(row: tuple) -> dict[str, Any]:
    return {
        "id": row[0],
        "source_type": row[1],
        "source_id": row[2],
        "source_object_key": row[3],
        "source_sha256": row[4],
        "source_page_count": row[5],
        "title": row[6],
        "language": row[7],
        "html_content": row[8],
        "plain_text": row[9],
        "generation_method": row[10],
        "used_ocr": bool(row[11]),
        "ai_model": row[12],
        "review_notes": list(row[13]) if isinstance(row[13], list) else [],
        "status": row[14],
        "reviewed_by": row[15],
        "reviewed_at": row[16].isoformat() if row[16] else None,
        "published_at": row[17].isoformat() if row[17] else None,
        "created_by": row[18],
        "created_at": row[19].isoformat() if row[19] else None,
        "updated_at": row[20].isoformat() if row[20] else None,
    }


_COMPANION_COLS = (
    "id, source_type, source_id, source_object_key, source_sha256, source_page_count, "
    "title, language, html_content, plain_text, generation_method, used_ocr, ai_model, "
    "review_notes, status, reviewed_by, reviewed_at, published_at, created_by, created_at, updated_at"
)


class CompanionUpsertIn(BaseModel):
    title: str = Field("", max_length=240)
    language: str = Field("en-US", max_length=24)
    html_content: str = Field(..., min_length=1, max_length=_MAX_HTML_BYTES)
    source_object_key: str = Field("", max_length=500)
    source_sha256: str = Field("", max_length=128)
    source_page_count: int = Field(0, ge=0, le=5000)
    generation_method: str = Field("manual", max_length=32)
    used_ocr: bool = False
    ai_model: str = Field("", max_length=120)
    review_notes: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=list, max_length=50)


@router.get("/companions/{source_type}/{source_id}")
def get_companion(
    source_type: str,
    source_id: int,
    _: dict = Depends(require_permission("agendas.manage", "settings.manage")),
):
    st = _validate_source_type(source_type)
    with pool.connection() as conn:
        row = conn.execute(
            f"SELECT {_COMPANION_COLS} FROM accessible_html_companions WHERE source_type = %s AND source_id = %s",
            (st, source_id),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Accessible HTML companion not found")
    return _row_to_companion(row)


@router.put("/companions/{source_type}/{source_id}")
def upsert_companion_draft(
    source_type: str,
    source_id: int,
    body: CompanionUpsertIn,
    user: dict = Depends(require_permission("agendas.manage", "settings.manage")),
):
    require_not_demo_mode("Saving accessible HTML companions")
    st = _validate_source_type(source_type)
    method = body.generation_method if body.generation_method in _VALID_METHODS else "manual"
    safe_html = sanitize_accessible_html(body.html_content)
    if not safe_html:
        raise HTTPException(status_code=400, detail="Accessible HTML content is empty after sanitization")
    if len(safe_html.encode("utf-8")) > _MAX_HTML_BYTES:
        raise HTTPException(status_code=413, detail="Accessible HTML exceeds 2 MB limit")
    plain = html_to_plain_text(safe_html)
    notes = [str(n).strip()[:500] for n in body.review_notes if str(n).strip()][:50]

    with pool.connection() as conn:
        row = conn.execute(
            "INSERT INTO accessible_html_companions "
            "(source_type, source_id, source_object_key, source_sha256, source_page_count, "
            " title, language, html_content, plain_text, generation_method, used_ocr, ai_model, "
            " review_notes, status, created_by) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'draft', %s) "
            "ON CONFLICT (source_type, source_id) DO UPDATE SET "
            "  source_object_key = EXCLUDED.source_object_key, "
            "  source_sha256 = EXCLUDED.source_sha256, "
            "  source_page_count = EXCLUDED.source_page_count, "
            "  title = EXCLUDED.title, "
            "  language = EXCLUDED.language, "
            "  html_content = EXCLUDED.html_content, "
            "  plain_text = EXCLUDED.plain_text, "
            "  generation_method = EXCLUDED.generation_method, "
            "  used_ocr = EXCLUDED.used_ocr, "
            "  ai_model = EXCLUDED.ai_model, "
            "  review_notes = EXCLUDED.review_notes, "
            "  status = 'draft', "
            "  updated_at = now() "
            f"RETURNING {_COMPANION_COLS}",
            (
                st, source_id, body.source_object_key.strip(), body.source_sha256.strip(),
                int(body.source_page_count), body.title.strip(), (body.language or "en-US").strip(),
                safe_html, plain, method, bool(body.used_ocr), body.ai_model.strip(),
                Jsonb(notes), user["username"],
            ),
        ).fetchone()
    record_audit(user["username"], "pdf.companion_save", st, str(source_id), f"Saved draft accessible HTML companion for {st} #{source_id}")
    return _row_to_companion(row)


@router.post("/companions/{source_type}/{source_id}/approve")
def approve_companion(
    source_type: str,
    source_id: int,
    user: dict = Depends(require_permission("agendas.manage", "settings.manage")),
):
    require_not_demo_mode("Approving accessible HTML companions")
    st = _validate_source_type(source_type)
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE accessible_html_companions "
            "SET status = 'approved', reviewed_by = %s, reviewed_at = now(), published_at = COALESCE(published_at, now()), updated_at = now() "
            "WHERE source_type = %s AND source_id = %s "
            f"RETURNING {_COMPANION_COLS}",
            (user["username"], st, source_id),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Accessible HTML companion not found")
    record_audit(user["username"], "pdf.companion_approve", st, str(source_id), f"Approved accessible HTML companion for {st} #{source_id}")
    return _row_to_companion(row)


@router.delete("/companions/{source_type}/{source_id}")
def delete_companion(
    source_type: str,
    source_id: int,
    user: dict = Depends(require_permission("settings.manage")),
):
    require_not_demo_mode("Deleting accessible HTML companions")
    st = _validate_source_type(source_type)
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM accessible_html_companions WHERE source_type = %s AND source_id = %s RETURNING id",
            (st, source_id),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Accessible HTML companion not found")
    record_audit(user["username"], "pdf.companion_delete", st, str(source_id), f"Deleted accessible HTML companion for {st} #{source_id}")
    return {"deleted": True, "source_type": st, "source_id": source_id}


def _is_parent_publicly_visible(conn, source_type: str, source_id: int) -> bool:
    """Fail-closed check ensuring the source PDF record is currently publicly visible."""
    from datetime import date

    from .agendas.helpers import _is_council_finalized
    from .registry import is_module_enabled

    if source_type in ("agenda_document", "agenda_packet", "agenda_minutes"):
        if not is_module_enabled("agendas"):
            return False
        if source_type == "agenda_document":
            row = conn.execute(
                "SELECT i.agenda_id FROM agenda_documents d "
                "JOIN agenda_items i ON i.id = d.agenda_item_id WHERE d.id = %s",
                (source_id,),
            ).fetchone()
            return bool(row and _is_council_finalized(conn, int(row[0])))
        if source_type == "agenda_packet":
            return _is_council_finalized(conn, source_id)
        if not _is_council_finalized(conn, source_id):
            return False
        m_row = conn.execute("SELECT minutes_status FROM agendas WHERE id = %s", (source_id,)).fetchone()
        return bool(m_row and (m_row[0] or "draft") == "approved")

    if source_type == "notice":
        if not is_module_enabled("communications"):
            return False
        row = conn.execute(
            "SELECT 1 FROM city_notices WHERE id = %s AND is_published = TRUE "
            "AND (scheduled_publish_at IS NULL OR scheduled_publish_at <= now())",
            (source_id,),
        ).fetchone()
        return row is not None

    if source_type == "codification":
        if not is_module_enabled("codification"):
            return False
        row = conn.execute(
            "SELECT 1 FROM code_sections WHERE id = %s AND is_published = TRUE",
            (source_id,),
        ).fetchone()
        return row is not None

    if source_type == "record":
        if not is_module_enabled("records"):
            return False
        row = conn.execute(
            "SELECT d.is_public, d.auto_unpublish_on_expire, d.expiration_date "
            "FROM repository_files f JOIN repository_documents d ON d.id = f.document_id "
            "WHERE f.id = %s",
            (source_id,),
        ).fetchone()
        if not row or not row[0]:
            return False
        if row[1] and row[2]:
            try:
                if date.fromisoformat(str(row[2]).strip()) < date.today():
                    return False
            except ValueError:
                return False
        return True

    return False


@router.get("/public/companions/{source_type}/{source_id}")
def get_public_companion(source_type: str, source_id: int):
    """Return an approved accessible HTML companion for public viewing (checks parent visibility)."""
    st = _validate_source_type(source_type)
    with pool.connection() as conn:
        if not _is_parent_publicly_visible(conn, st, source_id):
            raise HTTPException(status_code=404, detail="Approved accessible HTML companion not found")
        row = conn.execute(
            "SELECT title, language, html_content, source_page_count, used_ocr, reviewed_at, published_at "
            "FROM accessible_html_companions "
            "WHERE source_type = %s AND source_id = %s AND status = 'approved'",
            (st, source_id),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Approved accessible HTML companion not found")
    return {
        "source_type": st,
        "source_id": source_id,
        "title": row[0],
        "language": row[1],
        "html_content": row[2],
        "source_page_count": row[3],
        "used_ocr": bool(row[4]),
        "reviewed_at": row[5].isoformat() if row[5] else None,
        "published_at": row[6].isoformat() if row[6] else None,
    }
