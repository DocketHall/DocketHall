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

from typing import get_args
from collections.abc import Callable
import hashlib
import logging
from typing import Any


from ..db.rows import Conn
from ..audit import record_audit
from ..auth.roles import has_permission
from ..auth.sessions import is_full_admin
from ..refusals import Unprocessable
from ..registry.notification_items import ActionItem, Bell, snippet
from ..pdf import check as pdf_check
from ..pdf.check import OFFICE_EXTENSIONS, check_office_compliance, problem_in_words
from ..pdf.check_report import named_pages
from ..pdf.ocr import scans_with_unread_words
from ..registry import find_stored_pdf_kind, stored_pdf_kinds
from ..processes.separate_process import UnreadablePdfError
from . import exemptions
from .status import DEFAULT_COMPLIANCE_DATE, source_types_for
# Other modules call this one through here.
from .status import mark_companion_stale_if_changed as mark_companion_stale_if_changed
from ..saving.ask_first import MIN_REASON, ask_first
from .values import PublishPolicy

logger = logging.getLogger(__name__)

VALID_POLICIES = get_args(PublishPolicy)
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
    source_type: str,
    source_id: int,
    *,
    is_tagged: bool,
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
    return {"allowed": False, "policy": policy, "reason": "failed_checks"}


def _publishes_files(user: dict) -> bool:
    """Whether this person is staff who can put content on the website, unlike a council member with a proposal."""
    return any(has_permission(user, kind.permission) for _, kind in stored_pdf_kinds() if not kind.check_only)


def _other_way_out(user: dict) -> str:
    """What to do with a file that its owner cannot correct."""
    return "or publish the content as a web page" if _publishes_files(user) else "or send it to the clerk, who can help"


def _problems(report: dict[str, Any]) -> list[str]:
    blockers = report.get("strict_blockers", [])
    return list(dict.fromkeys(problem_in_words(c) for c in report["checks"] if c["status"] == "fail" or c["id"] in blockers))


def _upload_refusal(report: dict[str, Any], user: dict) -> str:
    """Why a file was not accepted and what to do next, for the person who uploaded it."""
    last_resort = ""
    if is_full_admin(user):  # only an import refuses a file of theirs
        last_resort = f"If it must go out as it is, import it again with a reason of at least {MIN_REASON} characters."
    elif _publishes_files(user):
        last_resort = "If it must go out as it is, ask an administrator to upload it."
    return " ".join([
        "This file was not accepted, because it did not pass the accessibility checks and some residents may not be able to read it.",
        *_problems(report),
        f"Correct it in the program that made it and upload it again, {_other_way_out(user)}.",
        *([last_resort] if last_resort else []),
    ])


def _go_past_the_checks(user: dict, filename: str, report: dict[str, Any], given: str | None) -> str:
    """Refuse a file that failed the checks. An administrator may accept it with a reason. Returns what to log, or "" if refused."""
    if not is_full_admin(user):
        raise Unprocessable(_upload_refusal(report, user))
    if given is None:
        given = ask_first(
            "publish_unreadable", f"Accept “{filename}” although some residents may not be able to read it?",
            button="Accept the File", danger=True, reason="Why it must go out as it is",
            because=[*_problems(report), "It is better to correct it in the program that made it and upload it again."],
        )
    if len(given.strip()) < MIN_REASON:
        return ""
    return f"Accepted “{filename}”, which failed the accessibility checks: {given.strip()}"


def record_override(conn: Conn, user: dict, source_type: str, source_id: int, check: dict[str, Any] | None) -> None:
    """Log that a file was accepted although it failed the checks. Call it in the transaction that saves the file.

    The check itself cannot log it: a later question or refusal may still keep the file out.
    """
    if check and check.get("override"):
        record_audit(user["username"], "pdf.accessibility_override", source_type, source_id, check["override"], conn=conn)


def record_publish_overrides(
    conn: Conn, user: dict, source_type: str, overrides: list[tuple[int, str]]
) -> None:
    """Log accepted failing PDFs when an agenda is finalized or scheduled."""
    for source_id, override in overrides:
        record_override(conn, user, source_type, source_id, {"override": override})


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
    detail = f"{named_pages(scans, 'is a scan', 'are scans', word='Page')} with typed text on top, and nothing can read the words of the scan."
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
    reason: str | None = None,
    expected_title: str = "",
) -> dict[str, Any]:
    """Run PDF accessibility checks and enforce tenant strict/advisory policy on upload.

    When the file is saved, pass the answer to `record_override`.

    An import passes the `reason` typed for all its files, or "" for none. Any other upload asks for one when it is needed.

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
        source_type,
        source_id,
        is_tagged=bool(report.get("strict_compliant")),  # a report without it never passes
        source_sha256=hashlib.sha256(pdf_bytes).hexdigest(),
    )
    override = ""
    if not res["allowed"]:
        override = _go_past_the_checks(user, filename, report, reason)
        if not override:
            raise Unprocessable(_upload_refusal(report, user))
        res["reason"] = "admin_override"
    return {
        "policy": res["policy"], "reason": res["reason"], "override": override,
        "compliant": bool(report.get("compliant")), "score": report.get("score", 0),
    }


def check_draft_pdf_upload(
    conn: Conn,
    pdf_bytes: bytes,
    *,
    filename: str = "",
) -> dict[str, Any]:
    """Check a PDF uploaded to a draft agenda without blocking staff from saving and fixing it before publishing."""
    report = pdf_check.check_pdf_compliance(pdf_bytes, filename=filename)
    policy = get_pdf_settings_row(conn)["publish_policy"]
    if policy == "strict" and report.get("barely_typed_pages"):
        report = _with_unread_scans(report, pdf_bytes)
    passed = bool(report.get("strict_compliant")) if policy == "strict" else bool(report.get("compliant"))
    return {
        "policy": policy,
        "reason": "needs_fix_before_publish" if policy == "strict" and not passed else "",
        "override": "",
        "compliant": passed,
        "score": report.get("score", 0),
    }


def _why_as_they_are(summary: str, names: list[str], problems: list[str], given: str | None) -> str:
    """The administrator's reason for publishing PDFs that fail the checks: the one `given`, or else the answer to a question."""
    if given is None:
        given = ask_first(
            "publish_unreadable",
            f"Accept “{summary}” although some residents may not be able to read it?",
            button="Accept the File",
            danger=True,
            reason="Why it must go out as it is",
            because=[
                *names,
                *problems,
                "It is better to correct it in the program that made it or publish a web version before publishing.",
            ],
        )
    elif len(given.strip()) < MIN_REASON:
        raise Unprocessable(f"These PDFs fail the accessibility checks: {', '.join(names)}. Give a reason to publish them as they are.")
    return given.strip()


def require_pdfs_ready_to_publish(
    conn: Conn,
    user: dict,
    source_type: str,
    docs: list[dict[str, Any]],
    fetch_bytes: Callable[[str], bytes],
    given: str | None = None,
) -> tuple[list[tuple[int, str]], list[int]]:
    """Block publishing under strict policy while any attached PDF fails checks without a web version or exemption.

    An administrator is asked for a reason, unless `given` is the one typed for many agendas at once, or "" for none.
    Returns ``(overrides_to_record, doc_ids_that_now_pass)``.
    """
    if get_pdf_settings_row(conn)["publish_policy"] != "strict" or not docs:
        return [], []
    failing: list[tuple[dict[str, Any], dict[str, Any]]] = []
    passed_ids: list[int] = []
    for doc in docs:
        if doc.get("accessibility_ok") is True:
            continue
        res = check_pdf_publish_policy(
            conn, source_type, doc["id"], is_tagged=False, source_sha256=doc["sha256"],
        )
        if res["allowed"]:
            continue
        raw = fetch_bytes(doc["object_key"])
        report = pdf_check.check_pdf_compliance(raw, filename=doc["filename"])
        if report.get("barely_typed_pages"):
            report = _with_unread_scans(report, raw)
        if report.get("strict_compliant"):
            passed_ids.append(doc["id"])
            continue
        failing.append((doc, report))
    if not failing:
        return [], passed_ids
    names = [f'item {doc["item_position"]} "{doc["title"] or doc["filename"]}"' for doc, _ in failing]
    problems = list(dict.fromkeys(p for _, report in failing for p in _problems(report)))
    if not is_full_admin(user):
        raise Unprocessable(" ".join([
                f"Cannot publish while attached PDFs fail the accessibility checks: {', '.join(names[:10])}.",
                *problems,
                "Fix the file, run Fix metadata and OCR or publish a Web version in PDF Accessibility, or ask an administrator to publish with a reason.",
            ]))
    summary = failing[0][0]["filename"] if len(failing) == 1 else f"{len(failing)} attached PDFs"
    reason = _why_as_they_are(summary, names[:10], problems, given)
    overrides = [
        (doc["id"], f"Accepted “{doc['filename']}”, which failed the accessibility checks: {reason}")
        for doc, _ in failing
    ]
    return overrides, passed_ids


def enforce_document_upload_policy(
    conn: Conn,
    user: dict,
    source_type: str,
    source_id: int,
    raw: bytes,
    *,
    filename: str,
    reason: str | None = None,
) -> dict[str, Any] | None:
    """Apply the publishing policy to a Word, Excel or PowerPoint upload. Other file types pass.

    When the file is saved, pass the answer to `record_override`. ``reason`` is as in `enforce_pdf_upload_policy`.
    """

    ext = filename[filename.rfind("."):].lower() if "." in filename else ""
    if ext in (".doc", ".xls", ".ppt"):
        raise Unprocessable(
            f"This is an old type of file ({ext}), which cannot be checked. Save it as {ext}x and upload it again, {_other_way_out(user)}.",
        )
    if ext not in OFFICE_EXTENSIONS:
        return None
    report = check_office_compliance(raw, filename)
    res = check_pdf_publish_policy(
        conn, source_type, source_id,
        is_tagged=bool(report["compliant"]),
        source_sha256=hashlib.sha256(raw).hexdigest(),
    )
    override = ""
    if not res["allowed"]:
        override = _go_past_the_checks(user, filename, report, reason)
        if not override:
            raise Unprocessable(_upload_refusal(report, user))
        res["reason"] = "admin_override"
    return {"policy": res["policy"], "reason": res["reason"], "override": override, "compliant": bool(report["compliant"])}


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


def archived_document_ids(conn: Conn, source_type: str, source_ids: list[int]) -> set[int]:
    """Which of these files are archived and found only in the Document archive."""
    return exemptions.archived_ids(conn, source_type, source_ids) if source_ids else set()


def approved_web_versions(conn: Conn, source_type: str, source_ids: list[int]) -> dict[int, dict[str, str]]:
    """Approved web versions for these files (excluding archived ones), keyed by source_id."""
    if not source_ids:
        return {}
    rows = conn.execute(
        "SELECT source_id, html_content, updated_at FROM accessible_html_companions "
        "WHERE source_type = %s AND status = 'approved' AND source_id = ANY(%s)",
        (source_type, source_ids),
    ).fetchall()
    archived = exemptions.archived_ids(conn, source_type, source_ids)
    return {
        r["source_id"]: {
            "html_content": r["html_content"] or "",
            "updated_at": r["updated_at"].isoformat() if r["updated_at"] else "",
        }
        for r in rows
        if r["source_id"] not in archived
    }


def with_web_version(conn: Conn, source_type: str, source_ids: list[int]) -> set[int]:
    """Which of these files have an approved web version to link from the usual pages."""
    if not source_ids:
        return set()
    # Without their text, which can be long: anybody may ask for a list of files.
    rows = conn.execute(
        "SELECT source_id FROM accessible_html_companions WHERE source_type = %s AND status = 'approved' AND source_id = ANY(%s)",
        (source_type, source_ids),
    ).fetchall()
    return {r["source_id"] for r in rows} - exemptions.archived_ids(conn, source_type, source_ids)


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


def stale_companion_items(bell: Bell) -> list[ActionItem]:
    """Web versions whose PDF changed, for the notification bell of whoever may open them."""
    items: list[ActionItem] = []
    rows = bell.rows_waiting(
        """
        SELECT source_type, source_id, title, updated_at
        FROM accessible_html_companions
        WHERE status = 'stale' AND source_type = ANY(%s)
        ORDER BY updated_at DESC
        """,
        (source_types_for(bell.user),),
    )
    for r in rows:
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

    Answers with their storage keys, for ``remove_unused_files`` once the change is saved.
    """
    conn.execute("DELETE FROM pdf_conversions WHERE source_type = %s AND source_id = ANY(%s)", (source_type, source_ids))
    rows = conn.execute(
        "DELETE FROM pdf_original_versions WHERE source_type = %s AND source_id = ANY(%s) RETURNING object_key",
        (source_type, source_ids),
    ).fetchall()
    return [r["object_key"] for r in rows]
