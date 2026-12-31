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

"""The routes by which staff write, review, publish and delete the web version of a PDF."""
from __future__ import annotations

from typing import get_args
from collections import Counter
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from ..saving.two_editors import ask_before_overwriting, changed_since_opened
from .language_tag import LanguageTag
from ..db.rows import Conn, Row, returned_row
from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..auth.sessions import require_permission
from ..values.civic_time import city_today
from ..db import pool
from ..values.field_errors import REQUIRED, field_error
from ..storage import document_bucket
from ..pdf.access import require_document_staff
from . import stored_files
from .companions import NO_WEB_VERSION, can_be_web_only
from ..values.dates import long_date
from .remediate import source_gaps
from .safe_html import html_to_plain_text, sanitize_accessible_html
from .status import require_source_permission
from .stored_files import original_bytes, repaired_from
from .stored_source import current_source, stored_source_key, validate_source_type
from .web_versions import TableHeaderCheck, is_unedited_conversion, require_edited
from ..saving.ask_first import ask_first
from ..text.words import counted
from .answers import WebVersionSummaryOut, WebVersionOut
from .values import GenerationMethod, Publication

router = APIRouter(prefix="/api/pdf", tags=["pdf"])

_VALID_METHODS = get_args(GenerationMethod)
_VALID_PUBLICATIONS = get_args(Publication)
_MAX_HTML_BYTES = 1024 * 1024  # 1 MiB per companion
_MAX_NOTES = 50
_MAX_NEW_NOTE = 500
_MAX_KEPT_NOTE = 600  # a stored note also carries its date, and a reviewer's note its label
_REQUIRED_CHECKLIST_KEYS = (
    "numbers_dates_checked",
    "headings_tables_order_checked",
    "alt_text_checked",
)
_SOURCE_CHANGED = "The PDF was replaced after this web version was made. Convert the current file and review the result."


def _row_to_companion(row: Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "source_type": row["source_type"],
        "source_id": row["source_id"],
        "source_object_key": row["source_object_key"],
        "source_sha256": row["source_sha256"],
        "source_page_count": row["source_page_count"],
        "title": row["title"],
        "language": row["language"],
        "html_content": row["html_content"],
        "plain_text": row["plain_text"],
        "generation_method": row["generation_method"],
        "used_ocr": bool(row["used_ocr"]),
        "ai_model": row["ai_model"],
        "review_notes": list(row["review_notes"]) if isinstance(row["review_notes"], list) else [],
        "status": row["status"],
        "reviewed_by": row["reviewed_by"],
        "reviewed_at": row["reviewed_at"].isoformat() if row["reviewed_at"] else None,
        "published_at": row["published_at"].isoformat() if row["published_at"] else None,
        "created_by": row["created_by"],
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
        "publication": row["publication"],
        "keep_pdf_reason": row["keep_pdf_reason"],
        "gaps": list(row["gaps"]) if isinstance(row["gaps"], list) else [],
    }


_COMPANION_COLS = (
    "id, source_type, source_id, source_object_key, source_sha256, source_page_count, "
    "title, language, html_content, plain_text, generation_method, used_ocr, ai_model, "
    "review_notes, status, reviewed_by, reviewed_at, published_at, created_by, created_at, updated_at, "
    "publication, keep_pdf_reason, gaps"
)


def _companion_view(conn: Conn, row: Row) -> dict[str, Any]:
    """A web version for staff, with what the automatic conversion warned about."""
    st, sid = row["source_type"], row["source_id"]
    latest = conn.execute(
        "SELECT warnings FROM pdf_conversions WHERE source_type = %s AND source_id = %s AND source_sha256 = ANY(%s) "
        "ORDER BY created_at DESC LIMIT 1",
        (st, sid, _same_document(conn, st, sid, row["source_sha256"])),
    ).fetchone()
    return {
        **_row_to_companion(row),
        "conversion_warnings": list(latest["warnings"]) if latest else [],
        "is_unedited_conversion": is_unedited_conversion(conn, st, sid, row["html_content"]),
        # Set by get_companion for a version that is out of date only because its PDF was repaired
        "repaired_source_sha256": "",
    }


def _same_document(conn: Conn, source_type: str, source_id: int, sha256: str) -> list[str]:
    """The hashes of this file and of those it was repaired from."""
    return [sha256, *(r["sha256"] for r in repaired_from(conn, source_type, source_id, sha256))]


class CompanionUpsertIn(BaseModel):
    title: str = Field("", max_length=240)
    language: LanguageTag = "en-US"
    html_content: str = Field(..., min_length=1, max_length=_MAX_HTML_BYTES)
    source_object_key: str = Field("", max_length=500)  # ignored: the server records the stored file's own key
    source_sha256: str = Field("", max_length=128)  # hash of the file the HTML was made from, checked against the stored one
    source_page_count: int = Field(0, ge=0, le=5000)
    generation_method: str = Field("manual", max_length=32)
    used_ocr: bool = False
    ai_model: str = Field("", max_length=120)
    # Left out, the notes already kept with the version stay; an empty list clears them
    review_notes: list[Annotated[str, Field(max_length=_MAX_KEPT_NOTE)]] | None = Field(None, max_length=_MAX_NOTES)


def _dated(conn: Conn, notes: list[str]) -> list[str]:
    """New notes, each led by the city's date."""
    today = long_date(city_today(conn))
    return [f"{today}: {note}" for note in notes]


def _notes_to_store(conn: Conn, source_type: str, source_id: int, sent: list[str]) -> list[str]:
    """The notes sent with a draft. One already kept with the version stays as it is; a new one is dated."""
    row = conn.execute(
        "SELECT review_notes FROM accessible_html_companions WHERE source_type = %s AND source_id = %s",
        (source_type, source_id),
    ).fetchone()
    kept = Counter(row["review_notes"] if row else [])
    notes = []
    for note in filter(None, (n.strip() for n in sent)):
        if kept[note]:
            kept[note] -= 1
        elif len(note) > _MAX_NEW_NOTE:
            raise field_error(f"Keep each new note to {_MAX_NEW_NOTE} characters or fewer.", "review_notes")
        else:
            [note] = _dated(conn, [note])
        notes.append(note)
    return notes


@router.get("/companions/{source_type}/{source_id}", response_model=WebVersionOut, response_model_exclude_unset=True)
def get_companion(
    source_type: str,
    source_id: int,
    user: dict = Depends(require_document_staff),
):
    st = validate_source_type(source_type)
    require_source_permission(user, st)
    with pool.connection() as conn:
        row = conn.execute(
            f"SELECT {_COMPANION_COLS} FROM accessible_html_companions WHERE source_type = %s AND source_id = %s",
            (st, source_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=NO_WEB_VERSION)
        view = _companion_view(conn, row)
    if row["status"] == "stale":
        view["repaired_source_sha256"] = _repaired_source(st, source_id, row["source_sha256"])
    return view


def _repaired_source(source_type: str, source_id: int, made_from: str) -> str:
    """The hash of the stored PDF when it is a repair of the file with this hash, so the text is still the same; or ""."""
    try:
        _, current = current_source(source_type, source_id)
    except HTTPException:
        return ""  # no file is stored any more
    with pool.connection() as conn:
        same = _same_document(conn, source_type, source_id, current)
    return current if made_from and made_from in same else ""


@router.put("/companions/{source_type}/{source_id}", response_model=WebVersionOut, response_model_exclude_unset=True)
def upsert_companion_draft(
    source_type: str,
    source_id: int,
    body: CompanionUpsertIn,
    user: dict = Depends(require_document_staff),
):
    require_not_demo_mode("Saving web versions")
    st = validate_source_type(source_type)
    require_source_permission(user, st)
    if not body.language:
        raise field_error(REQUIRED, "language")
    method = body.generation_method if body.generation_method in _VALID_METHODS else "manual"
    safe_html = sanitize_accessible_html(body.html_content)
    if not safe_html or not (html_to_plain_text(safe_html) or "<img " in safe_html):
        raise HTTPException(status_code=400, detail="The web version is empty once unsafe HTML is removed")
    if len(safe_html.encode("utf-8")) > _MAX_HTML_BYTES:
        raise HTTPException(status_code=413, detail="The web version is larger than 1 MB")
    plain = html_to_plain_text(safe_html)
    source_key, source_hash = current_source(st, source_id)
    if body.source_sha256.strip() not in ("", source_hash):
        raise HTTPException(status_code=409, detail=_SOURCE_CHANGED)
    gaps = _stored_gaps(st, source_id, source_key, source_hash)

    with pool.connection() as conn:
        if stored_source_key(conn, st, source_id, lock=True) != source_key:
            raise HTTPException(status_code=409, detail=_SOURCE_CHANGED)
        ask_before_overwriting(
            conn, "accessible_html_companions", {"html_content": safe_html, "title": body.title},
            {"source_type": st, "source_id": source_id}, logged=(st, source_id),
        )
        notes = None if body.review_notes is None else _notes_to_store(conn, st, source_id, body.review_notes)
        converted_with_ocr = conn.execute(
            "SELECT 1 FROM pdf_conversions WHERE source_type = %s AND source_id = %s AND source_sha256 = ANY(%s) AND used_ocr",
            (st, source_id, _same_document(conn, st, source_id, source_hash)),
        ).fetchone()
        row = returned_row(conn.execute(
            "INSERT INTO accessible_html_companions "
            "(source_type, source_id, source_object_key, source_sha256, source_page_count, "
            " title, language, html_content, plain_text, generation_method, used_ocr, ai_model, "
            " review_notes, status, created_by, gaps) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'draft', %s, %s) "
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
            "  review_notes = COALESCE(%s, accessible_html_companions.review_notes), "
            "  status = 'draft', "
            "  gaps = EXCLUDED.gaps, "
            "  updated_at = now() "
            f"RETURNING {_COMPANION_COLS}",
            (
                st, source_id, source_key, source_hash,
                int(body.source_page_count), body.title.strip(), body.language,
                safe_html, plain, method, bool(body.used_ocr or converted_with_ocr), body.ai_model.strip(),
                Jsonb(notes or []), user["username"], Jsonb(gaps),
                None if notes is None else Jsonb(notes),
            ),
        ))
        view = _companion_view(conn, row)
        record_audit(user["username"], "pdf.companion_save", st, str(source_id), f"Saved a draft web version of {st} #{source_id}", conn=conn)
    return view


def _stored_gaps(source_type: str, source_id: int, object_key: str, sha256: str) -> list[dict[str, str]]:
    """What did not convert. Read from the file as received: a repaired scan no longer looks like one."""
    original = original_bytes(source_type, source_id, sha256)
    return source_gaps(original or stored_files.read_bounded_storage_pdf(document_bucket(), object_key))


class CompanionApproveIn(BaseModel):
    numbers_dates_checked: bool = False
    headings_tables_order_checked: bool = False
    alt_text_checked: bool = False
    visual_keyboard_checked: bool = False
    review_note: str = Field("", max_length=500)
    # "web_only" makes the web page the public document and keeps the PDF for staff and on request
    publication: str = Field("alongside", max_length=16)
    keep_pdf_reason: str = Field("", max_length=500)
    resolved_gaps: list[Annotated[str, Field(max_length=80)]] = Field(default_factory=list, max_length=2000)


def _checklist_notes(body: CompanionApproveIn) -> list[str]:
    """What the reviewer confirmed, for the notes of the version. Refuses an unfinished checklist."""
    missing = [
        k for k in _REQUIRED_CHECKLIST_KEYS
        if not bool(getattr(body, k, False))
    ]
    if missing:
        raise HTTPException(
            status_code=400,
            detail="Please complete the required human QA checklist before approving: " + ", ".join(missing),
        )
    notes = ["Checklist verified: numbers/dates, headings/tables order, alt text"]
    if body.visual_keyboard_checked:
        notes.append("Spot-checked visually / with keyboard navigation")
    if body.review_note.strip():
        notes.append(f"Reviewer note: {body.review_note.strip()}")
    return notes


def _publication_choice(body: CompanionApproveIn, source_type: str) -> tuple[str, str]:
    """Whether the PDF stays public beside the web page, and the recorded reason when it does."""
    publication = body.publication.strip().lower()
    if publication not in _VALID_PUBLICATIONS:
        raise HTTPException(status_code=400, detail="publication must be 'web_only' or 'alongside'")
    keep_reason = body.keep_pdf_reason.strip()
    if publication == "web_only":
        if not can_be_web_only(source_type):
            raise HTTPException(
                status_code=400,
                detail="The PDF cannot be retired for this kind of document yet. Publish both and record why the PDF stays.",
            )
        keep_reason = ""
    elif len(keep_reason) < 8:
        raise HTTPException(
            status_code=400,
            detail=(
                "Record why the PDF stays public (a technical or legal limitation, at least 8 characters), "
                "or publish the web page and retire the PDF."
            ),
        )
    return publication, keep_reason


def _require_same_version(conn: Conn, existing: Row, source_type: str, source_id: int, unchanged: bool) -> None:
    """Refuse when the PDF or the text changed since the reviewer read them. A replaced PDF marks the version stale."""
    if not unchanged:
        conn.execute(
            "UPDATE accessible_html_companions SET status = 'stale', updated_at = now() "
            "WHERE source_type = %s AND source_id = %s AND status IN ('approved', 'draft')",
            (source_type, source_id),
        )
        conn.commit()
        raise HTTPException(status_code=409, detail=_SOURCE_CHANGED)
    if changed_since_opened(existing):
        raise HTTPException(
            status_code=409,
            detail="Someone saved a newer version while you were reviewing. Open it again and review the new text.",
        )


def _require_content_handled(existing: Row, resolved_gaps: list[str]) -> None:
    """Refuse while something that did not convert is open, or a table has no header cells."""
    open_gaps = [g for g in (existing["gaps"] or []) if g.get("id") not in set(resolved_gaps)]
    if open_gaps:
        raise HTTPException(
            status_code=400,
            detail="Some content did not convert. Handle each item before approving: "
            + " ".join(g.get("message", "") for g in open_gaps[:5])
            + (f" (and {len(open_gaps) - 5} more)" if len(open_gaps) > 5 else ""),
        )
    tables = TableHeaderCheck()
    tables.feed(existing["html_content"] or "")
    if tables.missing:
        raise HTTPException(
            status_code=400,
            detail=f"{counted(tables.missing, 'table in the web version has', 'tables in the web version have')} no header cells. Change the header cells to <th> and save.",
        )


@router.post(
    "/companions/{source_type}/{source_id}/approve", response_model=WebVersionOut, response_model_exclude_unset=True,
)
def approve_companion(
    source_type: str,
    source_id: int,
    body: CompanionApproveIn,
    user: dict = Depends(require_document_staff),
):
    require_not_demo_mode("Approving web versions")
    st = validate_source_type(source_type)
    require_source_permission(user, st)
    checklist_notes = _checklist_notes(body)
    publication, keep_reason = _publication_choice(body, st)

    source_key, source_hash = current_source(st, source_id)
    with pool.connection() as conn:
        unchanged = stored_source_key(conn, st, source_id, lock=True) == source_key
        existing = conn.execute(
            "SELECT title, language, review_notes, source_sha256, gaps, html_content FROM accessible_html_companions "
            "WHERE source_type = %s AND source_id = %s FOR UPDATE",
            (st, source_id),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail=NO_WEB_VERSION)
        current = unchanged and existing["source_sha256"] == source_hash
        _require_same_version(conn, existing, st, source_id, current)
        require_edited(conn, existing, st, source_id)
        _require_content_handled(existing, body.resolved_gaps)
        if existing["gaps"]:
            checklist_notes.append(f"Confirmed {counted(len(existing['gaps']), 'item')} that did not convert as handled")
        merged_notes = list(existing["review_notes"]) if isinstance(existing["review_notes"], list) else []
        merged_notes.extend(_dated(conn, checklist_notes))
        merged_notes = merged_notes[-_MAX_NOTES:]
        row = returned_row(conn.execute(
            "UPDATE accessible_html_companions "
            "SET status = 'approved', review_notes = %s, reviewed_by = %s, reviewed_at = now(), "
            "    published_at = COALESCE(published_at, now()), updated_at = now(), publication = %s, keep_pdf_reason = %s "
            "WHERE source_type = %s AND source_id = %s "
            f"RETURNING {_COMPANION_COLS}",
            (Jsonb(merged_notes), user["username"], publication, keep_reason, st, source_id),
        ))
        view = _companion_view(conn, row)
        record_audit(user["username"], "pdf.companion_approve", st, str(source_id), f"Approved the web version of {st} #{source_id}", conn=conn)
    return view


@router.post(
    "/companions/{source_type}/{source_id}/unpublish", response_model=WebVersionOut, response_model_exclude_unset=True,
)
def unpublish_companion(source_type: str, source_id: int, user: dict = Depends(require_document_staff)):
    """Take a web version offline and keep it as a draft. A PDF it had replaced is public again."""
    require_not_demo_mode("Unpublishing web versions")
    st = validate_source_type(source_type)
    require_source_permission(user, st)
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE accessible_html_companions "
            "SET status = CASE WHEN status = 'approved' THEN 'draft' ELSE status END, published_at = NULL, updated_at = now() "
            "WHERE source_type = %s AND source_id = %s AND (status = 'approved' OR published_at IS NOT NULL) "
            f"RETURNING {_COMPANION_COLS}",
            (st, source_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=409, detail="This document has no published web version")
        view = _companion_view(conn, row)
        record_audit(user["username"], "pdf.companion_unpublish", st, str(source_id), f"Unpublished the web version of {st} #{source_id}", conn=conn)
    return view


@router.delete(
    "/companions/{source_type}/{source_id}",
    response_model=WebVersionSummaryOut, response_model_exclude_unset=True,
)
def delete_companion(
    source_type: str,
    source_id: int,
    user: dict = Depends(require_permission("settings.manage")),
):
    require_not_demo_mode("Deleting web versions")
    st = validate_source_type(source_type)
    require_source_permission(user, st)
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM accessible_html_companions WHERE source_type = %s AND source_id = %s RETURNING id",
            (st, source_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=NO_WEB_VERSION)
        # Asked once it is known that there is one. The question takes back the deletion.
        ask_first(
            "delete_web_version", "Delete this web version?", button="Delete Web Version", danger=True,
            because="Residents can no longer open it, and its text is lost. This cannot be undone.",
        )
        record_audit(user["username"], "pdf.companion_delete", st, str(source_id), f"Deleted the web version of {st} #{source_id}", conn=conn)
    return {"deleted": True, "source_type": st, "source_id": source_id}
