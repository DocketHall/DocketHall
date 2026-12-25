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

"""Web versions of stored PDFs, the staff review before they are published, exemptions, and requests from residents."""
from __future__ import annotations

from functools import lru_cache
from datetime import UTC, date, datetime, time, timedelta, tzinfo
import hashlib
import html
from html.parser import HTMLParser
import logging
import re
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse
from psycopg import sql
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from ..paging import PAGE_SIZE, Limit, Offset, cut_page
from ..rows import Conn, Cursor, Row, returned_row
from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..auth.roles import has_permission
from ..auth.sessions import require_permission
from ..civic_time import city_timezone, city_today, is_business_day
from ..db import pool
from ..email_addresses import validate_optional_email
from ..field_errors import field_error
from ..phone_numbers import PHONE_ERROR, validate_optional_phone
from ..notification_items import snippet
from .status import (
    DEFAULT_COMPLIANCE_DATE,
    _CONTACT_KEYS,
    compliance_date,
    get_accessibility_contact,
    mark_companion_stale_if_changed,  # noqa: F401
    require_source_permission,
    setup_warnings,
    source_types_for,
)
from .remediate import (
    check_stored_document,
    is_key_in_current_tenant,
    original_bytes,
    repaired_from,
    resolve_single_target,
    source_gaps,
    stored_pdf_kind,
)
from .safe_html import TAG_STRIP_RE, conversion_fingerprint, html_to_plain_text, sanitize_accessible_html
from ..storage import document_bucket
from .. import mail, registry
from ..pdf import check as pdf_check
from ..pdf.access import require_document_staff, require_pdf_tools
from . import remediate as pdf_remediate
from ..pdf.check import OFFICE_EXTENSIONS, check_office_compliance
from .models import (
    AccessibilityContactOut,
    ArchiveOut,
    PublicCompanionOut,
    PublicCompanionsOut,
    RemediationRequestReceiptOut,
)
from ..registry import find_stored_pdf_kind, is_public_card_enabled, stored_pdf_kinds

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/pdf", tags=["pdf"])

_VALID_METHODS = ("ocr_deterministic", "ai_draft", "manual")
_VALID_TRIAGE_STATUSES = ("active", "archive_candidate", "archived_exempt")
_VALID_REQUEST_STATUSES = ("open", "in_progress", "fulfilled", "declined")
_VALID_POLICIES = ("advisory", "strict")
_MAX_HTML_BYTES = 1024 * 1024  # 1 MiB per companion
# A language tag such as en, es or zh-Hant. A screen reader ignores a name such as "English".
_LANGUAGE_RE = re.compile(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{1,8})*")
# What the conversion writes where it could not carry something over, which a person has to replace
_UNFINISHED_TEXT = ("Image not copied: no description", "The text on this page could not be read.")
_VALID_PUBLICATIONS = ("alongside", "web_only")
# What must each be confirmed before an exemption is recorded. The first two are 28 CFR 35.104
# (archived web content), the last is 35.201 (preexisting documents). The date rule applies to both.
_EXEMPTION_CONDITIONS: dict[str, tuple[str, ...]] = {
    "archived_web": ("kept_for_reference", "unchanged_since_archiving"),
    "preexisting_document": ("posted_before_compliance_date", "not_in_current_use"),
}
_MAX_CONFIRMATIONS_PER_ADDRESS_PER_DAY = 3
_REQUIRED_CHECKLIST_KEYS = (
    "numbers_dates_checked",
    "headings_tables_order_checked",
    "alt_text_checked",
)


def _stored_source_key(conn: Conn, source_type: str, source_id: int, lock: bool = False) -> str:
    """Object key of the PDF a companion describes, or '' when no PDF is stored for it."""

    key = stored_pdf_kind(source_type).stored_in.key(conn, source_id, lock="FOR SHARE" if lock else "")
    return key.lstrip("/") if is_key_in_current_tenant(key) else ""


def _hash_stored_pdf(object_key: str) -> str:
    return hashlib.sha256(pdf_remediate.read_bounded_storage_pdf(document_bucket(), object_key)).hexdigest()


def _current_source(source_type: str, source_id: int) -> tuple[str, str]:
    """Key and hash of the PDF stored right now for a companion's source."""
    with pool.connection() as conn:
        key = _stored_source_key(conn, source_type, source_id)
    if not key:
        raise HTTPException(status_code=404, detail="There is no stored PDF for this document")
    return key, _hash_stored_pdf(key)


_SOURCE_CHANGED = "The PDF was replaced after this web version was made. Convert the current file and review the result."
_NO_WEB_VERSION = "There is no web version of this document"


def _get_pdf_settings_row(conn: Conn) -> dict[str, Any]:
    row = conn.execute(
        "SELECT publish_policy, remediation_sla_days, updated_by, updated_at, compliance_date "
        "FROM pdf_accessibility_settings WHERE id = 1"
    ).fetchone()
    if not row:
        return {
            "publish_policy": "strict", "remediation_sla_days": 5, "updated_by": "", "updated_at": None,
            "compliance_date": DEFAULT_COMPLIANCE_DATE.isoformat(),
        }
    return {
        "publish_policy": row["publish_policy"] if row["publish_policy"] in _VALID_POLICIES else "strict",
        "remediation_sla_days": int(row["remediation_sla_days"] or 5),
        "updated_by": row["updated_by"] or "",
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
        "compliance_date": (row["compliance_date"] if len(row) > 4 and row["compliance_date"] else DEFAULT_COMPLIANCE_DATE).isoformat(),
    }


def check_pdf_publish_policy(
    conn: Conn,
    user: dict,
    source_type: str,
    source_id: int,
    *,
    is_tagged: bool,
    override_reason: str = "",
    source_sha256: str = "",
) -> dict[str, Any]:
    """Evaluate strict/advisory tenant publishing policy for an untagged/failing public PDF."""
    settings = _get_pdf_settings_row(conn)
    policy = settings["publish_policy"]
    if is_tagged or policy != "strict":
        return {"allowed": True, "policy": policy, "reason": ""}
    # An approval or exemption covers only the exact bytes it was given for
    if find_stored_pdf_kind(source_type) and source_id > 0 and source_sha256:
        comp = conn.execute(
            "SELECT status, source_sha256 FROM accessible_html_companions WHERE source_type = %s AND source_id = %s",
            (source_type, source_id),
        ).fetchone()
        if comp and comp["status"] == "approved" and comp["source_sha256"] == source_sha256:
            return {"allowed": True, "policy": policy, "reason": "companion_approved"}
        triage = conn.execute(
            "SELECT triage_status, exempt_reason, source_sha256 FROM pdf_triage_status WHERE source_type = %s AND source_id = %s",
            (source_type, source_id),
        ).fetchone()
        if triage and triage["triage_status"] == "archived_exempt" and (triage["exempt_reason"] or "").strip() and triage["source_sha256"] == source_sha256:
            return {"allowed": True, "policy": policy, "reason": "archived_exempt"}
    clean_override = (override_reason if isinstance(override_reason, str) else "").strip()
    if user.get("role") == "admin" and len(clean_override) >= 5:
        return {"allowed": True, "policy": policy, "reason": "admin_override", "override_reason": clean_override}
    return {"allowed": False, "policy": policy, "reason": "failed_checks"}


# What each automatic check means to the person holding the file, and how to correct it, by the check's id.
_PROBLEMS = {
    "encryption": "It is locked with a password or encryption. Save a copy without it.",
    "title": "It has no title of its own. Set one in the document properties.",
    "language": "It does not say which language it is in. Set the document language.",
    "tagged": "It has no tags, the hidden structure that gives a screen reader the headings, lists and reading order. "
              "Export it again as a tagged PDF.",
    "tag_content": "Some of its text or pictures are outside the tags, so a screen reader skips them. Export it again as a tagged PDF.",
    "text": "One or more pages have no text that can be read. They may be scans. Use the original document instead.",
    "alt_text": "Some pictures have no useful description. Add alternative text to each one that says what it shows.",
    "table_headers": "Some tables have no header row. Mark the first row of each table as a header row.",
    "headings": "It has no headings, or a slide has no title. Use heading styles in a document and a title on each slide.",
    "forms": "Some form fields have no label. Add a label to each field.",
    "title_match": "Its title does not match the item you are adding it to. Make sure that it is the right file, and then correct its title.",
    "read": "It could not be opened. Save it again in the original program.",
}


# The same for a warning that the strict policy treats as a failure, where the words above would be wrong
_WARNINGS = {"tag_content": "It is too large to check every page. Split it into smaller files."}


def _problem(check: dict[str, str]) -> str:
    """One failed check in plain words, with the page numbers its detail gives."""
    pages = re.search(r"page\(s\) (\d[\d, -]*)", check["detail"], re.I)
    text = (_WARNINGS.get(check["id"]) if check["status"] == "warn" else None) or _PROBLEMS.get(check["id"]) or check["detail"]
    return f"{text} See page {pages.group(1).strip()}." if pages else text


def _publishes_files(user: dict) -> bool:
    """Whether this person is staff who can put content on the website, unlike a council member with a proposal."""
    return any(has_permission(user, kind.permission) for _, kind in stored_pdf_kinds())


def _other_way_out(user: dict) -> str:
    """What to do with a file that its owner cannot correct."""
    return "or publish the content as a web page" if _publishes_files(user) else "or send it to the clerk, who can help"


def _upload_refusal(report: dict[str, Any], user: dict) -> str:
    """Why a file was not accepted and what to do next, for the person who uploaded it.

    An administrator may accept the file anyway. The upload screens recognize that by the words "accessibility checks"
    (web/src/core/usePdfUpload.js), so a refusal that nobody may override must not use them.
    """
    blockers = report.get("strict_blockers", [])
    problems = [_problem(c) for c in report["checks"] if c["status"] == "fail" or c["id"] in blockers]
    last_resort = []
    if user.get("role") == "admin":
        last_resort = ["If it must go out as it is, give a reason of at least 5 characters. The reason is kept in the audit log."]
    elif _publishes_files(user):
        last_resort = ["If it must go out as it is, ask an administrator to upload it."]
    return " ".join([
        "This file was not accepted, because it did not pass the accessibility checks and some residents could not read it.",
        *dict.fromkeys(problems),
        f"Correct it in the program that made it and upload it again, {_other_way_out(user)}.",
        *last_resort,
    ])


def enforce_pdf_upload_policy(
    conn: Conn,
    user: dict,
    source_type: str,
    source_id: int,
    pdf_bytes: bytes,
    *,
    filename: str = "",
    override_reason: str = "",
    expected_title: str = "",
) -> dict[str, Any]:
    """Run PDF accessibility checks and enforce tenant strict/advisory policy on upload.

    A file for a saved item is compared with that item's name. Pass ``expected_title`` when it is not saved yet.
    """

    kind = find_stored_pdf_kind(source_type)
    if not expected_title and kind and source_id > 0:
        saved = kind[1].stored_in.find(conn, source_id)
        expected_title = (saved["label"] or "") if saved else ""
    report = pdf_check.check_pdf_compliance(pdf_bytes, filename=filename, expected_title=expected_title)
    res = check_pdf_publish_policy(
        conn,
        user,
        source_type,
        source_id,
        is_tagged=bool(report.get("strict_compliant")),  # a report without it never passes
        override_reason=override_reason,
        source_sha256=hashlib.sha256(pdf_bytes).hexdigest(),
    )
    if not res["allowed"]:
        raise HTTPException(status_code=422, detail=_upload_refusal(report, user))
    if res.get("reason") == "admin_override":
        record_audit(
            user.get("username", "admin"),
            "pdf.accessibility_override",
            source_type,
            str(source_id),
            f"Admin override uploading non-compliant PDF '{filename}': {res['override_reason']}",
            conn=conn,
        )
    return {"policy": res["policy"], "reason": res["reason"], "compliant": bool(report.get("compliant")), "score": report.get("score", 0)}


def enforce_document_upload_policy(
    conn: Conn,
    user: dict,
    source_type: str,
    source_id: int,
    raw: bytes,
    *,
    filename: str,
    override_reason: str = "",
) -> dict[str, Any] | None:
    """Apply the publishing policy to a Word, Excel or PowerPoint upload. Other file types pass."""

    ext = filename[filename.rfind("."):].lower() if "." in filename else ""
    if ext in (".doc", ".xls", ".ppt"):
        raise HTTPException(
            status_code=422,
            detail=f"This is an old type of file ({ext}), which cannot be checked. Save it as {ext}x and upload it again, {_other_way_out(user)}.",
        )
    if ext not in OFFICE_EXTENSIONS:
        return None
    report = check_office_compliance(raw, filename)
    res = check_pdf_publish_policy(
        conn, user, source_type, source_id,
        is_tagged=bool(report["compliant"]),
        override_reason=override_reason,
        source_sha256=hashlib.sha256(raw).hexdigest(),
    )
    if not res["allowed"]:
        raise HTTPException(status_code=422, detail=_upload_refusal(report, user))
    if res.get("reason") == "admin_override":
        record_audit(
            user.get("username", "admin"),
            "pdf.accessibility_override",
            source_type,
            str(source_id),
            f"Admin override uploading non-compliant document '{filename}': {res['override_reason']}",
            conn=conn,
        )
    return {"policy": res["policy"], "reason": res["reason"], "compliant": bool(report["compliant"])}


def web_only_url(conn: Conn, source_type: str, source_id: int) -> str:
    """Address of the web page that replaced this PDF for the public, or '' while the PDF is public."""
    if not _can_be_web_only(source_type):
        return ""
    row = conn.execute(
        "SELECT 1 FROM accessible_html_companions "
        "WHERE source_type = %s AND source_id = %s AND status = 'approved' AND publication = 'web_only'",
        (source_type, source_id),
    ).fetchone()
    return f"/api/pdf/public/companions/{source_type}/{source_id}?format=html" if row else ""


def with_web_version(conn: Conn, source_type: str, source_ids: list[int]) -> set[int]:
    """Which of these files have an approved web version."""
    rows = conn.execute(
        "SELECT source_id FROM accessible_html_companions "
        "WHERE source_type = %s AND status = 'approved' AND source_id = ANY(%s)",
        (source_type, source_ids),
    ).fetchall()
    return {r["source_id"] for r in rows}


def public_file_states(conn: Conn, source_type: str, source_ids: list[int]) -> dict[int, dict[str, Any]]:
    """For public lists: which files have a web version, are web-only, or are archived."""
    out: dict[int, dict[str, Any]] = {sid: {"web_page_url": "", "web_only": False, "archived": False} for sid in source_ids}
    if not source_ids:
        return out
    for r in conn.execute(
        "SELECT source_id, publication FROM accessible_html_companions "
        "WHERE source_type = %s AND status = 'approved' AND source_id = ANY(%s)",
        (source_type, source_ids),
    ).fetchall():
        sid, publication = r["source_id"], r["publication"]
        out[sid]["web_page_url"] = f"/api/pdf/public/companions/{source_type}/{sid}?format=html"
        out[sid]["web_only"] = publication == "web_only" and _can_be_web_only(source_type)
    for r in conn.execute(
        "SELECT source_id FROM pdf_triage_status WHERE source_type = %s AND source_id = ANY(%s) "
        "AND triage_status = 'archived_exempt' AND exemption_type <> ''",
        (source_type, source_ids),
    ).fetchall():
        out[r["source_id"]]["archived"] = True
    return out


def add_business_days(start: datetime, days: int) -> datetime:
    """The end of the ``days``-th business day after ``start``: not a weekend and not a federal holiday."""
    day = start.date()
    while days > 0:
        day += timedelta(days=1)
        if is_business_day(day):
            days -= 1
    return datetime.combine(day, time(23, 59), tzinfo=start.tzinfo)


def _can_be_web_only(source_type: str) -> bool:
    found = find_stored_pdf_kind(source_type)
    return bool(found and found[1].can_be_web_only)


def _validate_source_type(source_type: str) -> str:
    st = (source_type or "").strip().lower()
    if not find_stored_pdf_kind(st):
        raise HTTPException(status_code=400, detail="Unsupported PDF source type")
    return st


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
        "is_unedited_conversion": _is_unedited_conversion(conn, st, sid, row["html_content"]),
        # Set by get_companion for a version that is out of date only because its PDF was repaired
        "repaired_source_sha256": "",
    }


def _same_document(conn: Conn, source_type: str, source_id: int, sha256: str) -> list[str]:
    """The hashes of this file and of those it was repaired from."""
    return [sha256, *(r["sha256"] for r in repaired_from(conn, source_type, source_id, sha256))]


def _is_unedited_conversion(conn: Conn, source_type: str, source_id: int, html_content: str) -> bool:
    """Whether this reads the same as what the automatic conversion produced."""
    # The first hash is what conversions recorded before they kept a fingerprint of the content
    hashes = [hashlib.sha256(html_content.encode("utf-8")).hexdigest(), conversion_fingerprint(html_content)]
    return conn.execute(
        "SELECT 1 FROM pdf_conversions WHERE source_type = %s AND source_id = %s AND html_sha256 = ANY(%s)",
        (source_type, source_id, hashes),
    ).fetchone() is not None


def _require_edited(conn: Conn, companion: Row, source_type: str, source_id: int) -> None:
    if _is_unedited_conversion(conn, source_type, source_id, companion["html_content"]):
        raise HTTPException(
            status_code=400,
            detail=(
                "This web version reads the same as what the automatic conversion produced. "
                "Compare it with the PDF, correct it and save it before you approve it."
            ),
        )


def _require_finished(companion: Row) -> None:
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




@router.get("/companions/{source_type}/{source_id}")
def get_companion(
    source_type: str,
    source_id: int,
    user: dict = Depends(require_document_staff),
):
    st = _validate_source_type(source_type)
    require_source_permission(user, st)
    with pool.connection() as conn:
        row = conn.execute(
            f"SELECT {_COMPANION_COLS} FROM accessible_html_companions WHERE source_type = %s AND source_id = %s",
            (st, source_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=_NO_WEB_VERSION)
        view = _companion_view(conn, row)
    if row["status"] == "stale":
        view["repaired_source_sha256"] = _repaired_source(st, source_id, row["source_sha256"])
    return view


def _repaired_source(source_type: str, source_id: int, made_from: str) -> str:
    """The hash of the stored PDF when it is a repair of the file with this hash, so the text is still the same; or ""."""
    try:
        _, current = _current_source(source_type, source_id)
    except HTTPException:
        return ""  # no file is stored any more
    with pool.connection() as conn:
        same = _same_document(conn, source_type, source_id, current)
    return current if made_from and made_from in same else ""


@router.put("/companions/{source_type}/{source_id}")
def upsert_companion_draft(
    source_type: str,
    source_id: int,
    body: CompanionUpsertIn,
    user: dict = Depends(require_document_staff),
):
    require_not_demo_mode("Saving web versions")
    st = _validate_source_type(source_type)
    require_source_permission(user, st)
    language = body.language.strip().replace("_", "-")
    if not _LANGUAGE_RE.fullmatch(language):
        raise field_error("Enter the language of the document, for example en or es.", "language")
    method = body.generation_method if body.generation_method in _VALID_METHODS else "manual"
    safe_html = sanitize_accessible_html(body.html_content)
    if not safe_html or not (html_to_plain_text(safe_html) or "<img " in safe_html):
        raise HTTPException(status_code=400, detail="The web version is empty once unsafe HTML is removed")
    if len(safe_html.encode("utf-8")) > _MAX_HTML_BYTES:
        raise HTTPException(status_code=413, detail="The web version is larger than 1 MB")
    plain = html_to_plain_text(safe_html)
    notes = [str(n).strip()[:500] for n in body.review_notes if str(n).strip()][:50]
    source_key, source_hash = _current_source(st, source_id)
    if body.source_sha256.strip() not in ("", source_hash):
        raise HTTPException(status_code=409, detail=_SOURCE_CHANGED)
    gaps = _stored_gaps(st, source_id, source_key, source_hash)

    with pool.connection() as conn:
        if _stored_source_key(conn, st, source_id, lock=True) != source_key:
            raise HTTPException(status_code=409, detail=_SOURCE_CHANGED)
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
            "  review_notes = EXCLUDED.review_notes, "
            "  status = 'draft', "
            "  gaps = EXCLUDED.gaps, "
            "  updated_at = now() "
            f"RETURNING {_COMPANION_COLS}",
            (
                st, source_id, source_key, source_hash,
                int(body.source_page_count), body.title.strip(), language,
                safe_html, plain, method, bool(body.used_ocr or converted_with_ocr), body.ai_model.strip(),
                Jsonb(notes), user["username"], Jsonb(gaps),
            ),
        ))
        view = _companion_view(conn, row)
    record_audit(user["username"], "pdf.companion_save", st, str(source_id), f"Saved a draft web version of {st} #{source_id}")
    return view


def _stored_gaps(source_type: str, source_id: int, object_key: str, sha256: str) -> list[dict[str, str]]:
    """What did not convert. Read from the file as received: a repaired scan no longer looks like one."""
    original = original_bytes(source_type, source_id, sha256)
    return source_gaps(original or pdf_remediate.read_bounded_storage_pdf(document_bucket(), object_key))


class _TableHeaderCheck(HTMLParser):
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


class CompanionApproveIn(BaseModel):
    numbers_dates_checked: bool = False
    headings_tables_order_checked: bool = False
    alt_text_checked: bool = False
    visual_keyboard_checked: bool = False
    review_note: str = Field("", max_length=500)
    # The updated_at of the version the reviewer read
    expected_updated_at: str = Field("", max_length=64)
    # "web_only" makes the web page the public document and keeps the PDF for staff and on request
    publication: str = Field("alongside", max_length=16)
    keep_pdf_reason: str = Field("", max_length=500)
    resolved_gaps: list[Annotated[str, Field(max_length=80)]] = Field(default_factory=list, max_length=2000)


@router.post("/companions/{source_type}/{source_id}/approve")
def approve_companion(  # noqa: C901, PLR0912, PLR0915
    source_type: str,
    source_id: int,
    body: CompanionApproveIn,
    user: dict = Depends(require_document_staff),
):
    require_not_demo_mode("Approving web versions")
    st = _validate_source_type(source_type)
    require_source_permission(user, st)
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
    publication = body.publication.strip().lower()
    if publication not in _VALID_PUBLICATIONS:
        raise HTTPException(status_code=400, detail="publication must be 'web_only' or 'alongside'")
    keep_reason = body.keep_pdf_reason.strip()
    if publication == "web_only":
        if not _can_be_web_only(st):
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
    checklist_notes.append("Checklist verified: numbers/dates, headings/tables order, alt text")
    if body.visual_keyboard_checked:
        checklist_notes.append("Spot-checked visually / with keyboard navigation")
    if body.review_note.strip():
        checklist_notes.append(f"Reviewer note: {body.review_note.strip()}")

    source_key, source_hash = _current_source(st, source_id)
    with pool.connection() as conn:
        unchanged = _stored_source_key(conn, st, source_id, lock=True) == source_key
        existing = conn.execute(
            "SELECT title, review_notes, source_sha256, updated_at, gaps, html_content FROM accessible_html_companions "
            "WHERE source_type = %s AND source_id = %s FOR UPDATE",
            (st, source_id),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail=_NO_WEB_VERSION)
        if not unchanged or existing["source_sha256"] != source_hash:
            conn.execute(
                "UPDATE accessible_html_companions SET status = 'stale', updated_at = now() "
                "WHERE source_type = %s AND source_id = %s AND status IN ('approved', 'draft')",
                (st, source_id),
            )
            conn.commit()
            raise HTTPException(status_code=409, detail=_SOURCE_CHANGED)
        if body.expected_updated_at and body.expected_updated_at != existing["updated_at"].isoformat():
            raise HTTPException(
                status_code=409,
                detail="Someone saved a newer version while you were reviewing. Open it again and review the new text.",
            )
        _require_edited(conn, existing, st, source_id)
        _require_finished(existing)
        open_gaps = [g for g in (existing["gaps"] or []) if g.get("id") not in set(body.resolved_gaps)]
        if open_gaps:
            raise HTTPException(
                status_code=400,
                detail="Some content did not convert. Handle each item before approving: "
                + " ".join(g.get("message", "") for g in open_gaps[:5])
                + (f" (and {len(open_gaps) - 5} more)" if len(open_gaps) > 5 else ""),
            )
        tables = _TableHeaderCheck()
        tables.feed(existing["html_content"] or "")
        if tables.missing:
            raise HTTPException(
                status_code=400,
                detail=f"{tables.missing} table(s) in the web version have no header cells. Change the header cells to <th> and save.",
            )
        if existing["gaps"]:
            checklist_notes.append(f"Confirmed {len(existing['gaps'])} item(s) that did not convert were handled")
        merged_notes = list(existing["review_notes"]) if isinstance(existing["review_notes"], list) else []
        merged_notes.extend(checklist_notes)
        merged_notes = merged_notes[-50:]
        row = returned_row(conn.execute(
            "UPDATE accessible_html_companions "
            "SET status = 'approved', review_notes = %s, reviewed_by = %s, reviewed_at = now(), "
            "    published_at = COALESCE(published_at, now()), updated_at = now(), publication = %s, keep_pdf_reason = %s "
            "WHERE source_type = %s AND source_id = %s "
            f"RETURNING {_COMPANION_COLS}",
            (Jsonb(merged_notes), user["username"], publication, keep_reason, st, source_id),
        ))
        view = _companion_view(conn, row)
    record_audit(user["username"], "pdf.companion_approve", st, str(source_id), f"Approved the web version of {st} #{source_id}")
    return view


@router.post("/companions/{source_type}/{source_id}/unpublish")
def unpublish_companion(source_type: str, source_id: int, user: dict = Depends(require_document_staff)):
    """Take a web version offline and keep it as a draft. A PDF it had replaced is public again."""
    require_not_demo_mode("Unpublishing web versions")
    st = _validate_source_type(source_type)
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
    record_audit(user["username"], "pdf.companion_unpublish", st, str(source_id), f"Unpublished the web version of {st} #{source_id}")
    return view


def _long_date(day: date) -> str:
    return f"{day:%B} {day.day}, {day.year}"


class TriageUpdateIn(BaseModel):
    triage_status: str = Field(..., max_length=32)
    exempt_reason: str = Field("", max_length=500)
    source_sha256: str = Field("", max_length=128)  # ignored: the server hashes the stored file
    exemption_type: str = Field("", max_length=32)
    document_date: str = Field("", max_length=10)
    conditions: dict[str, bool] = Field(default_factory=dict, max_length=10)


@router.put("/triage/{source_type}/{source_id}")
def upsert_pdf_triage(
    source_type: str,
    source_id: int,
    body: TriageUpdateIn,
    user: dict = Depends(require_document_staff),
):
    require_not_demo_mode("Updating PDF triage status")
    st = _validate_source_type(source_type)
    require_source_permission(user, st)
    triage_status = (body.triage_status or "").strip().lower()
    if triage_status not in _VALID_TRIAGE_STATUSES:
        raise HTTPException(status_code=400, detail="Unsupported triage status")
    reason = (body.exempt_reason or "").strip()
    if triage_status == "archived_exempt" and len(reason) < 8:
        raise field_error("Give a reason of at least 8 characters.", "exempt_reason")
    exemption_type, document_date, confirmed, source_hash = "", None, {}, ""
    if triage_status != "archived_exempt":
        reason = ""
    else:
        exemption_type = body.exemption_type.strip().lower()
        if exemption_type not in _EXEMPTION_CONDITIONS:
            raise field_error("Choose which exemption applies.", "exemption_type")
        try:
            document_date = date.fromisoformat(body.document_date.strip())
        except ValueError as exc:
            raise field_error("Enter the date the document was created.", "document_date") from exc
        with pool.connection() as conn:
            limit = compliance_date(conn)
            today = city_today(conn)
            added_at = stored_pdf_kind(st).stored_in.added_at(conn, source_id)
            added_on = added_at.astimezone(city_timezone(conn)).date() if added_at else None
        if document_date >= limit or document_date > today:
            raise field_error(
                f"Only a document created before the compliance date ({_long_date(limit)}) can be exempt. The date cannot be in the future.",
                "document_date",
            )
        if added_on and added_on >= limit:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"This file was added here on {_long_date(added_on)}. Only a file posted before the compliance date "
                    f"({_long_date(limit)}) can be exempt."
                ),
            )
        missing = [k for k in _EXEMPTION_CONDITIONS[exemption_type] if not body.conditions.get(k)]
        if missing:
            raise field_error("Confirm every condition. If one is not true, the document is not exempt.", *missing)
        confirmed = {k: True for k in _EXEMPTION_CONDITIONS[exemption_type]}
        _, source_hash = _current_source(st, source_id)
    with pool.connection() as conn:
        if not _stored_source_key(conn, st, source_id, lock=True):
            raise HTTPException(status_code=404, detail="There is no stored PDF for this document")
        row = returned_row(conn.execute(
            "INSERT INTO pdf_triage_status (source_type, source_id, triage_status, exempt_reason, source_sha256, updated_by, "
            "exemption_type, document_date, conditions) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (source_type, source_id) DO UPDATE SET "
            "  triage_status = EXCLUDED.triage_status, "
            "  exempt_reason = EXCLUDED.exempt_reason, "
            "  source_sha256 = CASE WHEN EXCLUDED.source_sha256 <> '' THEN EXCLUDED.source_sha256 ELSE pdf_triage_status.source_sha256 END, "
            "  exemption_type = EXCLUDED.exemption_type, "
            "  document_date = EXCLUDED.document_date, "
            "  conditions = EXCLUDED.conditions, "
            "  updated_by = EXCLUDED.updated_by, "
            "  updated_at = now() "
            "RETURNING source_type, source_id, triage_status, exempt_reason, source_sha256, updated_by, updated_at",
            (st, source_id, triage_status, reason, source_hash, user["username"],
             exemption_type, document_date, Jsonb(confirmed)),
        ))
    record_audit(
        user["username"],
        "pdf.triage_update",
        st,
        str(source_id),
        f"Set PDF triage status for {st} #{source_id} to {triage_status}" + (f" ({reason[:120]})" if reason else ""),
    )
    return {
        "source_type": row["source_type"],
        "source_id": row["source_id"],
        "triage_status": row["triage_status"],
        "exempt_reason": row["exempt_reason"],
        "source_sha256": row["source_sha256"],
        "updated_by": row["updated_by"],
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
        "exemption_type": exemption_type,
        "document_date": document_date.isoformat() if document_date else "",
        "conditions": confirmed,
    }


class HumanReviewIn(BaseModel):
    note: str = Field("", max_length=500)


@router.post("/reviews/{source_type}/{source_id}")
def record_human_review(
    source_type: str,
    source_id: int,
    body: HumanReviewIn,
    user: dict = Depends(require_document_staff),
):
    """A named person's review of the file stored now. Kept apart from the automatic result."""
    require_not_demo_mode("Recording a document review")
    st = _validate_source_type(source_type)
    require_source_permission(user, st)
    note = body.note.strip()
    if not note:
        raise field_error("Say what you checked and how.", "note")
    report, digest = check_stored_document(st, source_id)
    failed = [c["label"] for c in report["checks"] if c["status"] == "fail"]
    if failed or not digest:
        raise HTTPException(
            status_code=409,
            detail=f"This file still fails automatic checks, so it cannot be marked reviewed. Fix these first: {', '.join(failed)}.",
        )
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO pdf_human_reviews (source_type, source_id, source_sha256, reviewed_by, note) "
            "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (source_type, source_id) DO UPDATE SET "
            "source_sha256 = EXCLUDED.source_sha256, reviewed_by = EXCLUDED.reviewed_by, "
            "note = EXCLUDED.note, reviewed_at = now()",
            (st, source_id, digest, user["username"], note),
        )
    record_audit(user["username"], "pdf.human_review", st, str(source_id), f"Reviewed {st} #{source_id} for accessibility: {note[:200]}")
    return {"source_type": st, "source_id": source_id, "reviewed_by": user["username"]}


@router.delete("/reviews/{source_type}/{source_id}")
def remove_human_review(source_type: str, source_id: int, user: dict = Depends(require_document_staff)):
    """Undo a recorded review."""
    require_not_demo_mode("Removing a document review")
    st = _validate_source_type(source_type)
    require_source_permission(user, st)
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM pdf_human_reviews WHERE source_type = %s AND source_id = %s RETURNING reviewed_by, note", (st, source_id)
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="No review is recorded for this document")
    record_audit(
        user["username"], "pdf.human_review_removed", st, str(source_id),
        f"Removed the review of {st} #{source_id} by {row['reviewed_by']} ({row['note'][:120]})",
    )
    return {"deleted": True, "source_type": st, "source_id": source_id}


class RemediationRequestCreateIn(BaseModel):
    source_type: str = Field("", max_length=64)
    source_id: int | None = None
    document_title: str = Field(..., min_length=1, max_length=240)
    document_url: str = Field("", max_length=500)
    requester_name: str = Field("", max_length=160)
    requester_email: str = Field("", max_length=240)
    requester_phone: str = Field("", max_length=40)
    notes: str = Field("", max_length=1500)


class RemediationRequestUpdateIn(BaseModel):
    status: str = Field(..., max_length=32)
    resolution_note: str = Field("", max_length=1000)


def _row_to_req(r: Row, tz: tzinfo) -> dict[str, Any]:
    """A request as staff see it. ``due_date`` is the day in the city's time zone, not the database's."""
    return {
        "id": r["id"],
        "source_type": r["source_type"],
        "source_id": r["source_id"],
        "document_title": r["document_title"],
        "document_url": r["document_url"],
        "requester_name": r["requester_name"],
        "requester_email": r["requester_email"],
        "notes": r["notes"],
        "status": r["status"],
        "sla_target_days": int(r["sla_target_days"] or 5),
        "due_at": r["due_at"].isoformat() if r["due_at"] else None,
        "due_date": r["due_at"].astimezone(tz).date().isoformat() if r["due_at"] else "",
        "resolution_note": r["resolution_note"],
        "resolved_by": r["resolved_by"],
        "resolved_at": r["resolved_at"].isoformat() if r["resolved_at"] else None,
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        "requester_phone": r["requester_phone"],
    }


_REQ_COLS = (
    "id, source_type, source_id, document_title, document_url, requester_name, requester_email, "
    "notes, status, sla_target_days, due_at, resolution_note, resolved_by, resolved_at, created_at, updated_at, "
    "requester_phone"
)


def _is_reachable(contact: dict[str, Any]) -> bool:
    """Whether the city gave a phone number or email address for accessibility questions."""
    return bool(contact["contact_phone"] or contact["contact_email"])


def _contact_line(contact: dict[str, Any]) -> str:
    parts = [p for p in (contact["contact_name"], contact["contact_title"]) if p]
    who = ", ".join(parts) or "City Hall"
    reach = [p for p in (contact["contact_phone"], contact["contact_email"]) if p]
    return f"{who}: {' or '.join(reach)}" if reach else who


def _request_link(title: str, document_url: str, source_type: str, source_id: int) -> str:
    """Where a resident asks for an accessible version of this document, for a page made here. Not escaped."""
    return "/pages/accessibility-statement?" + urlencode({
        "document": title, "document_url": document_url, "source_type": source_type, "source_id": source_id,
    })


def _send_request_email(email: str, subject: str, body: str, *, conn: Conn | None = None) -> bool:
    return mail.send_direct_email([email], subject, body, conn=conn) > 0


@router.post("/public/remediation-requests", response_model=RemediationRequestReceiptOut, response_model_exclude_unset=True)
def create_public_remediation_request(body: RemediationRequestCreateIn):
    """Public intake for requesting an accessible version of a document."""
    require_not_demo_mode("Submitting accessibility remediation requests")
    st = (body.source_type or "").strip().lower()
    if st and not find_stored_pdf_kind(st):
        st = ""
    doc_url = (body.document_url or "").strip()
    if doc_url and not (doc_url.startswith("/") or doc_url.startswith("http://") or doc_url.startswith("https://")):
        doc_url = ""
    try:
        email = validate_optional_email(body.requester_email)
    except ValueError as exc:
        raise field_error("Enter a valid email address, or leave it empty and give a phone number.", "requester_email") from exc
    try:
        phone = validate_optional_phone(body.requester_phone)
    except ValueError as exc:
        raise field_error(PHONE_ERROR, "requester_phone") from exc
    if not email and not phone:
        raise field_error("Give an email address or a phone number so that we can reply.", "requester_email", "requester_phone")
    with pool.connection() as conn, conn.transaction():
        settings = _get_pdf_settings_row(conn)
        contact = get_accessibility_contact(conn)
        sla_days = max(1, min(30, int(settings["remediation_sla_days"] or 5)))
        tz = city_timezone(conn)
        due = add_business_days(datetime.now(tz), sla_days)
        recent = 0
        if email:
            recent = returned_row(conn.execute(
                "SELECT COUNT(*) FROM pdf_remediation_requests "
                "WHERE LOWER(requester_email) = LOWER(%s) AND created_at > now() - interval '1 day'",
                (email,),
            ))[0]
        row = returned_row(conn.execute(
            "INSERT INTO pdf_remediation_requests "
            "(source_type, source_id, document_title, document_url, requester_name, requester_email, requester_phone, "
            " notes, status, sla_target_days, due_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'open', %s, %s) "
            f"RETURNING {_REQ_COLS}",
            (
                st,
                body.source_id,
                body.document_title.strip(),
                doc_url,
                body.requester_name.strip(),
                email,
                phone,
                body.notes.strip(),
                sla_days,
                due,
            ),
        ))
        due_text = f"{due:%A, %B} {due.day}, {due.year}"
        days_text = f"{sla_days} business day{'' if sla_days == 1 else 's'}"
        emailed = False
        if email and recent < _MAX_CONFIRMATIONS_PER_ADDRESS_PER_DAY:
            # Nothing the sender typed is repeated, so the form cannot be used to send someone else a message
            emailed = _send_request_email(
                email,
                f"We received your accessibility request #{row['id']}",
                f"We received your request for an accessible version of a document. Request number: {row['id']}.\n\n"
                f"We aim to answer by {due_text} ({days_text}, not counting federal holidays)."
                + (f"\n\nQuestions: {_contact_line(contact)}" if _is_reachable(contact) else ""),
                conn=conn,
            )

    message = (
        f"Accessibility request #{row['id']} received. "
        f"We aim to answer by {due_text} ({days_text}, not counting federal holidays)."
    )
    return {
        **_row_to_req(row, tz),
        "message": message,
        "reply_possible": True,
        "confirmation_emailed": emailed,
    }


@router.get("/public/accessibility-contact", response_model=AccessibilityContactOut, response_model_exclude_unset=True)
def public_accessibility_contact():
    """Who to phone or write to about an inaccessible document."""
    with pool.connection() as conn:
        return get_accessibility_contact(conn)


@router.get("/remediation-requests")
def list_remediation_requests(
    response: Response,
    status: Annotated[str, Query(max_length=64)] = "all",
    limit: Limit = PAGE_SIZE,
    offset: Offset = 0,
    _: dict = Depends(require_pdf_tools),
):
    st = (status or "all").strip().lower()
    with pool.connection() as conn:
        if st in _VALID_REQUEST_STATUSES:
            rows = conn.execute(
                f"SELECT {_REQ_COLS} FROM pdf_remediation_requests WHERE status = %s "
                "ORDER BY due_at ASC NULLS LAST, created_at DESC, id DESC LIMIT %s OFFSET %s",
                (st, limit + 1, offset),
            ).fetchall()
        else:
            rows = conn.execute(
                f"SELECT {_REQ_COLS} FROM pdf_remediation_requests "
                "ORDER BY CASE status WHEN 'open' THEN 0 WHEN 'in_progress' THEN 1 ELSE 2 END, "
                "due_at ASC NULLS LAST, created_at DESC, id DESC LIMIT %s OFFSET %s",
                (limit + 1, offset),
            ).fetchall()
        tz = city_timezone(conn)
    return {"items": [_row_to_req(r, tz) for r in cut_page(response, rows, limit, offset)]}


@router.patch("/remediation-requests/{request_id}")
def update_remediation_request(
    request_id: int,
    body: RemediationRequestUpdateIn,
    user: dict = Depends(require_pdf_tools),
):
    require_not_demo_mode("Updating accessibility remediation requests")
    new_status = (body.status or "").strip().lower()
    if new_status not in _VALID_REQUEST_STATUSES:
        raise HTTPException(status_code=400, detail="Unsupported request status")
    is_done = new_status in ("fulfilled", "declined")
    note = body.resolution_note.strip() if "resolution_note" in body.model_fields_set else None
    with pool.connection() as conn, conn.transaction():
        previous = conn.execute(
            "SELECT status FROM pdf_remediation_requests WHERE id = %s FOR UPDATE", (request_id,)
        ).fetchone()
        contact = get_accessibility_contact(conn)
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
        result = _row_to_req(row, city_timezone(conn))
        result["result_emailed"] = False
        if is_done and previous and previous["status"] != new_status and result["requester_email"]:
            outcome = "is ready" if new_status == "fulfilled" else "could not be completed as requested"
            lines = [f"Your accessibility request #{request_id} for \"{result['document_title']}\" {outcome}."]
            if result["resolution_note"]:
                lines.append(result["resolution_note"])
            if _is_reachable(contact):
                lines.append(f"Questions: {_contact_line(contact)}")
            result["result_emailed"] = _send_request_email(
                result["requester_email"], f"Your accessibility request #{request_id}", "\n\n".join(lines),
                conn=conn,
            )
    record_audit(
        user["username"],
        "pdf.remediation_request_update",
        "pdf_remediation_request",
        str(request_id),
        f"Updated PDF accessibility request #{request_id} to {new_status}",
    )
    return result


class PdfAccessibilitySettingsIn(BaseModel):
    publish_policy: str = Field("strict", max_length=32)
    remediation_sla_days: int = Field(5, ge=1, le=30)
    # Left out (None) keeps the stored value
    compliance_date: str | None = Field(None, max_length=10)
    contact_name: str | None = Field(None, max_length=160)
    contact_title: str | None = Field(None, max_length=160)
    contact_phone: str | None = Field(None, max_length=40)
    contact_email: str | None = Field(None, max_length=240)
    remediation_target: str | None = Field(None, max_length=200)


def _settings_view(conn: Conn) -> dict[str, Any]:
    return {**_get_pdf_settings_row(conn), **get_accessibility_contact(conn), "warnings": setup_warnings(conn)}


@router.get("/settings")
def get_pdf_accessibility_settings(
    _: dict = Depends(require_pdf_tools),
):
    with pool.connection() as conn:
        return _settings_view(conn)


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
    changes: dict[str, Any] = {
        key: value.strip() for key in _CONTACT_KEYS if (value := getattr(body, key)) is not None
    }
    if body.compliance_date is not None:
        try:
            changes["compliance_date"] = date.fromisoformat(body.compliance_date.strip())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="compliance_date must be a date (YYYY-MM-DD)") from exc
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
        for key, value in changes.items():
            conn.execute(
                sql.SQL("UPDATE pdf_accessibility_settings SET {} = %s WHERE id = 1").format(sql.Identifier(key)),
                (value,),
            )
        out = _settings_view(conn)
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
    require_not_demo_mode("Deleting web versions")
    st = _validate_source_type(source_type)
    require_source_permission(user, st)
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM accessible_html_companions WHERE source_type = %s AND source_id = %s RETURNING id",
            (st, source_id),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=_NO_WEB_VERSION)
    record_audit(user["username"], "pdf.companion_delete", st, str(source_id), f"Deleted the web version of {st} #{source_id}")
    return {"deleted": True, "source_type": st, "source_id": source_id}


def _is_parent_publicly_visible(conn: Conn, source_type: str, source_id: int) -> bool:
    """Fail-closed check ensuring the source PDF record is currently publicly visible."""

    found = find_stored_pdf_kind(source_type)
    if not found:
        return False
    module_id, kind = found
    if not registry.is_module_enabled(module_id) or not is_public_card_enabled(kind.public_card):
        return False
    return kind.is_public(conn, source_id)


_OUTER_ARTICLE_RE = re.compile(r"^\s*<article[^>]*>(.*)</article>\s*$", re.I | re.S)
_LEADING_H1_RE = re.compile(r"^\s*<h1[^>]*>(.*?)</h1>\s*", re.I | re.S)
_BR_SPLIT_RE = re.compile(r"<br\s*/?>", re.I)
_BULLET_MARKERS = frozenset({"▪", "•", "●", "■", "‣", "⁃"})
_SUB_BULLET_MARKERS = frozenset({"o", "◦", "○", "▫", "□"})
_P_TAG_RE = re.compile(r"<(/?)p(?=[\s>])[^<>]*>", re.I)
# The page has its own h1 and main, and a link or heading with nothing in it has no name
_EMPTY_ELEMENT_RE = re.compile(r"<(a|h[1-6])(?: [^<>]*)?>\s*</\1>", re.I)
_OWN_TAG_RE = re.compile(r"<(/?)(h1|main)(?=[\s>])", re.I)
_TABLE_RE = re.compile(r"<(/?)table(?=[\s>])[^<>]*>", re.I)


def _norm_text(raw: str) -> str:
    return " ".join(html.unescape(TAG_STRIP_RE.sub(" ", raw or "")).split()).lower()


def _is_continuation_line(prev_plain: str, cur_plain: str, open_parens: int) -> bool:
    if not prev_plain or not cur_plain:
        return False
    if cur_plain in _BULLET_MARKERS or cur_plain in _SUB_BULLET_MARKERS:
        return False
    if prev_plain.endswith((",", "-", "–", "—")):
        return True
    return open_parens > 0


def _format_br_paragraph(inner_html: str) -> str:  # noqa: C901, PLR0912, PLR0915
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
        plain = html.unescape(TAG_STRIP_RE.sub("", ln)).strip()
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
        plain = html.unescape(TAG_STRIP_RE.sub("", merged[i])).strip()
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
    body = _EMPTY_ELEMENT_RE.sub("", body)
    body = _OWN_TAG_RE.sub(lambda m: f"<{m.group(1)}{'h2' if m.group(2).lower() == 'h1' else 'div'}", body)
    return _scrollable_tables(_rewrite_paragraphs(body))


def _scrollable_tables(body: str) -> str:
    """A wide table scrolls by itself, with the keyboard too, so that the page fits a narrow screen."""
    depth = 0

    def wrap(tag: re.Match[str]) -> str:
        nonlocal depth
        if tag.group(1):
            depth -= 1
            return tag.group(0) if depth else f"{tag.group(0)}</div>"
        depth += 1
        return tag.group(0) if depth > 1 else f'<div class="table-scroll" tabindex="0">{tag.group(0)}'

    return _TABLE_RE.sub(wrap, body)


def _render_companion_html_page(payload: dict[str, Any]) -> str:
    lang = html.escape(str(payload.get("language") or "en-US"), quote=True)
    raw_title = str(payload.get("title") or "Web version")
    title = html.escape(raw_title)
    safe_body = _clean_companion_body_html(str(payload.get("html_content") or ""), raw_title)
    pages = int(payload.get("source_page_count") or 0)
    meta_parts = []
    if pages:
        meta_parts.append(f"{pages} page(s)")
    if payload.get("used_ocr"):
        meta_parts.append("Text recognized from a scan")
    if payload.get("reviewed_at"):
        meta_parts.append(f"Reviewed {html.escape(str(payload.get('reviewed_date') or payload['reviewed_at'])[:10])}")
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


@router.get("/public/archive", response_model=ArchiveOut, response_model_exclude_unset=True)
def public_document_archive(
    request: Request, response: Response, output_format: str = Query("", alias="format", max_length=16),
    limit: Limit = PAGE_SIZE, offset: Offset = 0,
):
    """Exempt documents, listed in one place clearly marked as an archive."""

    items: list[dict[str, Any]] = []
    with pool.connection() as conn:
        contact = get_accessibility_contact(conn)
        rows = conn.execute(
            "SELECT source_type, source_id, exemption_type, document_date FROM pdf_triage_status "
            "WHERE triage_status = 'archived_exempt' AND exemption_type <> '' "
            "ORDER BY document_date DESC NULLS LAST, source_type, source_id"
        ).fetchall()
        for r in rows:
            st, sid = r["source_type"], r["source_id"]
            kind, made = r["exemption_type"], r["document_date"]
            if not _is_parent_publicly_visible(conn, st, int(sid)):
                continue
            try:
                target = resolve_single_target(conn, st, int(sid))
            except HTTPException:
                continue
            items.append({
                "source_type": st,
                "source_id": int(sid),
                "title": target["default_title"],
                "document_date": made.isoformat() if made else "",
                "exemption_type": kind,
                "label": "Archived document. It may not work with assistive technology.",
                "url": web_only_url(conn, st, int(sid)) or stored_pdf_kind(st).public_url(conn, int(sid)),
            })
    # Paged after the visibility check, so every page but the last is full.
    items = cut_page(response, items[offset:offset + limit + 1], limit, offset)
    accept = (request.headers.get("accept") or "").lower()
    if output_format.lower() == "html" or (output_format.lower() != "json" and "text/html" in accept):
        entries = "".join(
            f'<li><a href="{html.escape(i["url"], quote=True)}">{html.escape(i["title"])}</a> '
            f'({html.escape(i["document_date"])}). {html.escape(i["label"])} '
            f'<a href="{html.escape(_request_link(i["title"], i["url"], i["source_type"], i["source_id"]), quote=True)}">'
            f'Request an accessible version of {html.escape(i["title"])}</a></li>'
            for i in items
        )
        listing = f"<ul>{entries}</ul>" if entries else "<p>There are no archived documents.</p>"
        if response.headers["X-Has-More"] == "true":
            listing += f'<p><a href="?format=html&amp;offset={offset + limit}&amp;limit={limit}">More archived documents</a></p>'
        how_to_ask = "use the request link beside it"
        if _is_reachable(contact):
            how_to_ask += f", or contact {html.escape(_contact_line(contact))}"
        page = _plain_public_page(
            "Document archive",
            "<p>These older documents are kept only for reference and have not been made accessible. "
            f"To get one in a form you can use, {how_to_ask}.</p>{listing}"
            '<p><a href="/">Back to the city portal</a></p>',
        )
        page.headers.update({k: v for k, v in response.headers.items() if k.startswith("x-")})
        return page
    return {"items": items, "contact": contact}


@router.get("/public/companions", response_model=PublicCompanionsOut, response_model_exclude_unset=True)
def list_public_companions(
    response: Response,
    source_type: str = Query("", max_length=200),
):
    """The approved web versions residents may open, those being updated, and archived files, for the links on public pages."""
    requested_types: list[str] = []
    if source_type.strip():
        for raw in source_type.split(","):
            st = raw.strip().lower()
            if not st:
                continue
            if not find_stored_pdf_kind(st):
                raise HTTPException(status_code=400, detail="Unsupported PDF source type")
            if st not in requested_types:
                requested_types.append(st)

    with pool.connection() as conn:
        if requested_types:
            rows = conn.execute(
                "SELECT source_type, source_id, title, status, publication "
                "FROM accessible_html_companions "
                "WHERE (status = 'approved' OR (status = 'stale' AND published_at IS NOT NULL)) AND source_type = ANY(%s) "
                "ORDER BY source_type, source_id",
                (requested_types,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT source_type, source_id, title, status, publication "
                "FROM accessible_html_companions "
                "WHERE status = 'approved' OR (status = 'stale' AND published_at IS NOT NULL) "
                "ORDER BY source_type, source_id"
            ).fetchall()
        visible_items: list[dict[str, Any]] = []
        updating: list[dict[str, Any]] = []
        for r in rows:
            st, sid, title = r["source_type"], r["source_id"], r["title"]
            status, publication = r["status"], r["publication"]
            if _is_parent_publicly_visible(conn, st, int(sid)):
                item = {
                    "source_type": st,
                    "source_id": int(sid),
                    "title": title or "",
                    "url": f"/api/pdf/public/companions/{st}/{int(sid)}",
                }
                if status == "approved":
                    visible_items.append({**item, "web_only": publication == "web_only" and _can_be_web_only(st)})
                else:
                    updating.append({**item, "message": "Accessible version being updated"})
        archived = [
            {"source_type": r["source_type"], "source_id": int(r["source_id"])}
            for r in conn.execute(
                "SELECT source_type, source_id FROM pdf_triage_status "
                "WHERE triage_status = 'archived_exempt' AND exemption_type <> '' AND (%(all)s OR source_type = ANY(%(types)s)) "
                "ORDER BY source_type, source_id",
                {"all": not requested_types, "types": requested_types},
            ).fetchall()
            if _is_parent_publicly_visible(conn, r["source_type"], int(r["source_id"]))
        ]

    response.headers["Cache-Control"] = "public, max-age=30"
    response.headers["Vary"] = "Host"
    return {"items": visible_items, "updating": updating, "archived": archived}


@router.get("/public/companions/{source_type}/{source_id}", response_model=PublicCompanionOut, response_model_exclude_unset=True)
def get_public_companion(
    source_type: str,
    source_id: int,
    request: Request,
    output_format: str = Query("", alias="format", max_length=16),
):
    """An approved web version (HTML for browsers, JSON for API clients)."""
    st = _validate_source_type(source_type)
    with pool.connection() as conn:
        if not _is_parent_publicly_visible(conn, st, source_id):
            raise HTTPException(status_code=404, detail=_NO_WEB_VERSION)
        row = conn.execute(
            "SELECT title, language, html_content, source_page_count, used_ocr, reviewed_at, published_at, "
            "status, publication "
            "FROM accessible_html_companions "
            "WHERE source_type = %s AND source_id = %s "
            "AND (status = 'approved' OR (status = 'stale' AND published_at IS NOT NULL))",
            (st, source_id),
        ).fetchone()
        triage_row = conn.execute(
            "SELECT triage_status, exempt_reason FROM pdf_triage_status WHERE source_type = %s AND source_id = %s",
            (st, source_id),
        ).fetchone()
        contact = get_accessibility_contact(conn)
        tz = city_timezone(conn)
        document_url = stored_pdf_kind(st).public_url(conn, source_id)
    if not row:
        raise HTTPException(status_code=404, detail=_NO_WEB_VERSION)
    accept = (request.headers.get("accept") or "").lower()
    want_html = output_format.lower() == "html" or (output_format.lower() != "json" and "text/html" in accept)
    if row["status"] != "approved":
        if not want_html:
            raise HTTPException(status_code=404, detail="Accessible version being updated")
        ask = html.escape(_request_link(row["title"], document_url, st, source_id), quote=True)
        now = f'<a href="{ask}">request an accessible version</a>'
        if _is_reachable(contact):
            now += f", or contact {html.escape(_contact_line(contact))}"
        return _plain_public_page(
            "Accessible version being updated",
            f"<p>The document changed, so its accessible version is being checked again.</p><p>If you need it now, {now}.</p>",
            language=row["language"],
        )
    is_archived_exempt = bool(triage_row and triage_row["triage_status"] == "archived_exempt")
    payload = {
        "source_type": st,
        "source_id": source_id,
        "title": row["title"],
        "language": row["language"],
        "html_content": row["html_content"],
        "source_page_count": row["source_page_count"],
        "used_ocr": bool(row["used_ocr"]),
        "reviewed_at": row["reviewed_at"].isoformat() if row["reviewed_at"] else None,
        "published_at": row["published_at"].isoformat() if row["published_at"] else None,
        "publication": row["publication"],
        "is_archived_exempt": is_archived_exempt,
        "archived_label": "Archived reference document" if is_archived_exempt else "",
    }
    if want_html:
        reviewed_date = row["reviewed_at"].astimezone(tz).date().isoformat() if row["reviewed_at"] else None
        page = _render_companion_html_page({**payload, "reviewed_date": reviewed_date})
        return HTMLResponse(content=page, headers=_PUBLIC_PAGE_HEADERS)
    return payload


def stale_companion_items(cur: Cursor, user: dict) -> list[dict]:
    """Web versions whose PDF changed, for the notification bell of whoever may open them."""
    items: list[dict] = []
    cur.execute(
        """
        SELECT source_type, source_id, title, updated_at
        FROM accessible_html_companions
        WHERE status = 'stale' AND source_type = ANY(%s)
        ORDER BY updated_at DESC
        LIMIT 25
        """,
        (source_types_for(user),),
    )
    for r in cur.fetchall():
        st, sid = r["source_type"], r["source_id"]
        title, updated_at = r["title"], r["updated_at"]
        items.append({
            "key": f"pdf-stale-{st}-{sid}",
            "category": "accessibility",
            "badge": "Web version out of date",
            "severity": "urgent",
            "title": snippet(title, 64) or f"{st} #{sid}",
            "detail": "The PDF changed, so its web version is offline. Review it again and approve it.",
            "route": "#pdf-accessibility",
            "created_at": updated_at.isoformat() if updated_at else "",
        })
    return items


def remediation_request_items(cur: Cursor) -> list[dict]:
    """Open accessibility requests, for the notification bell."""
    items: list[dict] = []
    cur.execute(
        """
        SELECT id, document_title, requester_name, due_at, status, created_at
        FROM pdf_remediation_requests
        WHERE status IN ('open', 'in_progress')
        ORDER BY due_at ASC NULLS LAST, created_at DESC
        LIMIT 25
        """
    )
    requests = cur.fetchall()
    tz = city_timezone(cur)
    for r in requests:
        req_id, doc_title, req_name = r["id"], r["document_title"], r["requester_name"]
        due_at, req_status, created_at = r["due_at"], r["status"], r["created_at"]
        is_overdue = bool(due_at and due_at < datetime.now(UTC))
        who = f" from {req_name}" if (req_name or "").strip() else ""
        due_txt = f" (due {due_at.astimezone(tz).date().isoformat()})" if due_at else ""
        items.append({
            "key": f"pdf-req-{req_id}",
            "category": "accessibility",
            "badge": "Overdue a11y request" if is_overdue else "Accessibility request",
            "severity": "urgent" if is_overdue else "normal",
            "title": f"Accessible version of {snippet(doc_title, 64)}",
            "detail": f"Requested{who}{due_txt} · status: {req_status.replace('_', ' ')}",
            "route": "#pdf-accessibility?tab=requests",
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items


def forget_originals(conn: Conn, source_type: str, source_ids: list[int]) -> list[str]:
    """Forget the kept earlier versions of deleted or replaced files, and what converting them produced.

    Answers with their storage keys, for ``remove_storage_objects`` once the change is saved.
    """
    conn.execute("DELETE FROM pdf_conversions WHERE source_type = %s AND source_id = ANY(%s)", (source_type, source_ids))
    rows = conn.execute(
        "DELETE FROM pdf_original_versions WHERE source_type = %s AND source_id = ANY(%s) RETURNING object_key",
        (source_type, source_ids),
    ).fetchall()
    return [r["object_key"] for r in rows]


def kept_as_originals(conn: Conn, object_keys: list[str]) -> set[str]:
    """Which of these stored files are kept as the earlier version of a repaired one."""
    rows = conn.execute("SELECT object_key FROM pdf_original_versions WHERE object_key = ANY(%s)", (object_keys,)).fetchall()
    return {r["object_key"] for r in rows}
