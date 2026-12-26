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

"""What the application asks about web versions: the policy for uploads, which files have a web page, and the originals kept."""
from __future__ import annotations

import hashlib
import logging
from typing import Any

from fastapi import HTTPException

from ..rows import Conn, Cursor
from ..audit import record_audit
from ..auth.roles import has_permission
from ..notification_items import snippet
from ..pdf import check as pdf_check
from ..pdf.check import OFFICE_EXTENSIONS, check_office_compliance, problem_in_words
from ..pdf.check_report import format_page_list
from ..pdf.ocr import scans_with_unread_words
from ..registry import find_stored_pdf_kind, stored_pdf_kinds
from ..separate_process import UnreadablePdfError
from . import exemptions
from .status import DEFAULT_COMPLIANCE_DATE, source_types_for
# Other modules call this one through here.
from .status import mark_companion_stale_if_changed as mark_companion_stale_if_changed

logger = logging.getLogger(__name__)

VALID_POLICIES = ("advisory", "strict")
NO_WEB_VERSION = "There is no web version of this document"


def get_pdf_settings_row(conn: Conn) -> dict[str, Any]:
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
        "publish_policy": row["publish_policy"] if row["publish_policy"] in VALID_POLICIES else "strict",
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
    settings = get_pdf_settings_row(conn)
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


def _publishes_files(user: dict) -> bool:
    """Whether this person is staff who can put content on the website, unlike a council member with a proposal."""
    return any(has_permission(user, kind.permission) for _, kind in stored_pdf_kinds() if not kind.check_only)


def _other_way_out(user: dict) -> str:
    """What to do with a file that its owner cannot correct."""
    return "or publish the content as a web page" if _publishes_files(user) else "or send it to the clerk, who can help"


def _upload_refusal(report: dict[str, Any], user: dict) -> str:
    """Why a file was not accepted and what to do next, for the person who uploaded it.

    An administrator may accept the file anyway. The upload screens recognize that by the words "accessibility checks"
    (web/src/core/usePdfUpload.js), so a refusal that nobody may override must not use them.
    """
    blockers = report.get("strict_blockers", [])
    problems = [problem_in_words(c) for c in report["checks"] if c["status"] == "fail" or c["id"] in blockers]
    last_resort = []
    if user.get("role") == "admin":
        last_resort = ["If it must go out as it is, give a reason of at least 5 characters. The reason is kept in the audit log."]
    elif _publishes_files(user):
        last_resort = ["If it must go out as it is, ask an administrator to upload it."]
    return " ".join([
        "This file was not accepted, because it did not pass the accessibility checks and some residents may not be able to read it.",
        *dict.fromkeys(problems),
        f"Correct it in the program that made it and upload it again, {_other_way_out(user)}.",
        *last_resort,
    ])


def _with_unread_scans(report: dict[str, Any], pdf_bytes: bytes) -> dict[str, Any]:
    """Count a scan with a typed stamp as a failure when OCR finds a text in it that a screen reader cannot read.

    OCR is slow, so it runs only for a file that would be accepted, and only when such a page is there. When it finds
    no text or cannot run, the file keeps its warning: the page may be a photo with a caption.
    """
    if not report.get("strict_compliant"):
        return report
    try:
        scans = scans_with_unread_words(pdf_bytes)
    except (ValueError, UnreadablePdfError):
        logger.warning("Could not tell whether pages with little text are scans", exc_info=True)
        return report
    if not scans:
        return report
    detail = f"Page(s) {format_page_list(scans)} are scans with typed text on top, and nothing can read the words of the scan."
    checks = [{**c, "detail": detail} if c["id"] == "text" else c for c in report["checks"]]
    return {**report, "checks": checks, "strict_compliant": False, "strict_blockers": [*report["strict_blockers"], "text"]}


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
    if report.get("barely_typed_pages") and get_pdf_settings_row(conn)["publish_policy"] == "strict":
        report = _with_unread_scans(report, pdf_bytes)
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
    if not can_be_web_only(source_type):
        return ""
    row = conn.execute(
        "SELECT 1 FROM accessible_html_companions "
        "WHERE source_type = %s AND source_id = %s AND status = 'approved' AND publication = 'web_only'",
        (source_type, source_id),
    ).fetchone()
    return f"/api/pdf/public/companions/{source_type}/{source_id}?format=html" if row else ""


def with_web_version(conn: Conn, source_type: str, source_ids: list[int]) -> set[int]:
    """Which of these files have an approved web version to link from the usual pages."""
    rows = conn.execute(
        "SELECT source_id FROM accessible_html_companions "
        "WHERE source_type = %s AND status = 'approved' AND source_id = ANY(%s)",
        (source_type, source_ids),
    ).fetchall()
    found = {r["source_id"] for r in rows}
    return found - exemptions.archived_ids(conn, source_type, source_ids)


def public_file_states(conn: Conn, source_type: str, source_ids: list[int]) -> dict[int, dict[str, Any]]:
    """For public lists: which files have a web version or are web-only, and which are found only in the archive."""
    out: dict[int, dict[str, Any]] = {
        sid: {"web_page_url": "", "web_only": False, "archived": False, "archive_url": ""} for sid in source_ids
    }
    if not source_ids:
        return out
    for r in conn.execute(
        "SELECT source_id, publication FROM accessible_html_companions "
        "WHERE source_type = %s AND status = 'approved' AND source_id = ANY(%s)",
        (source_type, source_ids),
    ).fetchall():
        sid, publication = r["source_id"], r["publication"]
        out[sid]["web_page_url"] = f"/api/pdf/public/companions/{source_type}/{sid}?format=html"
        out[sid]["web_only"] = publication == "web_only" and can_be_web_only(source_type)
    for sid in exemptions.archived_ids(conn, source_type, source_ids):
        out[sid] = {"web_page_url": "", "web_only": False, "archived": True,
                    "archive_url": exemptions.entry_url(source_type, sid)}
    return out


def can_be_web_only(source_type: str) -> bool:
    found = find_stored_pdf_kind(source_type)
    return bool(found and found[1].can_be_web_only)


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
