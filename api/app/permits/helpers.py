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

"""City Permitting module: public catalog, applications, documents, review, and Permit PDFs."""
"""Shared helpers for the permits package."""
from datetime import date, timedelta
import logging
import math
import os
import re
from typing import Any

from fastapi import HTTPException, Request
from psycopg import sql

from ..audit import record_audit
from ..auth import effective_permissions, has_permission
from ..civic_time import city_today
from ..db import pool
from ..integrations import send_direct_email, send_notification_email
from ..money import parse_fee_cents
from ..payments.schema import _load_stripe_row
from .models import *  # noqa: F401,F403
from .schema import (
    DEFAULT_LICENSE_WORKFLOW_TEMPLATE,
    DEFAULT_VALUATION_BRACKETS,
    DEFAULT_WORKFLOW_TEMPLATE,
    PERMIT_STATUSES,
    _DEFAULT_PORTAL_SETTINGS,
)

MAX_PERMIT_DOC_BYTES = int(os.environ.get("MAX_PERMIT_DOC_BYTES", str(50 * 1024 * 1024)))
logger = logging.getLogger(__name__)
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")

def _normalize_valuation_brackets(raw: Any) -> list[dict]:
    """Normalize and sort configurable valuation fee brackets, falling back to defaults when empty."""
    if not isinstance(raw, list) or len(raw) == 0:
        return [dict(b) for b in DEFAULT_VALUATION_BRACKETS]
    cleaned: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        max_val = item.get("max_valuation")
        max_val_num = float(max_val) if max_val not in (None, "") else None
        unit_size = max(1.0, float(item.get("unit_size") or 1000.0))
        cleaned.append({
            "max_valuation": max_val_num,
            "base_fee": round(max(0.0, float(item.get("base_fee") or 0.0)), 2),
            "excess_over": max(0.0, float(item.get("excess_over") or 0.0)),
            "rate_per_unit": round(max(0.0, float(item.get("rate_per_unit") or 0.0)), 4),
            "unit_size": unit_size,
            "round_up_fraction": bool(item.get("round_up_fraction", False)),
        })
    if not cleaned:
        return [dict(b) for b in DEFAULT_VALUATION_BRACKETS]
    cleaned.sort(key=lambda b: (b["max_valuation"] is None, b["max_valuation"] or 0.0))
    return cleaned


def _compute_valuation_fee(val: float, brackets: list[dict]) -> float:
    """Compute base building permit fee from valuation using configured brackets."""
    normalized = _normalize_valuation_brackets(brackets)
    chosen = normalized[-1]
    for b in normalized:
        if b["max_valuation"] is None or val <= b["max_valuation"]:
            chosen = b
            break
    excess = max(0.0, val - chosen["excess_over"])
    units = (
        math.ceil(excess / chosen["unit_size"])
        if chosen.get("round_up_fraction")
        else (excess / chosen["unit_size"])
    )
    return round(chosen["base_fee"] + units * chosen["rate_per_unit"], 2)


# ------------------------------------------------------------------ helpers
def _load_settings(conn) -> dict:
    row = conn.execute(
        "SELECT general_instructions, required_documents_note, fee_schedule_url, "
        "       fee_schedule_label, payment_instructions, payment_url, valuation_brackets "
        "FROM permit_portal_settings WHERE id = 1"
    ).fetchone()
    if not row:
        out = dict(_DEFAULT_PORTAL_SETTINGS)
        out["valuation_brackets"] = _normalize_valuation_brackets(out.get("valuation_brackets"))
        return out
    return {
        "general_instructions": row[0],
        "required_documents_note": row[1],
        "fee_schedule_url": row[2],
        "fee_schedule_label": row[3],
        "payment_instructions": row[4],
        "payment_url": row[5],
        "valuation_brackets": _normalize_valuation_brackets(row[6]),
    }


def _effective_workflow_template(raw_template: Any, kind: str) -> list[dict]:
    if isinstance(raw_template, list) and len(raw_template) > 0:
        cleaned = [
            {
                "step_name": str(s.get("step_name") or "").strip(),
                "department": str(s.get("department") or "").strip(),
                "assigned_to": str(s.get("assigned_to") or "").strip(),
            }
            for s in raw_template
            if isinstance(s, dict) and str(s.get("step_name") or "").strip()
        ]
        if cleaned:
            return cleaned
    return list(DEFAULT_LICENSE_WORKFLOW_TEMPLATE if kind == "annual_license" else DEFAULT_WORKFLOW_TEMPLATE)


def _seed_permit_workflow_steps(conn, permit_id: int, raw_template: Any, kind: str) -> None:
    steps = _effective_workflow_template(raw_template, kind)
    for idx, step in enumerate(steps):
        status = "in_progress" if idx == 0 else "pending"
        conn.execute(
            "INSERT INTO permit_workflow_steps (permit_id, step_name, department, assigned_to, status) "
            "VALUES (%s, %s, %s, %s, %s)",
            (permit_id, step["step_name"], step["department"], step["assigned_to"], status),
        )
    if steps and steps[0].get("assigned_to"):
        conn.execute(
            "UPDATE permits SET assigned_to = %s WHERE id = %s AND assigned_to = ''",
            (steps[0]["assigned_to"], permit_id),
        )


def _reopen_on_applicant_resubmission(conn, permit_id: int, actor_username: str) -> bool:
    """When an applicant responds while permit is needs_info, return it to under_review and resume any revisions_required step."""
    cur_row = conn.execute("SELECT status FROM permits WHERE id = %s", (permit_id,)).fetchone()
    if not cur_row or cur_row[0] != "needs_info":
        return False
    conn.execute("UPDATE permits SET status = 'under_review', updated_at = now() WHERE id = %s", (permit_id,))
    rev_rows = conn.execute(
        "UPDATE permit_workflow_steps SET status = 'in_progress', completed_at = NULL "
        "WHERE permit_id = %s AND status = 'revisions_required' "
        "RETURNING assigned_to",
        (permit_id,),
    ).fetchall()
    first_assignee = next((r[0] for r in rev_rows if r[0]), "")
    if first_assignee:
        conn.execute("UPDATE permits SET assigned_to = %s WHERE id = %s", (first_assignee, permit_id))
    conn.execute(
        "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
        "VALUES (%s, 'Applicant Resubmitted', %s, 'needs_info -> under_review')",
        (permit_id, actor_username),
    )
    return True


def _load_catalog(conn, active_only: bool) -> dict:
    where = sql.SQL("WHERE is_active = TRUE ") if active_only else sql.SQL("")
    t_rows = conn.execute(
        sql.SQL(
            "SELECT id, name, description, sort_order, is_active, kind, expiration_rule, "
            "       required_fields, custom_fields, workflow_template, "
            "       pricing_mode, base_fee_cents, state_surcharge_cents, auto_issue_on_payment, "
            "       requires_as_built, as_built_requirements_text, as_built_approver_role "
            "FROM permit_types {}ORDER BY sort_order ASC, name ASC"
        ).format(where)
    ).fetchall()
    u_rows = conn.execute(
        sql.SQL(
            "SELECT id, permit_type_id, name, description, fee_amount, "
            "       requires_plans, requires_coi, requires_survey, sort_order, is_active, gl_account_code, "
            "       upfront_fee_cents, escrow_cents "
            "FROM permit_uses {}ORDER BY sort_order ASC, name ASC"
        ).format(where)
    ).fetchall()
    types = [
        {
            "id": r[0],
            "name": r[1],
            "description": r[2],
            "sort_order": r[3],
            "is_active": bool(r[4]),
            "kind": r[5] or "construction",
            "expiration_rule": r[6] or "none",
            "required_fields": list(r[7]) if isinstance(r[7], list) else ["property_address"],
            "custom_fields": list(r[8]) if isinstance(r[8], list) else [],
            "workflow_template": _effective_workflow_template(r[9], r[5] or "construction"),
            "pricing_mode": r[10] or "quote_required",
            "base_fee_cents": r[11],
            "state_surcharge_cents": int(r[12] or 0),
            "auto_issue_on_payment": bool(r[13]),
            "requires_as_built": bool(r[14]),
            "as_built_requirements_text": r[15] or "",
            "as_built_approver_role": r[16] or "city_engineer",
        }
        for r in t_rows
    ]
    from ..spots_core import spot_sold_permit_types

    sold_by_spot = spot_sold_permit_types(conn)
    for t in types:
        t["sold_by_spot"] = t["id"] in sold_by_spot
    uses = [
        {
            "id": r[0],
            "permit_type_id": r[1],
            "name": r[2],
            "description": r[3],
            "fee_amount": r[4],
            "requires_plans": bool(r[5]),
            "requires_coi": bool(r[6]),
            "requires_survey": bool(r[7]),
            "sort_order": r[8],
            "is_active": bool(r[9]),
            "gl_account_code": r[10] or "",
            "upfront_fee_cents": r[11],
            "escrow_cents": int(r[12] or 0),
        }
        for r in u_rows
    ]
    return {"settings": _load_settings(conn), "types": types, "uses": uses}


_SATISFIED_PREREQ_STATUSES = {"approved", "issued", "completed"}


def _hydrate_links(conn, ids: list[int]) -> dict[int, list[dict]]:
    link_rows = conn.execute(
        "SELECT l.id, l.source_permit_id, l.target_permit_id, l.link_type, l.notes, "
        "       sp.permit_number, sp.permit_type_name, sp.permit_use_name, sp.status, sp.property_address, sp.project_name, "
        "       tp.permit_number, tp.permit_type_name, tp.permit_use_name, tp.status, tp.property_address, tp.project_name "
        "FROM permit_links l "
        "JOIN permits sp ON sp.id = l.source_permit_id "
        "JOIN permits tp ON tp.id = l.target_permit_id "
        "WHERE l.source_permit_id = ANY(%s) OR l.target_permit_id = ANY(%s) "
        "ORDER BY l.id ASC",
        (ids, ids),
    ).fetchall()
    links_by_permit: dict[int, list[dict]] = {}
    id_set = set(ids)
    for lr in link_rows:
        lid, src_id, tgt_id, ltype, notes = lr[0], lr[1], lr[2], lr[3], lr[4]
        if src_id in id_set:
            links_by_permit.setdefault(src_id, []).append({
                "link_id": lid,
                "permit_id": tgt_id,
                "permit_number": lr[11],
                "permit_type_name": lr[12],
                "permit_use_name": lr[13],
                "status": lr[14],
                "property_address": lr[15],
                "project_name": lr[16],
                "direction": "enables" if ltype == "enables" else "related",
                "link_type": ltype,
                "notes": notes,
            })
        if tgt_id in id_set:
            links_by_permit.setdefault(tgt_id, []).append({
                "link_id": lid,
                "permit_id": src_id,
                "permit_number": lr[5],
                "permit_type_name": lr[6],
                "permit_use_name": lr[7],
                "status": lr[8],
                "property_address": lr[9],
                "project_name": lr[10],
                "direction": "prerequisite" if ltype == "enables" else "related",
                "link_type": ltype,
                "notes": notes,
            })
    return links_by_permit


def _required_documents_by_use(conn, use_ids: list[int]) -> dict[int, list[tuple[str, str]]]:
    """For each catalog item, the (category, matching word) of every document it asks for."""
    if not use_ids:
        return {}
    rows = conn.execute(
        "SELECT id, requires_plans, requires_coi, requires_survey FROM permit_uses WHERE id = ANY(%s)", (use_ids,)
    ).fetchall()
    wanted = (("Design Plans", "plan"), ("Certificate of Insurance", "insurance"), ("Land Survey / Photos", "survey"))
    return {r[0]: [doc for doc, needed in zip(wanted, r[1:4], strict=True) if needed] for r in rows}


def _contractors_with_insurance(conn, contractor_ids: list[int]) -> set[int]:
    if not contractor_ids:
        return set()
    rows = conn.execute(
        "SELECT id FROM contractor_licenses WHERE id = ANY(%s) AND coi_object_key <> ''", (contractor_ids,)
    ).fetchall()
    return {r[0] for r in rows}


def _permit_documents(conn, ids: list[int]) -> dict[int, list[dict]]:
    """Documents, by permit."""
    doc_rows = conn.execute(
        "SELECT id, permit_id, doc_category, title, filename, content_type, "
        "       size_bytes, uploaded_by, created_at, inspection_id, revision_round, is_superseded "
        "FROM permit_documents WHERE permit_id = ANY(%s) ORDER BY id ASC",
        (ids,),
    ).fetchall()
    docs_by_permit: dict[int, list[dict]] = {}
    for d in doc_rows:
        docs_by_permit.setdefault(d[1], []).append({
            "id": d[0],
            "permit_id": d[1],
            "doc_category": d[2],
            "title": d[3],
            "filename": d[4],
            "content_type": d[5],
            "size_bytes": d[6],
            "uploaded_by": d[7],
            "created_at": d[8].isoformat() if d[8] else None,
            "inspection_id": d[9],
            "revision_round": d[10] if d[10] is not None else 1,
            "is_superseded": bool(d[11]),
        })
    return docs_by_permit


def _permit_workflow_steps(conn, ids: list[int], include_internal: bool) -> dict[int, list[dict]]:
    """Review steps, by permit."""
    wf_rows = conn.execute(
        "SELECT id, permit_id, step_name, department, assigned_to, status, notes, completed_at, created_at "
        "FROM permit_workflow_steps WHERE permit_id = ANY(%s) ORDER BY id ASC",
        (ids,),
    ).fetchall()
    wf_by_permit: dict[int, list[dict]] = {}
    for w in wf_rows:
        wf_by_permit.setdefault(w[1], []).append({
            "id": w[0],
            "permit_id": w[1],
            "step_name": w[2],
            "department": w[3],
            "assigned_to": w[4] if include_internal else "",
            "status": w[5],
            "notes": w[6] if include_internal else "",
            "completed_at": w[7].isoformat() if w[7] else None,
            "created_at": w[8].isoformat() if w[8] else None,
        })
    return wf_by_permit


def _permit_inspections(conn, ids: list[int]) -> dict[int, list[dict]]:
    """Inspections, by permit."""
    insp_rows = conn.execute(
        "SELECT id, permit_id, inspection_type, scheduled_date, requested_window, inspector, result, notes, checklist, signature_data, signed_by, completed_at, created_at "
        "FROM permit_inspections WHERE permit_id = ANY(%s) ORDER BY id ASC",
        (ids,),
    ).fetchall()
    insp_by_permit: dict[int, list[dict]] = {}
    for ins in insp_rows:
        insp_by_permit.setdefault(ins[1], []).append({
            "id": ins[0],
            "permit_id": ins[1],
            "inspection_type": ins[2],
            "scheduled_date": ins[3],
            "requested_window": ins[4] or "",
            "inspector": ins[5],
            "result": ins[6],
            "notes": ins[7],
            "checklist": ins[8] if isinstance(ins[8], list) else [],
            "signature_data": ins[9] or "",
            "signed_by": ins[10] or "",
            "completed_at": ins[11].isoformat() if ins[11] else None,
            "created_at": ins[12].isoformat() if ins[12] else None,
        })
    return insp_by_permit


def _permit_messages(conn, ids: list[int], include_internal: bool) -> dict[int, list[dict]]:
    """Messages the reader may see, by permit."""
    msg_rows = conn.execute(
        "SELECT id, permit_id, sender_username, sender_role, is_internal, body, created_at "
        "FROM permit_messages WHERE permit_id = ANY(%s) ORDER BY id ASC",
        (ids,),
    ).fetchall()
    msgs_by_permit: dict[int, list[dict]] = {}
    for m in msg_rows:
        if m[4] and not include_internal:
            continue
        msgs_by_permit.setdefault(m[1], []).append({
            "id": m[0],
            "permit_id": m[1],
            "sender_username": m[2],
            "sender_role": m[3],
            "is_internal": bool(m[4]),
            "body": m[5],
            "created_at": m[6].isoformat() if m[6] else None,
        })
    return msgs_by_permit


def _permit_activity(conn, ids: list[int]) -> dict[int, list[dict]]:
    """Activity log entries, by permit."""
    log_rows = conn.execute(
        "SELECT id, permit_id, action, actor_username, note, created_at "
        "FROM permit_activity_log WHERE permit_id = ANY(%s) ORDER BY id ASC",
        (ids,),
    ).fetchall()
    logs_by_permit: dict[int, list[dict]] = {}
    for l in log_rows:
        logs_by_permit.setdefault(l[1], []).append({
            "id": l[0],
            "action": l[2],
            "actor": l[3],
            "note": l[4],
            "created_at": l[5].isoformat() if l[5] else None,
        })
    return logs_by_permit


def _permit_fees(conn, ids: list[int], include_internal: bool) -> dict[int, list[dict]]:
    """Fee ledger entries, by permit."""
    fee_rows = conn.execute(
        "SELECT id, permit_id, entry_type, description, amount_cents, payment_method, "
        "       reference_number, recorded_by, notes, category, status, invoice_ref, paid_at, created_at "
        "FROM permit_fee_entries WHERE permit_id = ANY(%s) ORDER BY id ASC",
        (ids,),
    ).fetchall()
    fees_by_permit: dict[int, list[dict]] = {}
    for fe in fee_rows:
        fees_by_permit.setdefault(fe[1], []).append({
            "id": fe[0],
            "permit_id": fe[1],
            "entry_type": fe[2],
            "description": fe[3],
            "amount_cents": fe[4],
            "payment_method": fe[5] or "",
            "reference_number": fe[6] or "",
            "recorded_by": (fe[7] or "") if include_internal else "",
            "notes": (fe[8] or "") if include_internal else "",
            "category": fe[9] or "other",
            "status": fe[10] or "unpaid",
            "invoice_ref": fe[11] or "",
            "paid_at": fe[12].isoformat() if fe[12] else None,
            "created_at": fe[13].isoformat() if fe[13] else None,
        })
    return fees_by_permit


def _permit_watchers(conn, ids: list[int]) -> dict[int, list[dict]]:
    """Active staff watching each permit."""
    watchers_by_permit: dict[int, list[dict]] = {}
    w_rows = conn.execute(
        "SELECT pw.permit_id, u.id, u.username, u.role, u.email "
        "FROM permit_watchers pw "
        "JOIN users u ON u.id = pw.user_id "
        "WHERE pw.permit_id = ANY(%s) AND u.is_active = TRUE "
        "ORDER BY u.username ASC",
        (ids,),
    ).fetchall()
    for w in w_rows:
        watchers_by_permit.setdefault(w[0], []).append({
            "user_id": w[1],
            "username": w[2],
            "role": w[3],
            "email": w[4] or "",
        })
    return watchers_by_permit


def _permit_type_meta(conn, type_ids: list[int]) -> dict[int, dict]:
    """As-built settings for these permit types."""
    if not type_ids:
        return {}
    type_meta: dict[int, dict] = {}
    t_meta_rows = conn.execute(
        "SELECT id, requires_as_built, as_built_requirements_text, as_built_approver_role "
        "FROM permit_types WHERE id = ANY(%s)",
        (type_ids,),
    ).fetchall()
    for tm in t_meta_rows:
        type_meta[tm[0]] = {
            "requires_as_built": bool(tm[1]),
            "as_built_requirements_text": tm[2] or "",
            "as_built_approver_role": tm[3] or "city_engineer",
        }
    return type_meta


def _missing_documents(r: tuple, documents: list[dict], required: list, insured: set) -> list[str]:
    """The required document categories the permit does not have yet."""
    on_file = " ".join(d["doc_category"].lower() for d in documents if not d["is_superseded"])
    # A registered contractor's certificate covers the permit.
    if len(r) > 37 and r[37] in insured:
        on_file += " insurance"
    missing_docs = [category for category, word in required if word not in on_file]
    return missing_docs


def _fee_summary(r: tuple, f_entries: list[dict]) -> dict:
    """Ledger totals, including what is still owed into escrow."""
    fee_summary = compute_permit_ledger_cents(
        f_entries if r[21] == "draft" else _with_quoted_fee(f_entries, r[22], r[23])
    )
    escrow_required = int(r[43] or 0) if len(r) > 43 else 0
    fee_summary["escrow_required_cents"] = escrow_required
    # Counts deposits, not the balance held, so releasing escrow does not ask for it again.
    fee_summary["escrow_due_cents"] = max(0, escrow_required - fee_summary["escrow_deposited_cents"])
    return fee_summary


def _permit_fields(r: tuple, include_internal: bool, type_info: dict, today: date) -> dict:
    """The values that come from the permit row itself and its type."""
    return {
        "id": r[0],
        "permit_number": r[1],
        "applicant_user_id": r[2],
        "applicant_username": r[3],
        "permit_type_id": r[4],
        "permit_use_id": r[5],
        "permit_type_name": r[6],
        "permit_use_name": r[7],
        "applicant_name": r[8],
        "applicant_email": r[9],
        "applicant_phone": r[10],
        "property_address": r[11],
        "building_name": r[12],
        "suite_name": r[13],
        "parcel_id": r[14],
        "owner_name": r[15],
        "contractor_name": r[16],
        "contractor_license": r[17],
        "project_description": r[18],
        "estimated_value": r[19],
        "accepted_terms": bool(r[20]),
        "status": r[21],
        "fee_amount": r[22],
        "payment_status": r[23],
        "review_notes": r[24],
        "reviewed_by": r[25] if include_internal else "",
        "assigned_to": r[26] if include_internal else "",
        "created_at": r[27].isoformat() if r[27] else None,
        "updated_at": r[28].isoformat() if r[28] else None,
        "issued_at": r[29].isoformat() if r[29] else None,
        "closed_at": r[30].isoformat() if r[30] else None,
        "expires_at": r[31].isoformat() if r[31] else None,
        "permit_kind": r[32] or "construction",
        "renewed_from_id": r[33],
        "project_name": r[34] or "",
        "custom_data": dict(r[35]) if isinstance(r[35], dict) else {},
        "planning_data": _visible_planning_data(r[36] if len(r) > 36 else None, include_internal),
        "contractor_id": r[37] if len(r) > 37 else None,
        "as_built_status": (r[38] if len(r) > 38 and r[38] else "not_required"),
        "as_built_approved_by": (r[39] if len(r) > 39 and r[39] else ""),
        "as_built_approved_at": r[40].isoformat() if len(r) > 40 and r[40] else None,
        "parcel_verified": bool(len(r) > 41 and r[41]),
        "assessment_final_date": r[42].isoformat() if len(r) > 42 and r[42] else None,
        "requires_as_built": bool(type_info.get("requires_as_built", False)),
        "as_built_requirements_text": type_info.get("as_built_requirements_text", ""),
        "as_built_approver_role": type_info.get("as_built_approver_role", "city_engineer"),
        "statutory_clock": _compute_statutory_clock(r[36] if len(r) > 36 else {}, r[21], today),
    }


def _hydrate_permits(conn, rows: list[tuple], include_internal: bool = True) -> list[dict]:
    if not rows:
        return []
    ids = [r[0] for r in rows]
    docs_by_permit = _permit_documents(conn, ids)
    wf_by_permit = _permit_workflow_steps(conn, ids, include_internal)
    insp_by_permit = _permit_inspections(conn, ids)
    msgs_by_permit = _permit_messages(conn, ids, include_internal)
    logs_by_permit = _permit_activity(conn, ids)
    links_by_permit = _hydrate_links(conn, ids)
    fees_by_permit = _permit_fees(conn, ids, include_internal)
    watchers_by_permit = _permit_watchers(conn, ids) if include_internal else {}
    type_meta = _permit_type_meta(conn, list({r[4] for r in rows if r[4] is not None}))
    required_docs = _required_documents_by_use(conn, sorted({r[5] for r in rows if r[5]}))
    insured = _contractors_with_insurance(conn, sorted({r[37] for r in rows if len(r) > 37 and r[37]}))

    today = city_today(conn)
    out = []
    for r in rows:
        documents = docs_by_permit.get(r[0], [])
        permit_links = links_by_permit.get(r[0], [])
        unmet_prereqs = [
            lp for lp in permit_links
            if lp["direction"] == "prerequisite" and lp["status"] not in _SATISFIED_PREREQ_STATUSES
        ]
        f_entries = fees_by_permit.get(r[0], [])
        out.append({
            **_permit_fields(r, include_internal, type_meta.get(r[4], {}), today),
            "linked_permits": permit_links,
            "unmet_prerequisites": unmet_prereqs,
            "documents": documents,
            "missing_documents": _missing_documents(r, documents, required_docs.get(r[5], []), insured),
            "workflow_steps": wf_by_permit.get(r[0], []),
            "inspections": insp_by_permit.get(r[0], []),
            "messages": msgs_by_permit.get(r[0], []),
            "activity_log": logs_by_permit.get(r[0], []) if include_internal else [],
            "fee_entries": f_entries,
            "fee_summary": _fee_summary(r, f_entries),
            "watchers": watchers_by_permit.get(r[0], []) if include_internal else [],
        })
    return out


def _visible_planning_data(raw: Any, include_internal: bool) -> dict:
    """Planning data for the reader. Neighbors' details and agenda bookkeeping are for staff only."""
    data = dict(raw) if isinstance(raw, dict) else {}
    if not include_internal:
        for key in ("abutting_owners", "agenda_backlog_id"):
            data.pop(key, None)
    return data


def _compute_statutory_clock(planning_data: dict | None, status: str, today: date) -> dict:
    pd = planning_data if isinstance(planning_data, dict) else {}
    comp_raw = str(pd.get("complete_date") or "").strip()
    if not comp_raw:
        return {"started": False, "statutory_days": 60, "deadline_date": "", "days_remaining": None, "urgency": "not_started"}
    try:
        comp_d = date.fromisoformat(comp_raw)
    except ValueError:
        return {"started": False, "statutory_days": 60, "deadline_date": "", "days_remaining": None, "urgency": "not_started"}
    extended = bool(pd.get("extended_60_days"))
    stat_days = 120 if extended else 60
    deadline = comp_d + timedelta(days=stat_days)
    is_final = status in ("issued", "denied", "closed")
    days_rem = (deadline - today).days
    if is_final:
        urgency = "completed"
    elif days_rem < 0:
        urgency = "overdue"
    elif days_rem <= 14:
        urgency = "warning"
    else:
        urgency = "ok"
    return {
        "started": True,
        "complete_date": comp_raw,
        "extended_60_days": extended,
        "statutory_days": stat_days,
        "deadline_date": deadline.isoformat(),
        "days_remaining": days_rem,
        "urgency": urgency,
    }


def _clean_planning_data(raw: dict[str, Any] | None) -> dict[str, Any]:  # noqa: C901
    if not isinstance(raw, dict):
        return {}
    out: dict[str, Any] = {}
    for k in (
        "complete_date", "extension_notice_date", "zoning_district",
        "planning_commission_date", "public_hearing_date",
        "neighbor_notice_sent_date", "council_hearing_date", "conditions_of_approval",
    ):
        max_len = 10000 if k == "conditions_of_approval" else 200
        v = str(raw.get(k) or "").strip()[:max_len]
        if k.endswith("_date") and v:
            try:
                date.fromisoformat(v)
            except ValueError:
                raise HTTPException(status_code=400, detail=f"{k.replace('_', ' ').title()} must be YYYY-MM-DD") from None
        out[k] = v
    out["extended_60_days"] = bool(raw.get("extended_60_days"))
    if raw.get("agenda_backlog_id"):
        out["agenda_backlog_id"] = int(raw["agenda_backlog_id"])
    abut = []
    if isinstance(raw.get("abutting_owners"), list):
        if len(raw["abutting_owners"]) > 500:
            raise HTTPException(status_code=400, detail="Abutting owners list exceeds maximum of 500 entries")
        for entry in raw["abutting_owners"][:500]:
            if not isinstance(entry, dict):
                continue
            nm = str(entry.get("name") or "").strip()[:200]
            ad = str(entry.get("address") or "").strip()[:200]
            pid = str(entry.get("parcel_id") or "").strip()[:200]
            if nm or ad:
                abut.append({"name": nm, "address": ad, "parcel_id": pid})
    out["abutting_owners"] = abut
    return out


_PERMIT_COLS = (
    "id, permit_number, applicant_user_id, applicant_username, "
    "permit_type_id, permit_use_id, permit_type_name, permit_use_name, "
    "applicant_name, applicant_email, applicant_phone, "
    "property_address, building_name, suite_name, parcel_id, owner_name, "
    "contractor_name, contractor_license, project_description, estimated_value, "
    "accepted_terms, status, fee_amount, payment_status, review_notes, reviewed_by, "
    "assigned_to, created_at, updated_at, issued_at, closed_at, expires_at, "
    "permit_kind, renewed_from_id, project_name, custom_data, planning_data, contractor_id, "
    "as_built_status, as_built_approved_by, as_built_approved_at, parcel_verified_by, "
    "assessment_final_date, escrow_required_cents"
)


def _get_permit_or_404(conn, permit_id: int, include_internal: bool = True) -> dict:
    row = conn.execute(
        sql.SQL("SELECT {} FROM permits WHERE id = %s").format(sql.SQL(_PERMIT_COLS)),
        (permit_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Permit not found")
    return _hydrate_permits(conn, [row], include_internal=include_internal)[0]


def _check_permit_access(permit: dict, user: dict) -> None:
    if has_permission(user, "permits.manage"):
        return
    if permit["applicant_user_id"] == user["id"]:
        return
    raise HTTPException(status_code=403, detail="Access denied")


# ------------------------------------------------------------------ contractor & business licensing + compliance gate

_CONTRACTOR_COLS = (
    "id, license_number, business_name, license_type, contact_name, email, phone, address, "
    "license_expires_at, insurance_carrier, insurance_policy_no, insurance_expires_at, "
    "bond_amount, bond_expires_at, status, notes, created_at, updated_at, "
    "coi_filename, coi_content_type, coi_size_bytes, coi_object_key"
)


def _row_to_contractor(r, today: date) -> dict:
    issues: list[str] = []
    status = r[14] or "active"
    lic_exp = r[8]
    ins_exp = r[11]
    bond_exp = r[13]
    if status != "active":
        issues.append(f"License status is '{status}'")
    if lic_exp is not None and lic_exp < today:
        issues.append(f"License expired on {lic_exp.isoformat()}")
    if ins_exp is not None and ins_exp < today:
        issues.append(f"Liability insurance expired on {ins_exp.isoformat()}")
    if bond_exp is not None and bond_exp < today:
        issues.append(f"Surety bond expired on {bond_exp.isoformat()}")
    expiring_soon = False
    for d in (lic_exp, ins_exp, bond_exp):
        if d is not None and today <= d <= today + timedelta(days=30):
            expiring_soon = True
    coi_filename = r[18] if len(r) > 18 and r[18] else ""
    coi_content_type = r[19] if len(r) > 19 and r[19] else ""
    coi_size_bytes = int(r[20]) if len(r) > 20 and r[20] else 0
    coi_object_key = r[21] if len(r) > 21 and r[21] else ""
    return {
        "id": r[0],
        "license_number": r[1],
        "business_name": r[2],
        "license_type": r[3],
        "contact_name": r[4],
        "email": r[5],
        "phone": r[6],
        "address": r[7],
        "license_expires_at": lic_exp.isoformat() if lic_exp else "",
        "insurance_carrier": r[9],
        "insurance_policy_no": r[10],
        "insurance_expires_at": ins_exp.isoformat() if ins_exp else "",
        "bond_amount": r[12],
        "bond_expires_at": bond_exp.isoformat() if bond_exp else "",
        "status": status,
        "notes": r[15],
        "coi_filename": coi_filename,
        "coi_content_type": coi_content_type,
        "coi_size_bytes": coi_size_bytes,
        "coi_on_file": bool(coi_object_key),
        "documents": [],
        "compliant": len(issues) == 0,
        "expiring_soon": expiring_soon,
        "compliance_issues": issues,
        "created_at": r[16].isoformat() if r[16] else None,
        "updated_at": r[17].isoformat() if r[17] else None,
    }


def _check_contractor_compliance(
    conn,
    license_number: str = "",
    contractor_id: int | None = None,
    *,
    include_private: bool = True,
) -> dict:
    lic = (license_number or "").strip()
    if contractor_id is not None:
        row = conn.execute(
            sql.SQL("SELECT {} FROM contractor_licenses WHERE id = %s").format(
                sql.SQL(_CONTRACTOR_COLS)
            ),
            (contractor_id,),
        ).fetchone()
    elif lic:
        row = conn.execute(
            sql.SQL("SELECT {} FROM contractor_licenses WHERE LOWER(license_number) = LOWER(%s)").format(
                sql.SQL(_CONTRACTOR_COLS)
            ),
            (lic,),
        ).fetchone()
    else:
        return {"matched": False, "compliant": True, "issues": [], "contractor": None}
    if not row:
        return {
            "matched": False,
            "compliant": True,
            "issues": [],
            "message": "Not found in local city contractor registry (will be verified by staff during review).",
            "contractor": None,
        }
    c = _row_to_contractor(row, city_today(conn))
    if include_private:
        _attach_contractor_documents(conn, [c])
        contractor_out = c
    else:
        contractor_out = {
            "id": c["id"],
            "license_number": c["license_number"],
            "business_name": c["business_name"],
            "license_type": c["license_type"],
            "status": c["status"],
            "coi_on_file": c["coi_on_file"],
            "compliant": c["compliant"],
            "expiring_soon": c["expiring_soon"],
            "compliance_issues": c["compliance_issues"],
        }
    return {
        "matched": True,
        "compliant": c["compliant"],
        "issues": c["compliance_issues"],
        "contractor": contractor_out,
    }


def _resolve_contractor_link(
    conn,
    contractor_id: int | None,
    contractor_name: str,
    contractor_license: str,
) -> tuple[int | None, str, str]:
    """Resolve contractor_id. A matched registration supplies the name and license, so a permit always
    shows the contractor whose license and insurance are checked."""
    name = (contractor_name or "").strip()
    lic = (contractor_license or "").strip()
    if contractor_id is not None:
        row = conn.execute(
            "SELECT id, business_name, license_number FROM contractor_licenses WHERE id = %s",
            (contractor_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=400, detail="Selected contractor registration not found")
        return row[0], (row[1] or "").strip() or name, (row[2] or "").strip() or lic
    if lic:
        row = conn.execute(
            "SELECT id, business_name, license_number FROM contractor_licenses WHERE LOWER(license_number) = LOWER(%s)",
            (lic,),
        ).fetchone()
        if row:
            return row[0], (row[1] or "").strip() or name, (row[2] or "").strip() or lic
    return None, name, lic


def _next_contractor_link(conn, body, cur: dict) -> tuple[int | None, str, str]:
    """Contractor link after an edit that may send any of contractor_id, _name, and _license.

    A contractor_id of 0 or null unlinks; changing only the license looks the contractor up again.
    """
    cur_link = (cur.get("contractor_id"), cur.get("contractor_name") or "", cur.get("contractor_license") or "")
    name = body.contractor_name.strip() if body.contractor_name is not None else None
    lic = body.contractor_license.strip() if body.contractor_license is not None else None
    if "contractor_id" in body.model_fields_set:
        if body.contractor_id == 0:
            return None, name or "", lic or ""
        if body.contractor_id is None:
            return _resolve_contractor_link(conn, None, name or "", lic or "")
        if body.contractor_id != cur_link[0]:
            return _resolve_contractor_link(conn, body.contractor_id, name or "", lic or "")
    elif name is None and lic is None:
        return cur_link
    elif name == "" and lic == "":
        return None, "", ""
    next_name = cur_link[1] if name is None else name
    if lic is not None and lic.lower() != cur_link[2].lower() and "contractor_id" not in body.model_fields_set:
        return _resolve_contractor_link(conn, None, next_name, lic)
    if cur_link[0] is None:
        return _resolve_contractor_link(conn, None, next_name, cur_link[2] if lic is None else lic)
    return _resolve_contractor_link(conn, cur_link[0], next_name, cur_link[2] if lic is None else lic)


def _attach_contractor_documents(conn, contractors: list[dict]) -> list[dict]:
    if not contractors:
        return contractors
    cids = [c["id"] for c in contractors]
    rows = conn.execute(
        "SELECT id, contractor_id, doc_category, title, filename, content_type, size_bytes, "
        "uploaded_by, revision_round, is_superseded, created_at "
        "FROM contractor_documents WHERE contractor_id = ANY(%s) ORDER BY id ASC",
        (cids,),
    ).fetchall()
    by_cid: dict[int, list[dict]] = {}
    for d in rows:
        by_cid.setdefault(d[1], []).append({
            "id": d[0],
            "contractor_id": d[1],
            "doc_category": d[2],
            "title": d[3],
            "filename": d[4],
            "content_type": d[5],
            "size_bytes": d[6],
            "uploaded_by": d[7],
            "revision_round": d[8] if d[8] is not None else 1,
            "is_superseded": bool(d[9]),
            "created_at": d[10].isoformat() if d[10] else None,
        })
    for c in contractors:
        c["documents"] = by_cid.get(c["id"], [])
    return contractors


def _sync_contractor_active_coi(conn, contractor_id: int) -> None:
    active = conn.execute(
        "SELECT filename, content_type, size_bytes, object_key "
        "FROM contractor_documents "
        "WHERE contractor_id = %s AND doc_category = 'Certificate of Insurance' AND COALESCE(is_superseded, FALSE) = FALSE "
        "ORDER BY id DESC LIMIT 1",
        (contractor_id,),
    ).fetchone()
    if active:
        conn.execute(
            "UPDATE contractor_licenses SET "
            "coi_filename = %s, coi_content_type = %s, coi_size_bytes = %s, coi_object_key = %s, updated_at = now() "
            "WHERE id = %s",
            (active[0], active[1], active[2], active[3], contractor_id),
        )
    else:
        conn.execute(
            "UPDATE contractor_licenses SET "
            "coi_filename = '', coi_content_type = '', coi_size_bytes = 0, coi_object_key = '', updated_at = now() "
            "WHERE id = %s",
            (contractor_id,),
        )


# ------------------------------------------------------------------ itemized fee ledger, escrow & receipts

def _resolve_applicant_email(conn, permit: dict) -> str:
    """Address for notices to the applicant, or "" when there is none that may be used.

    An address typed by an applicant is unproven, so notices go to the verified address of the
    applicant's account. An address entered by staff is used as entered.
    """
    typed = (permit.get("applicant_email") or "").strip()
    row = conn.execute(
        "SELECT p.applicant_email_set_by, p.applicant_user_id, p.applicant_username, "
        "u.email, COALESCE(u.email_verified, FALSE), u.role, u.permissions "
        "FROM permits p LEFT JOIN users u ON u.id = p.applicant_user_id WHERE p.id = %s",
        (permit["id"],),
    ).fetchone()
    if not row:
        return ""
    set_by, user_id, username, account_email, verified, role, grants = row
    is_staff = bool(role) and has_permission(
        {"permissions": effective_permissions(role, grants if isinstance(grants, list) else None)}, "permits.manage"
    )
    # Imported records have no applicant account at all.
    entered_by_staff = bool(set_by) or is_staff or (user_id is None and not username)
    account = (account_email or "").strip() if verified or is_staff else ""
    email = (typed if entered_by_staff else "") or account
    return email if "@" in email else ""


def link_counter_applications(conn, *, permit_id: int | None = None, user_id: int | None = None) -> None:
    """Give a resident the permits staff entered for them at the counter.

    Only an address the resident has verified counts, and only when staff typed it on a permit that a staff
    account owns, so nobody can reach a permit by claiming an address or by editing one.
    Pass a permit after staff save it, or a user after they verify their address.
    """
    conn.execute(
        "UPDATE permits p SET applicant_user_id = u.id, applicant_username = u.username "
        "FROM users u, users owner "
        "WHERE owner.id = p.applicant_user_id AND owner.role NOT IN ('applicant', 'read_only') "
        "AND p.applicant_email_set_by <> '' AND TRIM(p.applicant_email) <> '' AND p.status <> 'draft' "
        "AND LOWER(TRIM(u.email)) = LOWER(TRIM(p.applicant_email)) "
        "AND u.role = 'applicant' AND u.is_active = TRUE AND u.email_verified = TRUE "
        "AND (SELECT COUNT(*) FROM users o WHERE LOWER(TRIM(o.email)) = LOWER(TRIM(u.email)) "
        "     AND o.is_active = TRUE AND o.email_verified = TRUE) = 1 "
        "AND (%s::bigint IS NULL OR p.id = %s) AND (%s::bigint IS NULL OR u.id = %s)",
        (permit_id, permit_id, user_id, user_id),
    )


def _applicant_notice_allowed(email: str) -> bool:
    """Limit the notices an applicant's own actions can send to one address."""
    from ..rate_limit import is_rate_limiting_enabled, rate_limiter
    from ..tenancy import get_current_tenant_slug

    if not is_rate_limiting_enabled():
        return True
    tenant = (get_current_tenant_slug() or "default").lower().strip()
    allowed, _, _ = rate_limiter.check("permit_applicant_email", f"{tenant}:{email.strip().lower()}", 10, 3600)
    return allowed


_AS_BUILT_ROLE_LABELS = {
    "building_inspector": "Building Inspector",
    "city_engineer": "City Engineer",
    "zoning_admin": "Zoning Admin",
    "clerk": "clerk",
}


def _as_built_approver_filter(approver_role: str) -> tuple[str, tuple]:
    """SQL condition and parameters selecting the staff who hold an as-built approver role."""
    key = (approver_role or "city_engineer").strip().lower()
    return (
        "(LOWER(title) LIKE %s OR (%s = 'clerk' AND role IN ('admin', 'admin_staff')))",
        (f"%{key.replace('_', ' ')}%", key),
    )


def _require_as_built_approver(conn, permit: dict, user: dict) -> None:
    """Only the permit type's as-built approver, or an administrator, may decide on the drawing."""
    if user.get("role") == "admin":
        return
    role = permit.get("as_built_approver_role") or "city_engineer"
    condition, params = _as_built_approver_filter(role)
    if not conn.execute(f"SELECT 1 FROM users WHERE id = %s AND is_active = TRUE AND {condition}", (user["id"], *params)).fetchone():
        raise HTTPException(
            status_code=403,
            detail=f"As-built drawings for this permit type are reviewed by the {_AS_BUILT_ROLE_LABELS.get(role, role)} or an administrator",
        )


def _permit_payment_received(conn, permit: dict) -> bool:
    """True once any money has been recorded for the permit."""
    if permit.get("payment_status") == "paid":
        return True
    return bool(
        conn.execute(
            "SELECT 1 FROM permit_fee_entries WHERE permit_id = %s "
            "AND (entry_type IN ('payment', 'refund', 'escrow_deposit') OR (entry_type = 'fee' AND status = 'paid')) LIMIT 1",
            (permit["id"],),
        ).fetchone()
    )


def _carry_draft_payment(conn, permit_id: int, recorded_by: str, *, replaces_quote: bool) -> bool:
    """Keep money recorded on a draft when it is submitted, so the applicant is billed only the difference.

    `replaces_quote` is set when the permit type's own fees are about to be added in place of the quote.
    """
    paid = conn.execute("SELECT 1 FROM permits WHERE id = %s AND payment_status = 'paid'", (permit_id,)).fetchone()
    added = bool(paid) and _ensure_quoted_fee_entry(conn, permit_id, recorded_by)
    if replaces_quote:
        conn.execute(
            "DELETE FROM permit_fee_entries WHERE permit_id = %s AND entry_type = 'fee' AND description = %s",
            (permit_id, QUOTED_FEE_DESCRIPTION),
        )
    if added:
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "SELECT id, 'Payment Carried Over', %s, 'Marked paid at ' || fee_amount || ' before submission. "
            "Confirm the amount received before issuing.' FROM permits WHERE id = %s",
            (recorded_by, permit_id),
        )
    return added


def _notify_permit_staff(
    event_key: str,
    permit: dict,
    action_label: str,
    details: str,
    actor: str,
    *,
    request: Request | None = None,
    conn=None,
) -> None:
    """Queue a staff group notification and per-permit watcher emails with a direct link to the permit.

    With ``conn`` they are saved in the caller's transaction. Without it, this is best effort.
    """
    if conn is None:
        try:
            with pool.connection() as own, own.transaction():
                _notify_permit_staff(event_key, permit, action_label, details, actor, request=request, conn=own)
        except Exception:
            logger.warning("Failed notifying staff about permit %s", permit.get("id"), exc_info=True)
        return
    pnum = permit.get("permit_number") or f"#{permit.get('id')}"
    addr = permit.get("property_address") or ""
    header = f"Permit {pnum} ({addr})" if addr else f"Permit {pnum}"
    body_lines = [f"{header} was updated by {actor}.", f"Update: {action_label}"]
    if details:
        body_lines.append(details)
    subject = f"[DocketHall] Permit {pnum} — {action_label}"
    body_text = "\n".join(body_lines)
    link = f"/app#permits-review/{permit['id']}"
    send_notification_email(
        event_key,
        subject,
        body_text,
        link_path=link,
        request=request,
        conn=conn,
    )
    from ..integrations import _resolve_event_recipients

    group_emails = {e.lower() for e in _resolve_event_recipients(conn, event_key)}
    w_rows = conn.execute(
        "SELECT u.email FROM permit_watchers pw "
        "JOIN users u ON u.id = pw.user_id "
        "WHERE pw.permit_id = %s AND u.is_active = TRUE AND u.email <> '' "
        "AND u.role NOT IN ('applicant', 'read_only')",
        (permit["id"],),
    ).fetchall()
    watcher_emails = [r[0].strip() for r in w_rows if r[0] and r[0].strip().lower() not in group_emails]
    if watcher_emails:
        send_direct_email(
            watcher_emails,
            subject,
            body_text,
            link_path=link,
            request=request,
            conn=conn,
        )


def build_external_payment_url(base_url: str, permit: dict) -> str:  # noqa: C901
    """Build an external payment portal URL (with CP Teller query-string pre-fill when applicable)."""
    raw = (base_url or "").strip()
    if not raw:
        return ""
    import urllib.parse
    parsed = urllib.parse.urlsplit(raw)
    host = (parsed.hostname or "").lower()
    if not (host == "cpteller.com" or host.endswith(".cpteller.com")):
        return raw

    params = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    pnum = (permit.get("permit_number") or "").strip()
    if pnum:
        params["Account"] = [f"~{pnum}"]
        params["Comments"] = [pnum]
    fee_raw = (permit.get("fee_amount") or "").strip()
    m_amt = re.match(r"^\$?\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)\s*$", fee_raw)
    if m_amt:
        summary = permit.get("fee_summary") or {}
        if summary.get("fees_assessed_cents"):
            balance = int(summary.get("balance_due_cents") or 0)
            if balance > 0:
                params["Amount"] = [f"{balance / 100:.2f}"]
        else:
            params["Amount"] = [m_amt.group(1).replace(",", "")]
    full_name = (permit.get("applicant_name") or "").strip()
    if full_name:
        parts = full_name.split(None, 1)
        params["FirstName"] = [parts[0]]
        if len(parts) > 1:
            params["LastName"] = [parts[1]]
    addr = (permit.get("property_address") or "").strip()
    if addr:
        params["Address1"] = [addr]
    email = (permit.get("applicant_email") or "").strip()
    if email:
        params["Email"] = [email]
    phone = (permit.get("applicant_phone") or "").strip()
    if phone:
        params["Phone"] = [phone]
    new_query = urllib.parse.urlencode(params, doseq=True)
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, new_query, parsed.fragment))


def _has_payable_fee(permit: dict) -> bool:
    """Return True when the permit is unpaid and has a positive dollar balance."""
    if (permit.get("payment_status") or "unpaid") != "unpaid":
        return False
    summary = permit.get("fee_summary") or {}
    if summary.get("fees_assessed_cents"):
        return int(summary.get("balance_due_cents") or 0) > 0
    return parse_fee_cents(permit.get("fee_amount") or "") > 0


def _build_payment_context(conn, permit: dict) -> dict:
    """Gather payment link/instructions for an unpaid permit with a known fee."""
    if not _has_payable_fee(permit):
        return {"payable": False, "pay_url": "", "stripe_enabled": False, "instructions": ""}
    settings = _load_settings(conn)
    pay_url = build_external_payment_url(settings.get("payment_url", ""), permit)
    stripe_enabled = bool(_load_stripe_row(conn).get("enabled"))
    return {
        "payable": True,
        "pay_url": pay_url,
        "stripe_enabled": stripe_enabled,
        "instructions": (settings.get("payment_instructions") or "").strip(),
    }


def _payment_amount_text(permit: dict) -> str:
    summary = permit.get("fee_summary") or {}
    if summary.get("payments_cents") or summary.get("waivers_cents"):
        return f"${int(summary.get('balance_due_cents') or 0) / 100:,.2f}"
    return (permit.get("fee_amount") or "").strip()


def _payment_instruction_lines(pay_ctx: dict) -> list[str]:
    lines = []
    if pay_ctx.get("stripe_enabled"):
        lines.append("Please sign in to DocketHall to pay online by card.")
    elif pay_ctx.get("pay_url"):
        lines.append(f"Pay online: {pay_ctx['pay_url']}")
    if pay_ctx.get("instructions"):
        lines.append(f"Payment Instructions: {pay_ctx['instructions']}")
    return lines


def payment_request_text(permit: dict, pay_ctx: dict) -> str:
    """A payment request to include in another applicant email, or "" when nothing is payable."""
    if not pay_ctx.get("payable"):
        return ""
    return "\n\n".join([f"Amount due: {_payment_amount_text(permit)}", *_payment_instruction_lines(pay_ctx)])


def escrow_notice(permit: dict) -> str:
    """A paragraph for applicant emails about an escrow deposit still owed, or ""."""
    due = int((permit.get("fee_summary") or {}).get("escrow_due_cents") or 0)
    if due <= 0:
        return ""
    return f"\n\nA refundable escrow deposit of ${due / 100:,.2f} is also required before the permit can be issued. Contact the city to pay it."


def _send_permit_payment_request(
    applicant_email: str,
    permit: dict,
    pay_ctx: dict,
    *,
    request: Request | None = None,
    balance_due_text: str = "",
    conn=None,
) -> None:
    """Email a payment request to the applicant when a payable fee is set."""
    if not applicant_email or not pay_ctx.get("payable"):
        return
    pnum = permit.get("permit_number") or f"#{permit.get('id')}"
    amt_label = balance_due_text or _payment_amount_text(permit)
    lines = [
        f"A fee of {amt_label} has been assessed for your permit application {pnum} "
        f"({permit.get('permit_type_name', '')} — {permit.get('permit_use_name', '')}) "
        f"for {permit.get('property_address', '')}.",
        *_payment_instruction_lines(pay_ctx),
    ]
    send_direct_email(
        [applicant_email],
        f"[DocketHall] Payment Request for Permit {pnum}: {amt_label}",
        "\n\n".join(lines),
        link_path="/app#my-permits",
        request=request,
        conn=conn,
    )


def compute_permit_ledger_cents(entries) -> dict[str, int]:  # noqa: C901
    """Compute permit fee, adjustment, waiver, payment, refund, and escrow totals in integer cents.

    Accepts either dicts (keys: entry_type, amount_cents, status) or 3-tuples
    (entry_type, amount_cents, status).
    """
    fees = 0
    adjustments = 0
    waivers = 0
    payment_rows = 0
    paid_fee_rows = 0
    refunds = 0
    escrow_dep = 0
    escrow_ref = 0
    for item in entries:
        if isinstance(item, dict):
            etype = item.get("entry_type") or ""
            amt = int(item.get("amount_cents") or 0)
            st = item.get("status") or ""
        else:
            etype = item[0] or ""
            amt = int(item[1] or 0)
            st = item[2] or ""
        if etype == "fee":
            fees += amt
            if st == "waived":
                waivers += amt
            elif st == "paid":
                paid_fee_rows += amt
        elif etype == "adjustment":
            adjustments += amt
        elif etype == "waiver":
            waivers += amt
        elif etype == "payment":
            payment_rows += amt
        elif etype == "refund":
            refunds += amt
        elif etype == "escrow_deposit":
            escrow_dep += amt
        elif etype == "escrow_refund":
            escrow_ref += amt

    fees_assessed = max(0, fees + adjustments)
    gross_payments = max(payment_rows, paid_fee_rows)
    net_payments = max(0, gross_payments - refunds)
    balance_due = max(0, fees_assessed - waivers - net_payments)
    return {
        "fees_assessed_cents": fees_assessed,
        "waivers_cents": waivers,
        "payments_cents": net_payments,
        "refunds_cents": refunds,
        "balance_due_cents": balance_due,
        "escrow_deposited_cents": escrow_dep,
        "escrow_refunded_cents": escrow_ref,
        "escrow_held_cents": max(0, escrow_dep - escrow_ref),
    }


def _with_quoted_fee(entries: list[dict], fee_amount: str, payment_status: str) -> list[dict]:
    """Add the fee held only in `permits.fee_amount` when the ledger has no fee entry yet."""
    if any((e.get("entry_type") or "") == "fee" for e in entries):
        return entries
    cents = parse_fee_cents(fee_amount or "")
    if cents <= 0:
        return entries
    status = payment_status if payment_status in ("paid", "waived") else "unpaid"
    return [*entries, {"entry_type": "fee", "amount_cents": cents, "status": status}]


_PLAIN_FEE_RE = re.compile(r"\s*\$?\s*\d[\d,]*(\.\d{1,2})?\s*(/\s*(yr|year)|per year|annually)?\s*", re.IGNORECASE)


def quoted_fee_for_submission(listed_fee: str) -> str:
    """The listed fee when it is one plain amount, or "" when staff must work the fee out.

    Listings such as "$150 + $100/hr" or "Valuation-based: $29.50 to $5,608.75" describe a fee; they are
    not an amount an applicant can be asked to pay.
    """
    text = (listed_fee or "").strip()
    return text if _PLAIN_FEE_RE.fullmatch(text) else ""


QUOTED_FEE_DESCRIPTION = "Assessed permit fee"


def _ensure_quoted_fee_entry(conn, permit_id: int, recorded_by: str) -> bool:
    """Move a quoted `permits.fee_amount` into the ledger before any payment, waiver, or escrow entry.

    Totals are recomputed from the ledger, so without this row the quoted fee would become $0.00.
    """
    row = conn.execute(
        "SELECT fee_amount, payment_status, "
        "EXISTS (SELECT 1 FROM permit_fee_entries e WHERE e.permit_id = permits.id AND e.entry_type = 'fee'), "
        "EXISTS (SELECT 1 FROM permit_fee_entries e WHERE e.permit_id = permits.id AND e.entry_type = 'payment') "
        "FROM permits WHERE id = %s",
        (permit_id,),
    ).fetchone()
    if not row or row[2]:
        return False
    cents = parse_fee_cents(row[0] or "")
    if cents <= 0:
        return False
    status = row[1] if row[1] in ("paid", "waived") else "unpaid"
    conn.execute(
        "INSERT INTO permit_fee_entries "
        "(permit_id, entry_type, category, description, amount_cents, status, recorded_by, paid_at) "
        "VALUES (%s, 'fee', 'base_permit', %s, %s, %s, %s, CASE WHEN %s = 'paid' THEN now() ELSE NULL END)",
        (permit_id, QUOTED_FEE_DESCRIPTION, cents, status, recorded_by, status),
    )
    if status == "paid" and not row[3]:
        conn.execute(
            "INSERT INTO permit_fee_entries "
            "(permit_id, entry_type, category, description, amount_cents, status, recorded_by, paid_at) "
            "VALUES (%s, 'payment', 'base_permit', 'Payment for Assessed permit fee', %s, 'paid', %s, now())",
            (permit_id, cents, recorded_by),
        )
    return True


def _override_assessed_fee(conn, permit_id: int, status: str, new_fee: str, username: str) -> bool:
    """Make `new_fee` the assessed total of a permit that already has fee entries.

    The difference is recorded as an adjustment, so the original entries stay in the history. Returns
    False when there are no fee entries: the quoted `permits.fee_amount` is then the only record.
    """
    rows = conn.execute(
        "SELECT entry_type, amount_cents, status, category FROM permit_fee_entries WHERE permit_id = %s",
        (permit_id,),
    ).fetchall()
    if not any(r[0] == "fee" for r in rows):
        return False
    target = parse_fee_cents(new_fee)
    assessed = compute_permit_ledger_cents([r[:3] for r in rows])["fees_assessed_cents"]
    if target == assessed:
        return True
    if (status or "").strip().lower() in ("denied", "withdrawn", "expired", "closed"):
        raise HTTPException(status_code=409, detail="Cannot change the fee on a closed, denied, withdrawn, or expired permit")
    # The state surcharge and plan check fees are reported separately, so the city's share cannot go below zero.
    fixed = sum(int(r[1] or 0) for r in rows if r[0] == "fee" and r[3] in ("state_surcharge", "plan_check"))
    if target <= 0 or target < fixed:
        least = f" of at least ${fixed / 100:,.2f}" if fixed else ""
        raise HTTPException(
            status_code=400,
            detail=f"Enter a fee amount{least}. To charge nothing, waive the fees under Fees & Escrow.",
        )
    conn.execute(
        "INSERT INTO permit_fee_entries (permit_id, entry_type, category, description, amount_cents, recorded_by) "
        "VALUES (%s, 'adjustment', 'other', %s, %s, %s)",
        (permit_id, f"Assessed fee changed from ${assessed / 100:,.2f} to ${target / 100:,.2f}", target - assessed, username),
    )
    _sync_permit_fee_totals(conn, permit_id)
    return True


def _sync_permit_fee_totals(conn, permit_id: int) -> None:
    rows = conn.execute(
        "SELECT entry_type, amount_cents, status FROM permit_fee_entries WHERE permit_id = %s",
        (permit_id,),
    ).fetchall()
    if not rows:
        conn.execute(
            "UPDATE permits SET fee_amount = '$0.00', payment_status = 'unpaid', updated_at = now() WHERE id = %s",
            (permit_id,),
        )
        return
    summary = compute_permit_ledger_cents(rows)
    fees = summary["fees_assessed_cents"]
    waivers = summary["waivers_cents"]
    payments = summary["payments_cents"]
    bal = summary["balance_due_cents"]
    if fees > 0:
        pay_status = "paid" if (bal <= 0 and payments > 0) else ("waived" if (bal <= 0 and waivers > 0) else "unpaid")
        if pay_status == "paid":
            conn.execute(
                "UPDATE permit_fee_entries SET status = 'paid', paid_at = COALESCE(paid_at, now()) "
                "WHERE permit_id = %s AND entry_type = 'fee' AND status = 'unpaid'",
                (permit_id,),
            )
        conn.execute(
            "UPDATE permits SET fee_amount = %s, payment_status = %s, updated_at = now() WHERE id = %s",
            (f"${fees / 100:,.2f}", pay_status, permit_id),
        )
    else:
        conn.execute(
            "UPDATE permits SET fee_amount = '$0.00', payment_status = 'unpaid', updated_at = now() WHERE id = %s",
            (permit_id,),
        )


def _expiration_for_rule(conn, permit_type_id: int | None) -> date | None:
    """Default expiration date for a newly issued permit of this type, or None."""
    if not permit_type_id:
        return None
    row = conn.execute("SELECT expiration_rule FROM permit_types WHERE id = %s", (permit_type_id,)).fetchone()
    rule = row[0] if row else "none"
    if rule == "calendar_year":
        return date(city_today(conn).year, 12, 31)
    if rule == "one_year":
        return city_today(conn) + timedelta(days=365)
    return None


def _enforce_status_gates(
    conn,
    permit: dict,
    new_status: str,
    *,
    override_compliance: bool = False,
    override_gates: bool = False,
    override_unpaid_balance: bool = False,
) -> None:
    """Raise HTTP 400 when `permit` may not move to `new_status`."""
    if new_status == "closed":
        if permit.get("requires_as_built") and permit.get("as_built_status") != "approved":
            raise HTTPException(status_code=400, detail="Waiting on approved As-Built drawing.")
        bal_cents = int((permit.get("fee_summary") or {}).get("balance_due_cents") or 0)
        if bal_cents > 0 and not override_unpaid_balance:
            raise HTTPException(
                status_code=400,
                detail=f"Balance due of ${bal_cents / 100:,.2f} remains unpaid. Record payment or check the override option to close.",
            )
    if new_status == "issued":
        if permit.get("unmet_prerequisites") and not override_gates:
            prereq_list = ", ".join(p["permit_number"] for p in permit["unmet_prerequisites"])
            raise HTTPException(
                status_code=400,
                detail=f"Prerequisite permit(s) must be approved before issuance: {prereq_list}",
            )
        escrow_due = int((permit.get("fee_summary") or {}).get("escrow_due_cents") or 0)
        if escrow_due > 0 and not override_gates:
            raise HTTPException(
                status_code=400,
                detail=f"An escrow deposit of ${escrow_due / 100:,.2f} is required before issuance. Record it under Fees & Escrow.",
            )
        cid = permit.get("contractor_id")
        lic = permit.get("contractor_license") or ""
        if (cid is not None or lic) and not override_compliance:
            comp = _check_contractor_compliance(conn, lic, contractor_id=cid)
            if comp["matched"] and not comp["compliant"]:
                raise HTTPException(
                    status_code=400,
                    detail="Contractor Compliance Gate failed before issuance: " + "; ".join(comp["issues"]),
                )


def apply_permit_status_change(
    conn,
    permit_id: int,
    new_status: str,
    user: dict,
    *,
    review_notes: str | None = None,
    override_compliance: bool = False,
    override_gates: bool = False,
    override_unpaid_balance: bool = False,
    set_expiration: bool = True,
    log_activity: bool = True,
) -> dict:
    """Change a permit's status under the same rules everywhere.

    Run inside a transaction. Raises HTTPException (400 or 404) when the change is not allowed.
    Nothing is emailed here: pass the returned dict to `notify_permit_status_change` after commit.
    """
    if new_status not in PERMIT_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid permit status")
    if not conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,)).fetchone():
        raise HTTPException(status_code=404, detail="Permit not found")
    permit = _get_permit_or_404(conn, permit_id)
    previous = permit["status"]
    changed = previous != new_status
    notes = review_notes.strip() if review_notes is not None else None
    if changed:
        _enforce_status_gates(
            conn,
            permit,
            new_status,
            override_compliance=override_compliance,
            override_gates=override_gates,
            override_unpaid_balance=override_unpaid_balance,
        )
    new_exp = None
    if changed and new_status == "issued" and set_expiration and not permit.get("expires_at"):
        new_exp = _expiration_for_rule(conn, permit.get("permit_type_id"))
    if changed or notes is not None:
        conn.execute(
            "UPDATE permits SET status = %s, "
            "issued_at = CASE WHEN %s THEN COALESCE(issued_at, now()) ELSE issued_at END, "
            "closed_at = CASE WHEN %s THEN COALESCE(closed_at, now()) ELSE closed_at END, "
            "expires_at = COALESCE(%s::date, expires_at), "
            "review_notes = COALESCE(%s, review_notes), "
            "parcel_verified_by = CASE WHEN %s AND parcel_verified_by = '' THEN %s ELSE parcel_verified_by END, "
            "reviewed_by = %s, updated_at = now() WHERE id = %s",
            (
                new_status,
                changed and new_status == "issued",
                changed and new_status == "closed",
                new_exp,
                notes,
                changed and new_status in ("approved", "issued"),
                user["username"],
                user["username"],
                permit_id,
            ),
        )
        if log_activity:
            conn.execute(
                "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) VALUES (%s, %s, %s, %s)",
                (permit_id, f"Status -> {new_status}" if changed else "Review Updated", user["username"], notes or ""),
            )
    if new_status == "issued":
        _maybe_trigger_as_built_pending(conn, permit_id)
    if changed:
        record_audit(
            user["username"],
            "permit.status_changed",
            "permits",
            permit["permit_number"],
            f"{permit['permit_number']}: {previous} -> {new_status}",
            conn=conn,
        )
    return {
        "id": permit_id,
        "permit_number": permit["permit_number"],
        "property_address": permit["property_address"],
        "previous_status": previous,
        "status": new_status,
        "changed": changed,
        "applicant_email": _resolve_applicant_email(conn, permit),
        # Applicants see the review notes on the permit; the email carries them when they need to act on them.
        "applicant_note": notes or (permit["review_notes"] if new_status in ("needs_info", "denied") else "") or "",
    }


def notify_permit_status_change(change: dict, *, request: Request | None = None, payment_text: str = "", conn=None) -> None:
    """Send the webhook and applicant email for a committed `apply_permit_status_change` result."""
    if not change.get("changed"):
        return
    from ..webhooks import dispatch_webhook_event

    dispatch_webhook_event(
        "permit.status_changed",
        {"id": change["id"], "permit_number": change["permit_number"], "status": change["status"]},
        conn=conn,
    )
    if change.get("applicant_email"):
        label = change["status"].replace("_", " ")
        paragraphs = [f"Your permit application {change['permit_number']} ({change['property_address']}) status was updated to '{label}'."]
        if change.get("applicant_note"):
            paragraphs.append(f"Notes from the city:\n{change['applicant_note']}")
        if change["status"] == "needs_info":
            paragraphs.append("Open the application under My Permits to correct it, add documents and send it back.")
        if payment_text:
            paragraphs.append(payment_text)
        send_direct_email(
            [change["applicant_email"]],
            f"[DocketHall] Permit {change['permit_number']} Status Updated: {label.title()}",
            "\n\n".join(paragraphs),
            link_path="/app#my-permits",
            request=request,
            conn=conn,
        )


def _auto_issue_blocker(conn, permit: dict, type_template: Any) -> str:
    """Why a paid permit still needs a person before it is issued, or ""."""
    try:
        _enforce_status_gates(conn, permit, "issued")
    except HTTPException as exc:
        return str(exc.detail)
    # Every permit gets a default step; only steps the city set up or assigned to someone hold it back.
    has_own_steps = isinstance(type_template, list) and bool(type_template)
    waiting = [
        s["step_name"]
        for s in permit["workflow_steps"]
        if s["status"] in ("pending", "in_progress", "revisions_required") and (has_own_steps or s["assigned_to"])
    ]
    if waiting:
        return f"Review not finished: {', '.join(waiting)}"
    if (
        permit["contractor_id"] is None and (permit["contractor_name"] or permit["contractor_license"])
        and not _check_contractor_compliance(conn, permit["contractor_license"])["matched"]
    ):
        return "The contractor is not in the city's contractor registry."
    return ""


def _maybe_auto_issue_permit(conn, permit_id: int, actor_username: str) -> bool:
    row = conn.execute(
        "SELECT p.status, p.payment_status, p.permit_type_id, pt.pricing_mode, pt.auto_issue_on_payment, pt.workflow_template "
        "FROM permits p LEFT JOIN permit_types pt ON pt.id = p.permit_type_id "
        "WHERE p.id = %s",
        (permit_id,),
    ).fetchone()
    if not row:
        return False
    cur_status, pay_status, type_id, pricing_mode, auto_issue, type_template = row
    if (
        pricing_mode == "fixed_instant"
        and bool(auto_issue)
        and pay_status == "paid"
        and cur_status in ("submitted", "under_review", "in_review", "approved")
    ):
        blocker = _auto_issue_blocker(conn, _get_permit_or_404(conn, permit_id), type_template)
        if blocker:
            conn.execute(
                "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
                "VALUES (%s, 'Auto-Issue Held', %s, %s)",
                (permit_id, actor_username, f"Payment received, but staff must issue this permit: {blocker}"),
            )
            return False
        conn.execute(
            "UPDATE permits SET status = 'issued', issued_at = COALESCE(issued_at, now()), "
            "expires_at = COALESCE(expires_at, %s), updated_at = now() WHERE id = %s",
            (_expiration_for_rule(conn, type_id), permit_id),
        )
        conn.execute(
            "UPDATE permit_workflow_steps SET status = 'na', completed_at = now() "
            "WHERE permit_id = %s AND status IN ('pending', 'in_progress')",
            (permit_id,),
        )
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Auto-Issued on Payment', %s, 'Fixed-fee permit automatically issued upon payment confirmation.')",
            (permit_id, actor_username),
        )
        _maybe_trigger_as_built_pending(conn, permit_id)
        return True
    return False


def _maybe_trigger_as_built_pending(conn, permit_id: int) -> bool:
    row = conn.execute(
        "SELECT p.as_built_status, pt.requires_as_built "
        "FROM permits p LEFT JOIN permit_types pt ON pt.id = p.permit_type_id "
        "WHERE p.id = %s",
        (permit_id,),
    ).fetchone()
    if not row:
        return False
    cur_ab_status, req_ab = row
    if bool(req_ab) and (cur_ab_status or "not_required") == "not_required":
        conn.execute(
            "UPDATE permits SET as_built_status = 'pending_submission', updated_at = now() WHERE id = %s",
            (permit_id,),
        )
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'As-Built Required', 'system', 'As-built drawing submission is now required before closing.')",
            (permit_id,),
        )
        return True
    return False
