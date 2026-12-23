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

"""Reading the catalog, settings and permits with their related records."""
import re
from datetime import date, timedelta
from fastapi import HTTPException
from psycopg import sql
from typing import Any

from ..env import settings as env_settings
from ..auth.roles import has_permission
from ..civic_time import city_today
from .contractors import _contractors_with_insurance
from .fees import _normalize_valuation_brackets, _with_quoted_fee, compute_permit_ledger_cents
from .schema import _DEFAULT_PORTAL_SETTINGS
from .workflow import _effective_workflow_template

MAX_PERMIT_DOC_BYTES = env_settings.max_permit_doc_bytes
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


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
    from ..city_calendar.spots import spot_sold_permit_types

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
