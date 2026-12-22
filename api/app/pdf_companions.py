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

from collections import Counter
from functools import lru_cache
import hashlib
import html
from html.parser import HTMLParser
import logging
import re
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse
from psycopg.errors import UndefinedTable
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from .audit import record_audit
from .auth import require_not_demo_mode, require_permission
from .civic_time import CITY_TODAY_SQL, city_today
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
_VALID_TRIAGE_STATUSES = ("active", "archive_candidate", "archived_exempt")
_VALID_REQUEST_STATUSES = ("open", "in_progress", "fulfilled", "declined")
_VALID_POLICIES = ("advisory", "strict")
_MAX_HTML_BYTES = 1024 * 1024  # 1 MiB per companion
_REQUIRED_CHECKLIST_KEYS = (
    "numbers_dates_checked",
    "headings_tables_order_checked",
    "alt_text_checked",
)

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

CREATE TABLE IF NOT EXISTS pdf_triage_status (
    source_type         TEXT NOT NULL CHECK (source_type IN ('agenda_document', 'agenda_packet', 'agenda_minutes', 'notice', 'codification', 'record')),
    source_id           BIGINT NOT NULL,
    triage_status       TEXT NOT NULL DEFAULT 'active' CHECK (triage_status IN ('active', 'archive_candidate', 'archived_exempt')),
    exempt_reason       TEXT NOT NULL DEFAULT '',
    source_sha256       TEXT NOT NULL DEFAULT '',
    updated_by          TEXT NOT NULL DEFAULT '',
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (source_type, source_id)
);
CREATE INDEX IF NOT EXISTS idx_pdf_triage_status
    ON pdf_triage_status (triage_status, source_type);

CREATE TABLE IF NOT EXISTS pdf_remediation_requests (
    id                  BIGSERIAL PRIMARY KEY,
    source_type         TEXT NOT NULL DEFAULT '',
    source_id           BIGINT,
    document_title      TEXT NOT NULL,
    document_url        TEXT NOT NULL DEFAULT '',
    requester_name      TEXT NOT NULL DEFAULT '',
    requester_email     TEXT NOT NULL DEFAULT '',
    notes               TEXT NOT NULL DEFAULT '',
    status              TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'in_progress', 'fulfilled', 'declined')),
    sla_target_days     INTEGER NOT NULL DEFAULT 5,
    due_at              TIMESTAMPTZ,
    resolution_note     TEXT NOT NULL DEFAULT '',
    resolved_by         TEXT NOT NULL DEFAULT '',
    resolved_at         TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_pdf_remediation_requests_status
    ON pdf_remediation_requests (status, due_at);

CREATE TABLE IF NOT EXISTS pdf_accessibility_settings (
    id                  INTEGER PRIMARY KEY CHECK (id = 1),
    publish_policy      TEXT NOT NULL DEFAULT 'strict' CHECK (publish_policy IN ('advisory', 'strict')),
    remediation_sla_days INTEGER NOT NULL DEFAULT 5,
    updated_by          TEXT NOT NULL DEFAULT '',
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


def bootstrap() -> None:
    with pool.connection() as conn:
        from .locks import AdvisoryLock
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.PDF_COMPANIONS_SCHEMA,))
        conn.execute(COMPANIONS_SCHEMA)
        conn.execute(
            "INSERT INTO pdf_accessibility_settings (id, publish_policy, remediation_sla_days) "
            "VALUES (1, 'strict', 5) ON CONFLICT (id) DO NOTHING"
        )
    _confirm_unhashed_companions()


def _stored_source_key(conn, source_type: str, source_id: int, lock: bool = False) -> str:
    """Object key of the PDF a companion describes, or '' when no PDF is stored for it."""
    from psycopg import sql

    from .pdf_remediate import _REMEDIATE_TARGET_TABLES, _is_key_in_current_tenant

    table, key_col, _ = _REMEDIATE_TARGET_TABLES[source_type]
    row = conn.execute(
        sql.SQL("SELECT {} FROM {} WHERE id = %s {}").format(
            sql.Identifier(key_col), sql.Identifier(table), sql.SQL("FOR SHARE" if lock else "")
        ),
        (source_id,),
    ).fetchone()
    return row[0].lstrip("/") if row and _is_key_in_current_tenant(row[0]) else ""


def _hash_stored_pdf(object_key: str) -> str:
    from .agendas.schema import _bucket, _storage
    from .pdf_remediate import _read_bounded_storage_pdf

    return hashlib.sha256(_read_bounded_storage_pdf(_storage(), _bucket(), object_key)).hexdigest()


def _confirm_unhashed_companions() -> None:
    """Give companions saved without a source hash one, or mark them stale if that cannot be done safely.

    Every upload gets a new object key, so a companion whose recorded key is still the current one
    describes the current file. Otherwise the file may have been replaced since. Safe to repeat: each
    companion ends up hashed or stale. When a table or the storage service is not ready yet, the
    companion is left for the next start.
    """
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, source_type, source_id, source_object_key FROM accessible_html_companions "
            "WHERE source_sha256 = '' AND status IN ('approved', 'draft') ORDER BY id"
        ).fetchall()
        for comp_id, source_type, source_id, recorded_key in rows:
            digest = ""
            try:
                with conn.transaction():
                    current_key = _stored_source_key(conn, source_type, source_id)
                if current_key and current_key == (recorded_key or "").lstrip("/"):
                    digest = _hash_stored_pdf(current_key)
            except UndefinedTable:
                continue
            except HTTPException:
                digest = ""  # the stored file is missing or unusable
            except Exception:
                logger.warning("Could not check the source PDF of accessible companion %s", comp_id, exc_info=True)
                continue
            conn.execute(
                "UPDATE accessible_html_companions SET source_sha256 = %s, "
                "status = CASE WHEN %s = '' THEN 'stale' ELSE status END, updated_at = now() "
                "WHERE id = %s AND source_sha256 = ''",
                (digest, digest, comp_id),
            )


def _current_source(source_type: str, source_id: int) -> tuple[str, str]:
    """Key and hash of the PDF stored right now for a companion's source."""
    with pool.connection() as conn:
        key = _stored_source_key(conn, source_type, source_id)
    if not key:
        raise HTTPException(status_code=404, detail="There is no stored PDF for this document")
    return key, _hash_stored_pdf(key)


_SOURCE_CHANGED = "The PDF was replaced after this version was made. Create a new accessible version from the current file."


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
_TAG_STRIP_RE = re.compile(r"<[^<>]+>")


class _SemanticHtmlSanitizer(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._out: list[str] = []
        self._skip_depth = 0
        self._open_stack: list[str] = []
        self._open_counts: Counter[str] = Counter()  # so a stray end tag does not search the whole stack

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
            self._open_counts[t] += 1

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
        if self._open_counts[t]:
            while self._open_stack:
                top = self._open_stack.pop()
                self._open_counts[top] -= 1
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
    """Mark an approved/draft companion stale and auto-revoke archived_exempt when source PDF changes."""
    if not new_sha256 or source_type not in _VALID_SOURCE_TYPES:
        return False
    cur = conn.execute(
        "UPDATE accessible_html_companions "
        "SET status = 'stale', updated_at = now() "
        "WHERE source_type = %s AND source_id = %s "
        "AND source_sha256 <> %s "
        "AND status IN ('approved', 'draft') "
        "RETURNING id",
        (source_type, source_id, new_sha256),
    ).fetchone()
    # ADA Title II archived web content must remain unmodified: revoke archived_exempt if file changed.
    conn.execute(
        "UPDATE pdf_triage_status "
        "SET triage_status = 'active', "
        "    exempt_reason = '', "
        "    source_sha256 = %s, "
        "    updated_by = 'system:file-changed', "
        "    updated_at = now() "
        "WHERE source_type = %s AND source_id = %s "
        "AND triage_status = 'archived_exempt' "
        "AND (source_sha256 = '' OR source_sha256 <> %s)",
        (new_sha256, source_type, source_id, new_sha256),
    )
    return cur is not None


def _get_pdf_settings_row(conn) -> dict[str, Any]:
    row = conn.execute(
        "SELECT publish_policy, remediation_sla_days, updated_by, updated_at "
        "FROM pdf_accessibility_settings WHERE id = 1"
    ).fetchone()
    if not row:
        return {"publish_policy": "strict", "remediation_sla_days": 5, "updated_by": "", "updated_at": None}
    return {
        "publish_policy": row[0] if row[0] in _VALID_POLICIES else "strict",
        "remediation_sla_days": int(row[1] or 5),
        "updated_by": row[2] or "",
        "updated_at": row[3].isoformat() if row[3] else None,
    }


def check_pdf_publish_policy(
    conn,
    user: dict,
    source_type: str,
    source_id: int,
    *,
    is_tagged: bool,
    override_reason: str = "",
) -> dict[str, Any]:
    """Evaluate strict/advisory tenant publishing policy for an untagged/failing public PDF."""
    settings = _get_pdf_settings_row(conn)
    policy = settings["publish_policy"]
    if is_tagged or policy != "strict":
        return {"allowed": True, "policy": policy, "reason": ""}
    if source_type in _VALID_SOURCE_TYPES and source_id > 0:
        comp = conn.execute(
            "SELECT status FROM accessible_html_companions WHERE source_type = %s AND source_id = %s",
            (source_type, source_id),
        ).fetchone()
        if comp and comp[0] == "approved":
            return {"allowed": True, "policy": policy, "reason": "companion_approved"}
        triage = conn.execute(
            "SELECT triage_status, exempt_reason FROM pdf_triage_status WHERE source_type = %s AND source_id = %s",
            (source_type, source_id),
        ).fetchone()
        if triage and triage[0] == "archived_exempt" and (triage[1] or "").strip():
            return {"allowed": True, "policy": policy, "reason": "archived_exempt"}
    clean_override = (override_reason if isinstance(override_reason, str) else "").strip()
    if user.get("role") == "admin" and len(clean_override) >= 5:
        return {"allowed": True, "policy": policy, "reason": "admin_override", "override_reason": clean_override}
    if user.get("role") == "admin":
        return {
            "allowed": False,
            "policy": policy,
            "reason": (
                "Strict PDF accessibility policy blocks publishing untagged or failing PDFs. "
                "Remediate the PDF, approve an Accessible HTML companion, mark it archived_exempt with a justification, "
                "or provide an admin override_reason (at least 5 characters) which will be recorded in the audit log."
            ),
        }
    return {
        "allowed": False,
        "policy": policy,
        "reason": "Strict PDF accessibility policy requires a tagged PDF, an approved Accessible HTML companion, or an archived_exempt justification before non-admins can publish.",
    }


def enforce_pdf_upload_policy(
    conn,
    user: dict,
    source_type: str,
    source_id: int,
    pdf_bytes: bytes,
    *,
    filename: str = "",
    override_reason: str = "",
) -> dict[str, Any]:
    """Run PDF accessibility checks and enforce tenant strict/advisory policy on upload."""
    from .pdf_check import check_pdf_compliance

    report = check_pdf_compliance(pdf_bytes, filename=filename)
    passing = bool(report.get("compliant"))
    res = check_pdf_publish_policy(
        conn,
        user,
        source_type,
        source_id,
        is_tagged=passing,
        override_reason=override_reason,
    )
    if not res["allowed"]:
        failed = [c.get("label") or c.get("id") for c in report.get("checks", []) if c.get("status") == "fail"]
        summary = f" Failed checks: {', '.join(failed)}." if failed else ""
        raise HTTPException(status_code=422, detail=f"{res['reason']}{summary}")
    if res.get("reason") == "admin_override":
        record_audit(
            user.get("username", "admin"),
            "pdf.accessibility_override",
            source_type,
            str(source_id),
            f"Admin override uploading non-compliant PDF '{filename}': {res['override_reason']}",
        )
    return {"policy": res["policy"], "reason": res["reason"], "compliant": passing, "score": report.get("score", 0)}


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
    source_object_key: str = Field("", max_length=500)  # ignored: the server records the stored file's own key
    source_sha256: str = Field("", max_length=128)  # hash of the file the HTML was made from, checked against the stored one
    source_page_count: int = Field(0, ge=0, le=5000)
    generation_method: str = Field("manual", max_length=32)
    used_ocr: bool = False
    ai_model: str = Field("", max_length=120)
    review_notes: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=list, max_length=50)


_SOURCE_TYPE_PERMS: dict[str, str] = {
    "agenda_document": "agendas.manage",
    "agenda_packet": "agendas.manage",
    "agenda_minutes": "agendas.manage",
    "notice": "notices.manage",
    "codification": "codification.manage",
    "record": "records.manage",
}


def _require_companion_permission(user: dict, source_type: str) -> None:
    from .auth import has_permission

    req_perm = _SOURCE_TYPE_PERMS.get(source_type, "settings.manage")
    if not (has_permission(user, "settings.manage") or has_permission(user, req_perm)):
        raise HTTPException(
            status_code=403,
            detail=f"Permission '{req_perm}' or 'settings.manage' is required for {source_type} companions",
        )


@router.get("/companions/{source_type}/{source_id}")
def get_companion(
    source_type: str,
    source_id: int,
    user: dict = Depends(require_permission("agendas.manage", "notices.manage", "codification.manage", "records.manage", "settings.manage")),
):
    st = _validate_source_type(source_type)
    _require_companion_permission(user, st)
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
    user: dict = Depends(require_permission("agendas.manage", "notices.manage", "codification.manage", "records.manage", "settings.manage")),
):
    require_not_demo_mode("Saving accessible HTML companions")
    st = _validate_source_type(source_type)
    _require_companion_permission(user, st)
    method = body.generation_method if body.generation_method in _VALID_METHODS else "manual"
    safe_html = sanitize_accessible_html(body.html_content)
    if not safe_html:
        raise HTTPException(status_code=400, detail="Accessible HTML content is empty after sanitization")
    if len(safe_html.encode("utf-8")) > _MAX_HTML_BYTES:
        raise HTTPException(status_code=413, detail="Accessible HTML exceeds 1 MB limit")
    plain = html_to_plain_text(safe_html)
    notes = [str(n).strip()[:500] for n in body.review_notes if str(n).strip()][:50]
    source_key, source_hash = _current_source(st, source_id)
    if body.source_sha256.strip() not in ("", source_hash):
        raise HTTPException(status_code=409, detail=_SOURCE_CHANGED)

    with pool.connection() as conn:
        if _stored_source_key(conn, st, source_id, lock=True) != source_key:
            raise HTTPException(status_code=409, detail=_SOURCE_CHANGED)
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
                st, source_id, source_key, source_hash,
                int(body.source_page_count), body.title.strip(), (body.language or "en-US").strip(),
                safe_html, plain, method, bool(body.used_ocr), body.ai_model.strip(),
                Jsonb(notes), user["username"],
            ),
        ).fetchone()
    record_audit(user["username"], "pdf.companion_save", st, str(source_id), f"Saved draft accessible HTML companion for {st} #{source_id}")
    return _row_to_companion(row)


class CompanionApproveIn(BaseModel):
    numbers_dates_checked: bool = False
    headings_tables_order_checked: bool = False
    alt_text_checked: bool = False
    visual_keyboard_checked: bool = False
    review_note: str = Field("", max_length=500)
    # The updated_at of the version the reviewer read
    expected_updated_at: str = Field("", max_length=64)


@router.post("/companions/{source_type}/{source_id}/approve")
def approve_companion(
    source_type: str,
    source_id: int,
    body: CompanionApproveIn,
    user: dict = Depends(require_permission("agendas.manage", "notices.manage", "codification.manage", "records.manage", "settings.manage")),
):
    require_not_demo_mode("Approving accessible HTML companions")
    st = _validate_source_type(source_type)
    _require_companion_permission(user, st)
    checklist_notes: list[str] = []
    missing = [
        k for k in _REQUIRED_CHECKLIST_KEYS
        if not bool(getattr(body, k, False))
    ]
    if missing:
        raise HTTPException(
            status_code=400,
            detail="Please complete the required human QA checklist before approving: " + ", ".join(missing),
        )
    checklist_notes.append("Checklist verified: numbers/dates, headings/tables order, alt text")
    if body.visual_keyboard_checked:
        checklist_notes.append("Spot-checked visually / with keyboard navigation")
    if body.review_note.strip():
        checklist_notes.append(f"Reviewer note: {body.review_note.strip()}")

    source_key, source_hash = _current_source(st, source_id)
    with pool.connection() as conn:
        unchanged = _stored_source_key(conn, st, source_id, lock=True) == source_key
        existing = conn.execute(
            "SELECT review_notes, source_sha256, updated_at FROM accessible_html_companions "
            "WHERE source_type = %s AND source_id = %s FOR UPDATE",
            (st, source_id),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Accessible HTML companion not found")
        if not unchanged or existing[1] != source_hash:
            conn.execute(
                "UPDATE accessible_html_companions SET status = 'stale', updated_at = now() "
                "WHERE source_type = %s AND source_id = %s AND status IN ('approved', 'draft')",
                (st, source_id),
            )
            conn.commit()
            raise HTTPException(status_code=409, detail=_SOURCE_CHANGED)
        if body.expected_updated_at and body.expected_updated_at != existing[2].isoformat():
            raise HTTPException(
                status_code=409,
                detail="Someone saved a newer version while you were reviewing. Open it again and review the new text.",
            )
        merged_notes = list(existing[0]) if isinstance(existing[0], list) else []
        merged_notes.extend(checklist_notes)
        merged_notes = merged_notes[-50:]
        row = conn.execute(
            "UPDATE accessible_html_companions "
            "SET status = 'approved', review_notes = %s, reviewed_by = %s, reviewed_at = now(), "
            "    published_at = COALESCE(published_at, now()), updated_at = now() "
            "WHERE source_type = %s AND source_id = %s "
            f"RETURNING {_COMPANION_COLS}",
            (Jsonb(merged_notes), user["username"], st, source_id),
        ).fetchone()
    record_audit(user["username"], "pdf.companion_approve", st, str(source_id), f"Approved accessible HTML companion for {st} #{source_id}")
    return _row_to_companion(row)


class TriageUpdateIn(BaseModel):
    triage_status: str = Field(..., max_length=32)
    exempt_reason: str = Field("", max_length=500)
    source_sha256: str = Field("", max_length=128)


@router.get("/triage")
def list_pdf_triage(
    _: dict = Depends(require_permission("agendas.manage", "settings.manage")),
):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT source_type, source_id, triage_status, exempt_reason, source_sha256, updated_by, updated_at "
            "FROM pdf_triage_status ORDER BY updated_at DESC"
        ).fetchall()
    return {
        "items": [
            {
                "source_type": r[0],
                "source_id": r[1],
                "triage_status": r[2],
                "exempt_reason": r[3],
                "source_sha256": r[4],
                "updated_by": r[5],
                "updated_at": r[6].isoformat() if r[6] else None,
            }
            for r in rows
        ]
    }


@router.put("/triage/{source_type}/{source_id}")
def upsert_pdf_triage(
    source_type: str,
    source_id: int,
    body: TriageUpdateIn,
    user: dict = Depends(require_permission("agendas.manage", "notices.manage", "codification.manage", "records.manage", "settings.manage")),
):
    require_not_demo_mode("Updating PDF triage status")
    st = _validate_source_type(source_type)
    _require_companion_permission(user, st)
    triage_status = (body.triage_status or "").strip().lower()
    if triage_status not in _VALID_TRIAGE_STATUSES:
        raise HTTPException(status_code=400, detail="Unsupported triage status")
    reason = (body.exempt_reason or "").strip()
    if triage_status == "archived_exempt" and len(reason) < 8:
        raise HTTPException(
            status_code=400,
            detail="A brief reason (at least 8 characters) is required to mark a PDF as archived_exempt.",
        )
    if triage_status != "archived_exempt":
        reason = ""
    with pool.connection() as conn:
        row = conn.execute(
            "INSERT INTO pdf_triage_status (source_type, source_id, triage_status, exempt_reason, source_sha256, updated_by) "
            "VALUES (%s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (source_type, source_id) DO UPDATE SET "
            "  triage_status = EXCLUDED.triage_status, "
            "  exempt_reason = EXCLUDED.exempt_reason, "
            "  source_sha256 = CASE WHEN EXCLUDED.source_sha256 <> '' THEN EXCLUDED.source_sha256 ELSE pdf_triage_status.source_sha256 END, "
            "  updated_by = EXCLUDED.updated_by, "
            "  updated_at = now() "
            "RETURNING source_type, source_id, triage_status, exempt_reason, source_sha256, updated_by, updated_at",
            (st, source_id, triage_status, reason, body.source_sha256.strip(), user["username"]),
        ).fetchone()
    record_audit(
        user["username"],
        "pdf.triage_update",
        st,
        str(source_id),
        f"Set PDF triage status for {st} #{source_id} to {triage_status}" + (f" ({reason[:120]})" if reason else ""),
    )
    return {
        "source_type": row[0],
        "source_id": row[1],
        "triage_status": row[2],
        "exempt_reason": row[3],
        "source_sha256": row[4],
        "updated_by": row[5],
        "updated_at": row[6].isoformat() if row[6] else None,
    }


class RemediationRequestCreateIn(BaseModel):
    source_type: str = Field("", max_length=64)
    source_id: int | None = None
    document_title: str = Field(..., min_length=1, max_length=240)
    document_url: str = Field("", max_length=500)
    requester_name: str = Field("", max_length=160)
    requester_email: str = Field("", max_length=240)
    notes: str = Field("", max_length=1500)


class RemediationRequestUpdateIn(BaseModel):
    status: str = Field(..., max_length=32)
    resolution_note: str = Field("", max_length=1000)


def _row_to_req(r: tuple) -> dict[str, Any]:
    return {
        "id": r[0],
        "source_type": r[1],
        "source_id": r[2],
        "document_title": r[3],
        "document_url": r[4],
        "requester_name": r[5],
        "requester_email": r[6],
        "notes": r[7],
        "status": r[8],
        "sla_target_days": int(r[9] or 5),
        "due_at": r[10].isoformat() if r[10] else None,
        "resolution_note": r[11],
        "resolved_by": r[12],
        "resolved_at": r[13].isoformat() if r[13] else None,
        "created_at": r[14].isoformat() if r[14] else None,
        "updated_at": r[15].isoformat() if r[15] else None,
    }


_REQ_COLS = (
    "id, source_type, source_id, document_title, document_url, requester_name, requester_email, "
    "notes, status, sla_target_days, due_at, resolution_note, resolved_by, resolved_at, created_at, updated_at"
)


@router.post("/public/remediation-requests")
def create_public_remediation_request(body: RemediationRequestCreateIn):
    """Public intake for requesting an accessible version of a PDF document."""
    require_not_demo_mode("Submitting accessibility remediation requests")
    st = (body.source_type or "").strip().lower()
    if st and st not in _VALID_SOURCE_TYPES:
        st = ""
    doc_url = (body.document_url or "").strip()
    if doc_url and not (doc_url.startswith("/") or doc_url.startswith("http://") or doc_url.startswith("https://")):
        doc_url = ""
    with pool.connection() as conn:
        settings = _get_pdf_settings_row(conn)
        sla_days = max(1, min(30, int(settings["remediation_sla_days"] or 5)))
        row = conn.execute(
            "INSERT INTO pdf_remediation_requests "
            "(source_type, source_id, document_title, document_url, requester_name, requester_email, notes, "
            " status, sla_target_days, due_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, 'open', %s, now() + (%s * interval '1 day')) "
            f"RETURNING {_REQ_COLS}",
            (
                st,
                body.source_id,
                body.document_title.strip(),
                doc_url,
                body.requester_name.strip(),
                body.requester_email.strip(),
                body.notes.strip(),
                sla_days,
                sla_days,
            ),
        ).fetchone()
    return {
        **_row_to_req(row),
        "message": f"Accessibility request received. Target turnaround is {sla_days} business day(s).",
    }


@router.get("/remediation-requests")
def list_remediation_requests(
    status: str = "all",
    _: dict = Depends(require_permission("agendas.manage", "settings.manage")),
):
    st = (status or "all").strip().lower()
    with pool.connection() as conn:
        if st in _VALID_REQUEST_STATUSES:
            rows = conn.execute(
                f"SELECT {_REQ_COLS} FROM pdf_remediation_requests WHERE status = %s "
                "ORDER BY due_at ASC NULLS LAST, created_at DESC",
                (st,),
            ).fetchall()
        else:
            rows = conn.execute(
                f"SELECT {_REQ_COLS} FROM pdf_remediation_requests "
                "ORDER BY CASE status WHEN 'open' THEN 0 WHEN 'in_progress' THEN 1 ELSE 2 END, "
                "due_at ASC NULLS LAST, created_at DESC"
            ).fetchall()
    return {"items": [_row_to_req(r) for r in rows]}


@router.patch("/remediation-requests/{request_id}")
def update_remediation_request(
    request_id: int,
    body: RemediationRequestUpdateIn,
    user: dict = Depends(require_permission("agendas.manage", "settings.manage")),
):
    require_not_demo_mode("Updating accessibility remediation requests")
    new_status = (body.status or "").strip().lower()
    if new_status not in _VALID_REQUEST_STATUSES:
        raise HTTPException(status_code=400, detail="Unsupported request status")
    is_done = new_status in ("fulfilled", "declined")
    note = body.resolution_note.strip() if "resolution_note" in body.model_fields_set else None
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE pdf_remediation_requests "
            "SET status = %s, resolution_note = COALESCE(%s, resolution_note), "
            "    resolved_by = CASE WHEN %s THEN %s ELSE resolved_by END, "
            "    resolved_at = CASE WHEN %s THEN now() ELSE resolved_at END, "
            "    updated_at = now() "
            f"WHERE id = %s RETURNING {_REQ_COLS}",
            (new_status, note, is_done, user["username"], is_done, request_id),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Remediation request not found")
    record_audit(
        user["username"],
        "pdf.remediation_request_update",
        "pdf_remediation_request",
        str(request_id),
        f"Updated PDF accessibility request #{request_id} to {new_status}",
    )
    return _row_to_req(row)


class PdfAccessibilitySettingsIn(BaseModel):
    publish_policy: str = Field("strict", max_length=32)
    remediation_sla_days: int = Field(5, ge=1, le=30)


@router.get("/settings")
def get_pdf_accessibility_settings(
    _: dict = Depends(require_permission("agendas.manage", "settings.manage")),
):
    with pool.connection() as conn:
        return _get_pdf_settings_row(conn)


@router.put("/settings")
def update_pdf_accessibility_settings(
    body: PdfAccessibilitySettingsIn,
    user: dict = Depends(require_permission("settings.manage")),
):
    require_not_demo_mode("Updating PDF accessibility settings")
    policy = (body.publish_policy or "strict").strip().lower()
    if policy not in _VALID_POLICIES:
        raise HTTPException(status_code=400, detail="publish_policy must be 'advisory' or 'strict'")
    sla_days = max(1, min(30, int(body.remediation_sla_days)))
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO pdf_accessibility_settings (id, publish_policy, remediation_sla_days, updated_by, updated_at) "
            "VALUES (1, %s, %s, %s, now()) "
            "ON CONFLICT (id) DO UPDATE SET "
            "  publish_policy = EXCLUDED.publish_policy, "
            "  remediation_sla_days = EXCLUDED.remediation_sla_days, "
            "  updated_by = EXCLUDED.updated_by, "
            "  updated_at = now()",
            (policy, sla_days, user["username"]),
        )
        out = _get_pdf_settings_row(conn)
    record_audit(
        user["username"],
        "pdf.settings_update",
        "settings",
        "pdf_accessibility",
        f"Set PDF publish policy to {policy}, SLA {sla_days} day(s)",
    )
    return out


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
    from .registry import is_module_enabled, is_public_card_enabled

    if source_type in ("agenda_document", "agenda_packet", "agenda_minutes"):
        if not is_module_enabled("agendas") or not is_public_card_enabled("agendas"):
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
        if not is_module_enabled("communications") or not is_public_card_enabled("notices"):
            return False
        row = conn.execute(
            "SELECT 1 FROM city_notices WHERE id = %s AND is_published = TRUE "
            "AND publish_at <= now() "
            f"AND (expires_at IS NULL OR expires_at >= {CITY_TODAY_SQL})",
            (source_id,),
        ).fetchone()
        return row is not None

    if source_type == "codification":
        if not is_module_enabled("codification") or not is_public_card_enabled("codification"):
            return False
        row = conn.execute(
            "WITH RECURSIVE anc AS ("
            "  SELECT id, parent_id, chapter_id, is_published FROM code_sections WHERE id = %s "
            "  UNION ALL "
            "  SELECT p.id, p.parent_id, p.chapter_id, p.is_published "
            "  FROM code_sections p JOIN anc ON anc.parent_id = p.id"
            ") "
            "SELECT 1 FROM anc "
            "JOIN code_chapters c ON c.id = anc.chapter_id "
            "WHERE EXISTS (SELECT 1 FROM anc) "
            "  AND NOT EXISTS (SELECT 1 FROM anc WHERE is_published = FALSE) "
            "  AND c.is_published = TRUE "
            "LIMIT 1",
            (source_id,),
        ).fetchone()
        return row is not None

    if source_type == "record":
        if not is_module_enabled("records") or not is_public_card_enabled("records"):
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
                if date.fromisoformat(str(row[2]).strip()) < city_today(conn):
                    return False
            except ValueError:
                return False
        return True

    return False


_OUTER_ARTICLE_RE = re.compile(r"^\s*<article[^>]*>(.*)</article>\s*$", re.I | re.S)
_LEADING_H1_RE = re.compile(r"^\s*<h1[^>]*>(.*?)</h1>\s*", re.I | re.S)
_BR_SPLIT_RE = re.compile(r"<br\s*/?>", re.I)
_BULLET_MARKERS = frozenset({"▪", "•", "●", "■", "‣", "⁃"})
_SUB_BULLET_MARKERS = frozenset({"o", "◦", "○", "▫", "□"})
_P_TAG_RE = re.compile(r"<(/?)p(?=[\s>])[^<>]*>", re.I)


def _norm_text(raw: str) -> str:
    return " ".join(html.unescape(_TAG_STRIP_RE.sub(" ", raw or "")).split()).lower()


def _is_continuation_line(prev_plain: str, cur_plain: str, open_parens: int) -> bool:
    if not prev_plain or not cur_plain:
        return False
    if cur_plain in _BULLET_MARKERS or cur_plain in _SUB_BULLET_MARKERS:
        return False
    if prev_plain.endswith((",", "-", "–", "—")):
        return True
    return open_parens > 0


def _format_br_paragraph(inner_html: str) -> str:
    if not _BR_SPLIT_RE.search(inner_html):
        return f"<p>{inner_html}</p>"
    raw_lines = [ln.strip() for ln in _BR_SPLIT_RE.split(inner_html)]
    # Step 1: collapse dangling punctuation lines (e.g., "Email" / ":")
    line_parts: list[list[str]] = []
    for ln in raw_lines:
        if not ln:
            continue
        if ln in (":", ";", ",", ".") and line_parts:
            line_parts[-1].append(ln)
        else:
            line_parts.append([ln])

    # Step 2: merge wrapped continuation lines (unclosed parens, trailing commas). Lines are collected and
    # joined once, with the open-parenthesis count carried along, so a long list is not re-read per line.
    merged_parts: list[list[str]] = []
    prev_plain = ""
    open_parens = 0
    for parts in line_parts:
        ln = "".join(parts)
        plain = html.unescape(_TAG_STRIP_RE.sub("", ln)).strip()
        if (
            merged_parts
            and prev_plain not in _BULLET_MARKERS
            and prev_plain not in _SUB_BULLET_MARKERS
            and _is_continuation_line(prev_plain, plain, open_parens)
        ):
            merged_parts[-1].append(ln)
        else:
            merged_parts.append([ln])
            open_parens = 0
        prev_plain = plain
        open_parens += plain.count("(") - plain.count(")")
    merged = [" ".join(parts) for parts in merged_parts]

    out: list[str] = []
    para_buf: list[str] = []
    in_ul = False
    in_sub_ul = False
    li_open = False

    def flush_para() -> None:
        if para_buf:
            out.append(f"<p>{'<br />'.join(para_buf)}</p>")
            para_buf.clear()

    def close_sub_ul() -> None:
        nonlocal in_sub_ul
        if in_sub_ul:
            out.append("</ul>")
            in_sub_ul = False

    def close_li() -> None:
        nonlocal li_open
        close_sub_ul()
        if li_open:
            out.append("</li>")
            li_open = False

    def close_ul() -> None:
        nonlocal in_ul
        close_li()
        if in_ul:
            out.append("</ul>")
            in_ul = False

    i = 0
    while i < len(merged):
        plain = html.unescape(_TAG_STRIP_RE.sub("", merged[i])).strip()
        if plain in _BULLET_MARKERS and i + 1 < len(merged):
            flush_para()
            close_li()
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            out.append(f"<li>{merged[i + 1]}")
            li_open = True
            i += 2
            continue
        if plain in _SUB_BULLET_MARKERS and i + 1 < len(merged):
            flush_para()
            if not in_ul:
                out.append("<ul>")
                in_ul = True
                out.append(f"<li>{merged[i + 1]}</li>")
                i += 2
                continue
            if not li_open:
                out.append(f"<li>{merged[i + 1]}</li>")
                i += 2
                continue
            if not in_sub_ul:
                out.append("<ul>")
                in_sub_ul = True
            out.append(f"<li>{merged[i + 1]}</li>")
            i += 2
            continue
        if in_ul and plain.endswith(":"):
            close_ul()
            para_buf.append(merged[i])
            i += 1
            continue
        if in_ul:
            close_ul()
        # Separate heading-like label lines (ending in ":") cleanly into their own paragraph
        if plain.endswith(":") and para_buf:
            flush_para()
        para_buf.append(merged[i])
        i += 1

    close_ul()
    flush_para()
    return "\n".join(out)


def _rewrite_paragraphs(body: str) -> str:
    """Reformat each <p> block of sanitized HTML in one pass. Other tags starting with "p", like <pre>, are kept."""
    out: list[str] = []
    copied = 0
    inner_start: int | None = None
    for tag in _P_TAG_RE.finditer(body):
        if not tag.group(1):
            if inner_start is None:
                out.append(body[copied:tag.start()])
                inner_start = tag.end()
        elif inner_start is not None:
            out.append(_format_br_paragraph(body[inner_start:tag.start()]))
            copied = tag.end()
            inner_start = None
    if inner_start is None:
        out.append(body[copied:])
    else:
        out.append(f"<p>{body[inner_start:]}")
    return "".join(out)


@lru_cache(maxsize=16)
def _clean_companion_body_html(raw_body: str, page_title: str) -> str:
    body = sanitize_accessible_html(raw_body)
    m_art = _OUTER_ARTICLE_RE.match(body)
    if m_art:
        body = m_art.group(1).strip()
    m_h1 = _LEADING_H1_RE.match(body)
    if m_h1 and _norm_text(m_h1.group(1)) == _norm_text(page_title):
        body = body[m_h1.end():].strip()
    return _rewrite_paragraphs(body)


def _render_companion_html_page(payload: dict[str, Any]) -> str:
    lang = html.escape(str(payload.get("language") or "en-US"), quote=True)
    raw_title = str(payload.get("title") or "Accessible HTML Companion")
    title = html.escape(raw_title)
    safe_body = _clean_companion_body_html(str(payload.get("html_content") or ""), raw_title)
    pages = int(payload.get("source_page_count") or 0)
    meta_parts = []
    if pages:
        meta_parts.append(f"{pages} page(s)")
    if payload.get("used_ocr"):
        meta_parts.append("OCR text extracted")
    if payload.get("reviewed_at"):
        meta_parts.append(f"Reviewed {html.escape(str(payload['reviewed_at'])[:10])}")
    meta_line = " &middot; ".join(meta_parts) or "Accessible HTML companion"
    archived_banner = ""
    if payload.get("is_archived_exempt"):
        label = html.escape(str(payload.get("archived_label") or "Archived reference document"))
        archived_banner = f'<p class="banner" role="note"><strong>{label}</strong></p>'
    return (
        f'<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{title}</title>'
        '<style>'
        'body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;line-height:1.6;color:#0f172a;background:#f1f5f9;margin:0;padding:1.5rem 1rem;}'
        'main{max-width:74ch;margin:0 auto;background:#fff;border:1px solid #cbd5e1;border-radius:10px;padding:1.75rem 2rem;box-shadow:0 1px 3px rgba(15,23,42,.06);}'
        '.skip{position:absolute;left:-9999px;}.skip:focus{position:static;display:inline-block;margin-bottom:.75rem;}'
        '.meta{color:#475569;font-size:.88rem;margin:.25rem 0 1.25rem;padding-bottom:.85rem;border-bottom:2px solid #e2e8f0;}'
        '.banner{background:#fffbeb;border-left:4px solid #d97706;padding:.6rem .85rem;border-radius:6px;margin:0 0 1rem;}'
        'section{margin:1rem 0;padding:1rem 1.25rem;border:1px solid #e2e8f0;border-radius:8px;background:#ffffff;}'
        'section>h2:first-child,section>h3:first-child{margin-top:0;font-size:1.05rem;color:#334155;border-bottom:1px solid #e2e8f0;padding-bottom:.35rem;margin-bottom:.75rem;}'
        'p{margin:.65rem 0;}'
        'ul,ol{margin:.5rem 0 .85rem 1.35rem;padding:0;}'
        'li{margin:.25rem 0;}'
        'ul ul{margin:.25rem 0 .35rem 1.25rem;}'
        'table{border-collapse:collapse;width:100%;margin:1rem 0;}th,td{border:1px solid #cbd5e1;padding:.45rem .6rem;text-align:left;vertical-align:top;}'
        'th{background:#f1f5f9;}'
        'h1{margin:0;font-size:1.55rem;line-height:1.25;}h2{margin-top:1.35rem;}h3{margin-top:1.1rem;}'
        '@media print{body{background:#fff;padding:0;}main{border:0;box-shadow:none;padding:0;}}'
        '</style></head><body>'
        '<a class="skip" href="#companion-content">Skip to main content</a>'
        f'<main id="companion-content"><h1>{title}</h1>'
        f'<p class="meta">Accessible HTML Companion &middot; {meta_line}</p>'
        f'{archived_banner}'
        f'<article>{safe_body}</article></main></body></html>'
    )


@router.get("/public/companions")
def list_public_companions(
    response: Response,
    source_type: str = Query("", max_length=200),
):
    """Return approved, publicly visible Accessible HTML Companions so public pages can link to them without N+1 calls."""
    requested_types: list[str] = []
    if source_type.strip():
        for raw in source_type.split(","):
            st = raw.strip().lower()
            if not st:
                continue
            if st not in _VALID_SOURCE_TYPES:
                raise HTTPException(status_code=400, detail="Unsupported PDF source type")
            if st not in requested_types:
                requested_types.append(st)

    with pool.connection() as conn:
        if requested_types:
            rows = conn.execute(
                "SELECT source_type, source_id, title "
                "FROM accessible_html_companions "
                "WHERE status = 'approved' AND source_type = ANY(%s) "
                "ORDER BY source_type, source_id",
                (requested_types,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT source_type, source_id, title "
                "FROM accessible_html_companions "
                "WHERE status = 'approved' "
                "ORDER BY source_type, source_id"
            ).fetchall()
        visible_items: list[dict[str, Any]] = []
        for st, sid, title in rows:
            if _is_parent_publicly_visible(conn, st, int(sid)):
                visible_items.append({
                    "source_type": st,
                    "source_id": int(sid),
                    "title": title or "",
                    "url": f"/api/pdf/public/companions/{st}/{int(sid)}",
                })

    response.headers["Cache-Control"] = "public, max-age=30"
    response.headers["Vary"] = "Host"
    return {"items": visible_items}


@router.get("/public/companions/{source_type}/{source_id}")
def get_public_companion(
    source_type: str,
    source_id: int,
    request: Request,
    output_format: str = Query("", alias="format", max_length=16),
):
    """Return an approved accessible HTML companion (HTML for browsers, JSON for API clients)."""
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
        triage_row = conn.execute(
            "SELECT triage_status, exempt_reason FROM pdf_triage_status WHERE source_type = %s AND source_id = %s",
            (st, source_id),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Approved accessible HTML companion not found")
    is_archived_exempt = bool(triage_row and triage_row[0] == "archived_exempt")
    payload = {
        "source_type": st,
        "source_id": source_id,
        "title": row[0],
        "language": row[1],
        "html_content": row[2],
        "source_page_count": row[3],
        "used_ocr": bool(row[4]),
        "reviewed_at": row[5].isoformat() if row[5] else None,
        "published_at": row[6].isoformat() if row[6] else None,
        "is_archived_exempt": is_archived_exempt,
        "archived_label": "Archived reference document" if is_archived_exempt else "",
    }
    accept = (request.headers.get("accept") or "").lower()
    want_html = output_format.lower() == "html" or (output_format.lower() != "json" and "text/html" in accept)
    if want_html:
        return HTMLResponse(
            content=_render_companion_html_page(payload),
            headers={
                "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'",
                "X-Content-Type-Options": "nosniff",
            },
        )
    return payload
