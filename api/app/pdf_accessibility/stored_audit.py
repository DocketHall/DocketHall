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

"""The automatic checks of the stored files: one file, or a page of the site-wide audit."""
from collections.abc import Iterator
from contextlib import contextmanager
import hashlib
import logging
import os
import time
from typing import Any, NamedTuple

from fastapi import HTTPException
from psycopg.errors import UndefinedTable

from ..db import pool
from ..registry import is_module_enabled, stored_pdf_kinds
from ..rows import Conn, Row
from ..storage import document_bucket
from ..tenancy import get_current_tenant_slug
from ..pdf import check as pdf_check
from ..pdf.check import NEEDS_REVIEW, _TENANT_CHECK_LIMITER, check_office_compliance
from . import stored_files
from .status import compliance_date, setup_warnings
from .stored_files import stored_pdf_kind

logger = logging.getLogger(__name__)


def _collect_audit_targets(
    conn: Conn, module_filter: str = "all", limit: int | None = 100, source_types: list[str] | None = None
) -> list[dict[str, Any]]:
    """Stored documents to check. `source_types` limits them to the kinds a person may open."""
    slug = get_current_tenant_slug() or "default"
    targets: list[dict[str, Any]] = []
    for mod_id, kind in stored_pdf_kinds():
        source_type = kind.source_type
        if not is_module_enabled(mod_id) or (source_types is not None and source_type not in source_types):
            continue
        if module_filter != "all" and module_filter.lower() != kind.label.lower():
            continue
        try:
            with conn.transaction():
                rows = kind.stored_in.files(conn)
        except UndefinedTable:
            logger.debug("Skipping unbootstrapped PDF audit query %s", source_type, exc_info=True)
            continue
        for r in rows:
            sid, key, label, fname = r["id"], r["object_key"], r["label"], r["filename"]
            clean_key = (key or "").lstrip("/")
            if not clean_key:
                continue
            if slug == "default" and clean_key.startswith("tenants/"):
                continue
            if slug != "default" and not clean_key.startswith(f"tenants/{slug}/"):
                continue
            targets.append({
                "source_type": source_type,
                "source_id": sid,
                "module": kind.label, "check_only": kind.check_only,
                "object_key": clean_key,
                "title": label,
                "filename": fname or os.path.basename(clean_key),
            })
            if limit is not None and len(targets) >= limit:
                return targets
    return targets


_MAX_AUDIT_TOTAL_BYTES = 100 * 1024 * 1024  # 100 MiB aggregate per audit request
_MAX_AUDIT_SECONDS = 45  # the page asks for the rest in its next request


_OLD_OFFICE_EXTENSIONS = (".doc", ".xls", ".ppt")
_OFFICE_EXTENSIONS = (".docx", ".xlsx", ".pptx")


class _AuditContext(NamedTuple):
    """What the database says about the documents one audit request will scan."""

    targets: list[dict[str, Any]]
    total_available: int
    triage_map: dict[tuple[str, int], tuple[str, str]]
    companion_map: dict[tuple[str, int], tuple[str, str, str | None]]
    review_map: dict[tuple[str, int], Row]
    original_keys: set[tuple[str, int]]
    finalized_keys: set[tuple[str, int]]
    open_requests: int
    warnings: list
    compliance_date: str


def _target_matches_triage(
    target: dict[str, Any],
    triage: str,
    triage_map: dict[tuple[str, int], tuple[str, str]],
    companion_map: dict[tuple[str, int], tuple[str, str, str | None]],
) -> bool:
    k = (str(target["source_type"]), int(target["source_id"]))
    tr_st = triage_map.get(k, ("active", ""))[0]
    cp_st = companion_map.get(k, ("", "", None))[0]
    if triage == "active":
        return tr_st == "active"
    if triage == "archive_candidate":
        return tr_st == "archive_candidate"
    if triage == "archived_exempt":
        return tr_st == "archived_exempt"
    if triage == "companion_approved":
        return cp_st == "approved"
    if triage == "stale_companion":
        return cp_st == "stale"
    return True


def _finalized_target_keys(conn: Conn, targets: list[dict[str, Any]]) -> set[tuple[str, int]]:
    keys = {(str(t["source_type"]), int(t["source_id"])) for t in targets}
    return {(st, sid) for st, sid in keys if stored_pdf_kind(st).is_locked(conn, sid)}


def _load_audit_context(
    conn: Conn, *, module: str, status: str, triage: str, limit: int, offset: int, source_types: list[str]
) -> _AuditContext:
    triage_map: dict[tuple[str, int], tuple[str, str]] = {}
    companion_map: dict[tuple[str, int], tuple[str, str, str | None]] = {}
    all_targets = _collect_audit_targets(conn, module_filter=module, limit=None, source_types=source_types)
    for r in conn.execute("SELECT source_type, source_id, triage_status, exempt_reason FROM pdf_triage_status").fetchall():
        triage_map[(str(r["source_type"]), int(r["source_id"]))] = (str(r["triage_status"]), str(r["exempt_reason"] or ""))
    for r in conn.execute("SELECT source_type, source_id, status, reviewed_by, reviewed_at FROM accessible_html_companions").fetchall():
        companion_map[(str(r["source_type"]), int(r["source_id"]))] = (str(r["status"]), str(r["reviewed_by"] or ""), r["reviewed_at"].isoformat() if r["reviewed_at"] else None)
    req_row = conn.execute(
        "SELECT COUNT(*) FROM pdf_remediation_requests WHERE status IN ('open', 'in_progress')"
    ).fetchone()
    open_requests = int(req_row[0]) if req_row else 0
    review_map = {
        (str(r["source_type"]), int(r["source_id"])): r
        for r in conn.execute(
            "SELECT source_type, source_id, source_sha256, reviewed_by, reviewed_at, note FROM pdf_human_reviews"
        ).fetchall()
    }

    original_keys = {
        (str(r["source_type"]), int(r["source_id"]))
        for r in conn.execute("SELECT source_type, source_id FROM pdf_original_versions").fetchall()
    }

    warnings = setup_warnings(conn)

    filtered_targets = (
        [t for t in all_targets if _target_matches_triage(t, triage, triage_map, companion_map)]
        if triage != "all" else all_targets
    )
    # offset counts documents scanned, so a status filter can page past the per-request byte limit
    targets = filtered_targets[offset : offset + limit] if status == "all" else filtered_targets[offset:]
    return _AuditContext(
        targets=targets,
        total_available=len(filtered_targets),
        triage_map=triage_map,
        companion_map=companion_map,
        review_map=review_map,
        original_keys=original_keys,
        finalized_keys=_finalized_target_keys(conn, targets),
        open_requests=open_requests,
        warnings=warnings,
        compliance_date=compliance_date(conn).isoformat(),
    )


def _failed_read_report(filename: str, detail: str) -> dict[str, Any]:
    return {
        "filename": filename,
        "page_count": 0,
        "compliant": False,
        "summary": "Non-Compliant",
        "score": 0,
        "checks": [{"id": "read", "label": "PDF Read", "status": "fail", "detail": detail}],
    }


def _unchecked_report(filename: str, detail: str) -> dict[str, Any]:
    return {
        "filename": filename,
        "page_count": 0,
        "compliant": False,
        "summary": "Non-Compliant",
        "score": 0,
        "checks": [{"id": "read", "label": "File Format", "status": "fail", "detail": detail}],
    }


def _check_audit_target(bucket, target: dict[str, Any]) -> tuple[dict[str, Any], int, str]:
    """Read and check one stored document: its report, the bytes read, and its digest ("" if not checked)."""
    size = 0
    try:
        raw = stored_files.read_bounded_storage_pdf(bucket, target["object_key"])
        size = len(raw)
        ext = os.path.splitext(target["filename"].lower())[1]
        if ext in _OLD_OFFICE_EXTENSIONS:
            rep = _unchecked_report(target["filename"], f"Old {ext} files cannot be checked. Republish as a web page or a current format.")
        elif ext in _OFFICE_EXTENSIONS:
            rep = check_office_compliance(raw, target["filename"])
        else:
            expected = target["title"] if stored_pdf_kind(target["source_type"]).has_typed_title else ""
            rep = pdf_check.check_pdf_compliance(raw, filename=target["filename"], expected_title=expected)
        return rep, size, hashlib.sha256(raw).hexdigest()
    except HTTPException as exc:
        return _failed_read_report(target["filename"], str(exc.detail)), size, ""
    except Exception:
        logger.warning("Failed reading or checking stored PDF %s", target["object_key"], exc_info=True)
        return _failed_read_report(target["filename"], "Could not read or parse PDF"), size, ""


def _audit_item(target: dict[str, Any], rep: dict[str, Any], digest: str, ctx: _AuditContext) -> dict[str, Any]:
    """One row of the audit list: the report plus what is known about the document."""
    key = (str(target["source_type"]), int(target["source_id"]))
    tr_status, tr_reason = ctx.triage_map.get(key, ("active", ""))
    comp_status, comp_by, comp_at = ctx.companion_map.get(key, ("", "", None))
    is_resident_facing = stored_pdf_kind(target["source_type"]).resident_facing
    score_val = int(rep.get("score") or 0)
    priority_score = (
        (0 if tr_status == "archived_exempt" else 40)
        + (20 if is_resident_facing else 0)
        + (25 if comp_status == "stale" else (15 if comp_status != "approved" and rep.get("summary") != NEEDS_REVIEW else 0))
        + max(0, 100 - score_val)
    )
    return {
        **target,
        **rep,
        "triage_status": tr_status,
        "exempt_reason": tr_reason,
        "archived_label": "Archived reference document" if tr_status == "archived_exempt" else "",
        "companion_status": comp_status or None,
        "companion_reviewed_by": comp_by,
        "companion_reviewed_at": comp_at,
        "is_finalized": key in ctx.finalized_keys,
        "priority_score": priority_score,
        "is_pdf": not target["filename"].lower().endswith(_OFFICE_EXTENSIONS + _OLD_OFFICE_EXTENSIONS),
        "human_review": (
            {"reviewed_by": review["reviewed_by"], "reviewed_at": review["reviewed_at"].isoformat(), "note": review["note"]}
            if (review := ctx.review_map.get(key)) and review["source_sha256"] == digest else None
        ),
        "has_original": key in ctx.original_keys,
    }


def _scan_audit_targets(ctx: _AuditContext, status: str, limit: int) -> tuple[list[dict[str, Any]], int, bool]:
    """Check documents until the page is full or a byte or time limit is reached.

    Returns the matching rows, how many documents were scanned, and whether a limit cut the scan short.
    """
    bucket = document_bucket()
    items: list[dict[str, Any]] = []
    bytes_read = 0
    scanned_count = 0
    truncated = False
    status_map = {
        "needs_review": NEEDS_REVIEW,
        "needs_attention": "Needs Attention",
        "non_compliant": "Non-Compliant",
    }
    want_summary = status_map.get(status)
    deadline = time.monotonic() + _MAX_AUDIT_SECONDS
    for t in ctx.targets:
        if bytes_read >= _MAX_AUDIT_TOTAL_BYTES or time.monotonic() > deadline:
            truncated = True
            break
        if len(items) >= limit:
            break
        scanned_count += 1
        rep, size, digest = _check_audit_target(bucket, t)
        bytes_read += size
        if want_summary is not None and rep.get("summary") != want_summary:
            continue
        items.append(_audit_item(t, rep, digest, ctx))
    return items, scanned_count, truncated


def _filter_audit_items(items: list[dict[str, Any]], status: str, triage: str) -> list[dict[str, Any]]:
    wanted_summary = {"needs_review": NEEDS_REVIEW, "needs_attention": "Needs Attention", "non_compliant": "Non-Compliant"}
    if status in wanted_summary:
        items = [it for it in items if it["summary"] == wanted_summary[status]]
    if triage in ("active", "archive_candidate", "archived_exempt"):
        items = [it for it in items if it["triage_status"] == triage]
    elif triage == "companion_approved":
        items = [it for it in items if it["companion_status"] == "approved"]
    elif triage == "stale_companion":
        items = [it for it in items if it["companion_status"] == "stale"]
    return items


def _audit_report(
    items: list[dict[str, Any]],
    ctx: _AuditContext,
    *,
    status: str,
    triage: str,
    offset: int,
    scanned_count: int,
    truncated: bool,
) -> dict[str, Any]:
    # These counts cover everything scanned, before the status and triage filters.
    total = len(items)
    review_cnt = sum(1 for it in items if it["summary"] == NEEDS_REVIEW)
    warn_cnt = sum(1 for it in items if it["summary"] == "Needs Attention")
    fail_cnt = sum(1 for it in items if it["summary"] == "Non-Compliant")
    active_needing_attention = sum(
        1 for it in items
        if it["triage_status"] == "active"
        and it["summary"] != NEEDS_REVIEW
        and it["companion_status"] != "approved"
    )
    companions_approved = sum(1 for it in items if it["companion_status"] == "approved")
    companions_stale = sum(1 for it in items if it["companion_status"] == "stale")
    archived_exempt = sum(1 for it in items if it["triage_status"] == "archived_exempt")
    avg_score = int(round(sum(it["score"] for it in items) / total)) if total else None

    items = _filter_audit_items(items, status, triage)
    items.sort(key=lambda it: (-int(it.get("priority_score") or 0), it["score"], it["title"]))
    next_offset_val = (offset + scanned_count) if (offset + scanned_count) < ctx.total_available else None
    has_more = next_offset_val is not None
    return {
        "summary": {
            "total": total,
            "scanned": scanned_count,
            "total_available": ctx.total_available,
            "next_offset": next_offset_val,
            "has_more": has_more,
            "needs_review": review_cnt,
            "human_reviewed": sum(1 for it in items if it["human_review"]),
            "needs_attention": warn_cnt,
            "non_compliant": fail_cnt,
            "average_score": avg_score,
            "truncated": truncated,
            "active_needing_attention": active_needing_attention,
            "companions_approved": companions_approved,
            "companions_stale": companions_stale,
            "archived_exempt": archived_exempt,
            "open_requests": ctx.open_requests,
        },
        "items": items,
        "warnings": ctx.warnings,
        "compliance_date": ctx.compliance_date,
    }


@contextmanager
def _check_slot() -> Iterator[None]:
    """One turn with the checker, or a 503 when it is busy."""
    tenant_slug = get_current_tenant_slug() or "default"
    if not _TENANT_CHECK_LIMITER.acquire(tenant_slug):
        raise HTTPException(status_code=503, detail="PDF compliance checker is busy for this organization. Please retry shortly.")
    try:
        if not pdf_check._PDF_CHECK_SEMAPHORE.acquire(blocking=False):
            raise HTTPException(status_code=503, detail="PDF compliance checker is busy. Please retry shortly.")
        try:
            yield
        finally:
            pdf_check._PDF_CHECK_SEMAPHORE.release()
    finally:
        _TENANT_CHECK_LIMITER.release(tenant_slug)


def check_stored_document(source_type: str, source_id: int) -> tuple[dict[str, Any], str]:
    """The automatic checks of the file stored now, and its hash ("" when it could not be read)."""
    with pool.connection() as conn:
        targets = _collect_audit_targets(conn, limit=None, source_types=[source_type])
    target = next((t for t in targets if t["source_id"] == source_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail="There is no stored file for this document")
    with _check_slot():
        report, _, digest = _check_audit_target(document_bucket(), target)
    return report, digest
