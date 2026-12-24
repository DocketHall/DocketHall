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

from ...env import settings as env_settings
from ...auth.roles import has_permission
from ...rows import Conn, Row
from ...civic_time import city_today
from .contractors import contractors_with_insurance
from .fees import normalize_valuation_brackets, with_quoted_fee, compute_permit_ledger_cents
from .schema import _DEFAULT_PORTAL_SETTINGS
from .workflow import effective_workflow_template
from ...registry import permit_types_sold_by_modules

MAX_PERMIT_DOC_BYTES = env_settings.max_permit_doc_bytes
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def load_settings(conn: Conn) -> dict:
    row = conn.execute(
        "SELECT general_instructions, required_documents_note, fee_schedule_url, "
        "       fee_schedule_label, payment_instructions, payment_url, valuation_brackets "
        "FROM permit_portal_settings WHERE id = 1"
    ).fetchone()
    if not row:
        out = dict(_DEFAULT_PORTAL_SETTINGS)
        out["valuation_brackets"] = normalize_valuation_brackets(out.get("valuation_brackets"))
        return out
    return {
        "general_instructions": row["general_instructions"],
        "required_documents_note": row["required_documents_note"],
        "fee_schedule_url": row["fee_schedule_url"],
        "fee_schedule_label": row["fee_schedule_label"],
        "payment_instructions": row["payment_instructions"],
        "payment_url": row["payment_url"],
        "valuation_brackets": normalize_valuation_brackets(row["valuation_brackets"]),
    }


def load_catalog(conn: Conn, active_only: bool) -> dict:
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
            "       upfront_fee_cents, escrow_cents, extra_documents "
            "FROM permit_uses {}ORDER BY sort_order ASC, name ASC"
        ).format(where)
    ).fetchall()
    types = [
        {
            "id": r["id"],
            "name": r["name"],
            "description": r["description"],
            "sort_order": r["sort_order"],
            "is_active": bool(r["is_active"]),
            "kind": r["kind"] or "construction",
            "expiration_rule": r["expiration_rule"] or "none",
            "required_fields": list(r["required_fields"]) if isinstance(r["required_fields"], list) else ["property_address"],
            "custom_fields": list(r["custom_fields"]) if isinstance(r["custom_fields"], list) else [],
            "workflow_template": effective_workflow_template(r["workflow_template"], r["kind"] or "construction"),
            "pricing_mode": r["pricing_mode"] or "quote_required",
            "base_fee_cents": r["base_fee_cents"],
            "state_surcharge_cents": int(r["state_surcharge_cents"] or 0),
            "auto_issue_on_payment": bool(r["auto_issue_on_payment"]),
            "requires_as_built": bool(r["requires_as_built"]),
            "as_built_requirements_text": r["as_built_requirements_text"] or "",
            "as_built_approver_role": r["as_built_approver_role"] or "city_engineer",
        }
        for r in t_rows
    ]

    comes_with_purchase = permit_types_sold_by_modules(conn)
    for t in types:
        t["comes_with_purchase"] = t["id"] in comes_with_purchase
    uses = [
        {
            "id": r["id"],
            "permit_type_id": r["permit_type_id"],
            "name": r["name"],
            "description": r["description"],
            "fee_amount": r["fee_amount"],
            "requires_plans": bool(r["requires_plans"]),
            "requires_coi": bool(r["requires_coi"]),
            "requires_survey": bool(r["requires_survey"]),
            "extra_documents": r["extra_documents"],
            "sort_order": r["sort_order"],
            "is_active": bool(r["is_active"]),
            "gl_account_code": r["gl_account_code"] or "",
            "upfront_fee_cents": r["upfront_fee_cents"],
            "escrow_cents": int(r["escrow_cents"] or 0),
        }
        for r in u_rows
    ]
    return {"settings": load_settings(conn), "types": types, "uses": uses}


_SATISFIED_PREREQ_STATUSES = {"approved", "issued", "completed"}


_ANOTHER_APPLICANTS_PERMIT = {
    "permit_number": "Another applicant's permit",
    "permit_type_name": "details hidden",
    "permit_use_name": "",
    "property_address": "",
    "project_name": "",
}


def _hydrate_links(conn: Conn, ids: list[int], include_internal: bool, owners: set[int]) -> dict[int, list[dict]]:
    link_rows = conn.execute(
        "SELECT l.id, l.source_permit_id, l.target_permit_id, l.link_type, l.notes, "
        "       sp.permit_number AS source_permit_number, sp.permit_type_name AS source_permit_type_name, "
        "       sp.permit_use_name AS source_permit_use_name, sp.status AS source_status, "
        "       sp.property_address AS source_property_address, sp.project_name AS source_project_name, "
        "       sp.applicant_user_id AS source_owner, tp.applicant_user_id AS target_owner, "
        "       tp.permit_number AS target_permit_number, tp.permit_type_name AS target_permit_type_name, "
        "       tp.permit_use_name AS target_permit_use_name, tp.status AS target_status, "
        "       tp.property_address AS target_property_address, tp.project_name AS target_project_name "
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
        lid, src_id, tgt_id, ltype, notes = lr["id"], lr["source_permit_id"], lr["target_permit_id"], lr["link_type"], lr["notes"]
        if src_id in id_set:
            links_by_permit.setdefault(src_id, []).append({
                "link_id": lid,
                "permit_id": tgt_id,
                "permit_number": lr["target_permit_number"],
                "permit_type_name": lr["target_permit_type_name"],
                "permit_use_name": lr["target_permit_use_name"],
                "status": lr["target_status"],
                "property_address": lr["target_property_address"],
                "project_name": lr["target_project_name"],
                "owner": lr["target_owner"],
                "direction": "enables" if ltype == "enables" else "related",
                "link_type": ltype,
                "notes": notes,
            })
        if tgt_id in id_set:
            links_by_permit.setdefault(tgt_id, []).append({
                "link_id": lid,
                "permit_id": src_id,
                "permit_number": lr["source_permit_number"],
                "permit_type_name": lr["source_permit_type_name"],
                "permit_use_name": lr["source_permit_use_name"],
                "status": lr["source_status"],
                "property_address": lr["source_property_address"],
                "project_name": lr["source_project_name"],
                "owner": lr["source_owner"],
                "direction": "prerequisite" if ltype == "enables" else "related",
                "link_type": ltype,
                "notes": notes,
            })
    for links in links_by_permit.values():
        for link in links:
            owner = link.pop("owner")
            if include_internal:
                continue
            link["notes"] = ""
            # The link and its status stay, so an unmet prerequisite still blocks and can be explained.
            if owner not in owners:
                link.update(_ANOTHER_APPLICANTS_PERMIT)
    return links_by_permit


def _checklists_by_use(conn: Conn, use_ids: list[int]) -> dict[int, list[dict]]:
    """For each catalog item, every document it asks for. `word` is set on the three built-in ones."""
    if not use_ids:
        return {}
    rows = conn.execute(
        "SELECT id, requires_plans, requires_coi, requires_survey, extra_documents FROM permit_uses WHERE id = ANY(%s)",
        (use_ids,),
    ).fetchall()
    built_in = (
        ("requires_plans", "Design Plans", "plan"),
        ("requires_coi", "Certificate of Insurance", "insurance"),
        ("requires_survey", "Land Survey / Photos", "survey"),
    )
    return {
        r["id"]: [{"name": name, "word": word, "required": True, "note": ""} for column, name, word in built_in if r[column]]
        + [{**extra, "word": ""} for extra in r["extra_documents"]]
        for r in rows
    }


def documents_by_permit(conn: Conn, ids: list[int]) -> dict[int, list[dict]]:
    """Documents, by permit."""
    doc_rows = conn.execute(
        "SELECT id, permit_id, doc_category, title, filename, content_type, "
        "       size_bytes, uploaded_by, created_at, inspection_id, checklist_item, revision_round, is_superseded "
        "FROM permit_documents WHERE permit_id = ANY(%s) ORDER BY id ASC",
        (ids,),
    ).fetchall()
    docs_by_permit: dict[int, list[dict]] = {}
    for d in doc_rows:
        docs_by_permit.setdefault(d["permit_id"], []).append({
            "id": d["id"],
            "permit_id": d["permit_id"],
            "doc_category": d["doc_category"],
            "title": d["title"],
            "filename": d["filename"],
            "content_type": d["content_type"],
            "size_bytes": d["size_bytes"],
            "uploaded_by": d["uploaded_by"],
            "created_at": d["created_at"].isoformat() if d["created_at"] else None,
            "inspection_id": d["inspection_id"],
            "checklist_item": d["checklist_item"],
            "revision_round": d["revision_round"] if d["revision_round"] is not None else 1,
            "is_superseded": bool(d["is_superseded"]),
        })
    return docs_by_permit


def _permit_workflow_steps(conn: Conn, ids: list[int], include_internal: bool) -> dict[int, list[dict]]:
    """Review steps, by permit."""
    wf_rows = conn.execute(
        "SELECT id, permit_id, step_name, department, assigned_to, status, notes, completed_at, created_at "
        "FROM permit_workflow_steps WHERE permit_id = ANY(%s) ORDER BY id ASC",
        (ids,),
    ).fetchall()
    wf_by_permit: dict[int, list[dict]] = {}
    for w in wf_rows:
        wf_by_permit.setdefault(w["permit_id"], []).append({
            "id": w["id"],
            "permit_id": w["permit_id"],
            "step_name": w["step_name"],
            "department": w["department"],
            "assigned_to": w["assigned_to"] if include_internal else "",
            "status": w["status"],
            "notes": w["notes"] if include_internal else "",
            "completed_at": w["completed_at"].isoformat() if w["completed_at"] else None,
            "created_at": w["created_at"].isoformat() if w["created_at"] else None,
        })
    return wf_by_permit


def _permit_inspections(conn: Conn, ids: list[int]) -> dict[int, list[dict]]:
    """Inspections, by permit."""
    insp_rows = conn.execute(
        "SELECT id, permit_id, inspection_type, scheduled_date, requested_window, inspector, result, notes, checklist, signature_data, signed_by, completed_at, created_at "
        "FROM permit_inspections WHERE permit_id = ANY(%s) ORDER BY id ASC",
        (ids,),
    ).fetchall()
    insp_by_permit: dict[int, list[dict]] = {}
    for ins in insp_rows:
        insp_by_permit.setdefault(ins["permit_id"], []).append({
            "id": ins["id"],
            "permit_id": ins["permit_id"],
            "inspection_type": ins["inspection_type"],
            "scheduled_date": ins["scheduled_date"],
            "requested_window": ins["requested_window"] or "",
            "inspector": ins["inspector"],
            "result": ins["result"],
            "notes": ins["notes"],
            "checklist": ins["checklist"] if isinstance(ins["checklist"], list) else [],
            "signature_data": ins["signature_data"] or "",
            "signed_by": ins["signed_by"] or "",
            "completed_at": ins["completed_at"].isoformat() if ins["completed_at"] else None,
            "created_at": ins["created_at"].isoformat() if ins["created_at"] else None,
        })
    return insp_by_permit


def _permit_messages(conn: Conn, ids: list[int], include_internal: bool) -> dict[int, list[dict]]:
    """Messages the reader may see, by permit."""
    msg_rows = conn.execute(
        "SELECT id, permit_id, sender_username, sender_role, is_internal, body, created_at "
        "FROM permit_messages WHERE permit_id = ANY(%s) ORDER BY id ASC",
        (ids,),
    ).fetchall()
    msgs_by_permit: dict[int, list[dict]] = {}
    for m in msg_rows:
        if m["is_internal"] and not include_internal:
            continue
        msgs_by_permit.setdefault(m["permit_id"], []).append({
            "id": m["id"],
            "permit_id": m["permit_id"],
            "sender_username": m["sender_username"],
            "sender_role": m["sender_role"],
            "is_internal": bool(m["is_internal"]),
            "body": m["body"],
            "created_at": m["created_at"].isoformat() if m["created_at"] else None,
        })
    return msgs_by_permit


def _permit_activity(conn: Conn, ids: list[int]) -> dict[int, list[dict]]:
    """Activity log entries, by permit."""
    log_rows = conn.execute(
        "SELECT id, permit_id, action, actor_username, note, created_at "
        "FROM permit_activity_log WHERE permit_id = ANY(%s) ORDER BY id ASC",
        (ids,),
    ).fetchall()
    logs_by_permit: dict[int, list[dict]] = {}
    for l in log_rows:
        logs_by_permit.setdefault(l["permit_id"], []).append({
            "id": l["id"],
            "action": l["action"],
            "actor": l["actor_username"],
            "note": l["note"],
            "created_at": l["created_at"].isoformat() if l["created_at"] else None,
        })
    return logs_by_permit


def _permit_fees(conn: Conn, ids: list[int], include_internal: bool) -> dict[int, list[dict]]:
    """Fee ledger entries, by permit."""
    fee_rows = conn.execute(
        "SELECT id, permit_id, entry_type, description, amount_cents, payment_method, "
        "       reference_number, recorded_by, notes, category, status, invoice_ref, paid_at, created_at "
        "FROM permit_fee_entries WHERE permit_id = ANY(%s) ORDER BY id ASC",
        (ids,),
    ).fetchall()
    fees_by_permit: dict[int, list[dict]] = {}
    for fe in fee_rows:
        fees_by_permit.setdefault(fe["permit_id"], []).append({
            "id": fe["id"],
            "permit_id": fe["permit_id"],
            "entry_type": fe["entry_type"],
            "description": fe["description"],
            "amount_cents": fe["amount_cents"],
            "payment_method": fe["payment_method"] or "",
            "reference_number": fe["reference_number"] or "",
            "recorded_by": (fe["recorded_by"] or "") if include_internal else "",
            "notes": (fe["notes"] or "") if include_internal else "",
            "category": fe["category"] or "other",
            "status": fe["status"] or "unpaid",
            "invoice_ref": fe["invoice_ref"] or "",
            "paid_at": fe["paid_at"].isoformat() if fe["paid_at"] else None,
            "created_at": fe["created_at"].isoformat() if fe["created_at"] else None,
        })
    return fees_by_permit


def _permit_watchers(conn: Conn, ids: list[int]) -> dict[int, list[dict]]:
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
        watchers_by_permit.setdefault(w["permit_id"], []).append({
            "user_id": w["id"],
            "username": w["username"],
            "role": w["role"],
            "email": w["email"] or "",
        })
    return watchers_by_permit


def _permit_type_meta(conn: Conn, type_ids: list[int]) -> dict[int, dict]:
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
        type_meta[tm["id"]] = {
            "requires_as_built": bool(tm["requires_as_built"]),
            "as_built_requirements_text": tm["as_built_requirements_text"] or "",
            "as_built_approver_role": tm["as_built_approver_role"] or "city_engineer",
        }
    return type_meta


def _document_checklist(r: Row, documents: list[dict], wanted: list[dict], insured: set) -> list[dict]:
    """What the permit is asked for, and which of it has arrived."""
    current = [d for d in documents if not d["is_superseded"]]
    on_file = " ".join(d["doc_category"].lower() for d in current)
    # A registered contractor's certificate covers the permit.
    if r["contractor_id"] in insured:
        on_file += " insurance"
    answered = {d["checklist_item"].lower() for d in current}
    return [
        {
            "name": item["name"],
            "required": item["required"],
            "note": item["note"],
            "built_in": bool(item["word"]),
            "done": item["word"] in on_file if item["word"] else item["name"].lower() in answered,
        }
        for item in wanted
    ]


def _fee_summary(r: Row, f_entries: list[dict]) -> dict:
    """Ledger totals, including what is still owed into escrow."""
    fee_summary = compute_permit_ledger_cents(
        f_entries if r["status"] == "draft" else with_quoted_fee(f_entries, r["fee_amount"], r["payment_status"])
    )
    escrow_required = int(r["escrow_required_cents"] or 0)
    fee_summary["escrow_required_cents"] = escrow_required
    # Counts deposits, not the balance held, so releasing escrow does not ask for it again.
    fee_summary["escrow_due_cents"] = max(0, escrow_required - fee_summary["escrow_deposited_cents"])
    return fee_summary


def _permit_fields(r: Row, include_internal: bool, type_info: dict, today: date) -> dict:
    """The values that come from the permit row itself and its type."""
    return {
        "id": r["id"],
        "permit_number": r["permit_number"],
        "applicant_user_id": r["applicant_user_id"],
        "applicant_username": r["applicant_username"],
        "permit_type_id": r["permit_type_id"],
        "permit_use_id": r["permit_use_id"],
        "permit_type_name": r["permit_type_name"],
        "permit_use_name": r["permit_use_name"],
        "applicant_name": r["applicant_name"],
        "applicant_email": r["applicant_email"],
        "applicant_phone": r["applicant_phone"],
        "property_address": r["property_address"],
        "building_name": r["building_name"],
        "suite_name": r["suite_name"],
        "parcel_id": r["parcel_id"],
        "owner_name": r["owner_name"],
        "contractor_name": r["contractor_name"],
        "contractor_license": r["contractor_license"],
        "project_description": r["project_description"],
        "estimated_value": r["estimated_value"],
        "accepted_terms": bool(r["accepted_terms"]),
        "status": r["status"],
        "fee_amount": r["fee_amount"],
        "payment_status": r["payment_status"],
        "review_notes": r["review_notes"],
        "reviewed_by": r["reviewed_by"] if include_internal else "",
        "assigned_to": r["assigned_to"] if include_internal else "",
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        "issued_at": r["issued_at"].isoformat() if r["issued_at"] else None,
        "closed_at": r["closed_at"].isoformat() if r["closed_at"] else None,
        "expires_at": r["expires_at"].isoformat() if r["expires_at"] else None,
        "permit_kind": r["permit_kind"] or "construction",
        "renewed_from_id": r["renewed_from_id"],
        "project_name": r["project_name"] or "",
        "custom_data": dict(r["custom_data"]) if isinstance(r["custom_data"], dict) else {},
        "planning_data": _visible_planning_data(r["planning_data"], include_internal),
        "contractor_id": r["contractor_id"],
        "as_built_status": r["as_built_status"] or "not_required",
        "as_built_approved_by": r["as_built_approved_by"] or "",
        "as_built_approved_at": r["as_built_approved_at"].isoformat() if r["as_built_approved_at"] else None,
        "parcel_verified": bool(r["parcel_verified_by"]),
        "assessment_final_date": r["assessment_final_date"].isoformat() if r["assessment_final_date"] else None,
        "requires_as_built": bool(type_info.get("requires_as_built", False)),
        "as_built_requirements_text": type_info.get("as_built_requirements_text", ""),
        "as_built_approver_role": type_info.get("as_built_approver_role", "city_engineer"),
        "certificate_override_at": r["certificate_override_at"].isoformat() if r["certificate_override_at"] else None,
        "statutory_clock": compute_statutory_clock(r["planning_data"], r["status"], today),
    }


def hydrate_permits(conn: Conn, rows: list[Row], include_internal: bool = True) -> list[dict]:
    if not rows:
        return []
    ids = [r["id"] for r in rows]
    docs_by_permit = documents_by_permit(conn, ids)
    wf_by_permit = _permit_workflow_steps(conn, ids, include_internal)
    insp_by_permit = _permit_inspections(conn, ids)
    msgs_by_permit = _permit_messages(conn, ids, include_internal)
    logs_by_permit = _permit_activity(conn, ids)
    links_by_permit = _hydrate_links(
        conn, ids, include_internal, {r["applicant_user_id"] for r in rows if r["applicant_user_id"] is not None}
    )
    fees_by_permit = _permit_fees(conn, ids, include_internal)
    watchers_by_permit = _permit_watchers(conn, ids) if include_internal else {}
    type_meta = _permit_type_meta(conn, list({r["permit_type_id"] for r in rows if r["permit_type_id"] is not None}))
    checklists = _checklists_by_use(conn, sorted({r["permit_use_id"] for r in rows if r["permit_use_id"]}))
    insured = contractors_with_insurance(conn, sorted({r["contractor_id"] for r in rows if r["contractor_id"]}))

    today = city_today(conn)
    out = []
    for r in rows:
        documents = docs_by_permit.get(r["id"], [])
        permit_links = links_by_permit.get(r["id"], [])
        unmet_prereqs = [
            lp for lp in permit_links
            if lp["direction"] == "prerequisite" and lp["status"] not in _SATISFIED_PREREQ_STATUSES
        ]
        f_entries = fees_by_permit.get(r["id"], [])
        checklist = _document_checklist(r, documents, checklists.get(r["permit_use_id"], []), insured)
        out.append({
            **_permit_fields(r, include_internal, type_meta.get(r["permit_type_id"], {}), today),
            "linked_permits": permit_links,
            "unmet_prerequisites": unmet_prereqs,
            "documents": documents,
            "document_checklist": checklist,
            "missing_documents": [i["name"] for i in checklist if i["required"] and not i["done"]],
            "workflow_steps": wf_by_permit.get(r["id"], []),
            "inspections": insp_by_permit.get(r["id"], []),
            "messages": msgs_by_permit.get(r["id"], []),
            "activity_log": logs_by_permit.get(r["id"], []) if include_internal else [],
            "fee_entries": f_entries,
            "fee_summary": _fee_summary(r, f_entries),
            "watchers": watchers_by_permit.get(r["id"], []) if include_internal else [],
        })
    return out


def _visible_planning_data(raw: Any, include_internal: bool) -> dict:
    """Planning data for the reader. Neighbors' details and agenda bookkeeping are for staff only."""
    data = dict(raw) if isinstance(raw, dict) else {}
    if not include_internal:
        for key in ("abutting_owners", "agenda_backlog_id"):
            data.pop(key, None)
    return data


def compute_statutory_clock(planning_data: dict | None, status: str, today: date) -> dict:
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


def clean_planning_data(raw: dict[str, Any] | None) -> dict[str, Any]:  # noqa: C901
    if not isinstance(raw, dict):
        return {}
    out: dict[str, Any] = {}
    for k in (
        "complete_date", "extension_notice_date", "zoning_district",
        "planning_commission_date", "public_hearing_date",
        "neighbor_notice_sent_date", "council_hearing_date", "conditions_of_approval",
        "hearing_time", "hearing_place", "hearing_comments_to",
    ):
        max_len = {"conditions_of_approval": 10000, "hearing_place": 500, "hearing_comments_to": 500}.get(k, 200)
        v = str(raw.get(k) or "").strip()[:max_len]
        if k.endswith("_date") and v:
            try:
                date.fromisoformat(v)
            except ValueError:
                raise HTTPException(status_code=400, detail=f"{k.replace('_', ' ').title()} must be YYYY-MM-DD") from None
        if k == "hearing_time" and v and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v):
            raise HTTPException(status_code=400, detail="Hearing Time must be a time such as 18:30")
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
    "assessment_final_date, escrow_required_cents, certificate_override_at"
)


def get_permit_or_404(conn: Conn, permit_id: int, include_internal: bool = True) -> dict:
    row = conn.execute(
        sql.SQL("SELECT {} FROM permits WHERE id = %s").format(sql.SQL(_PERMIT_COLS)),
        (permit_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Permit not found")
    return hydrate_permits(conn, [row], include_internal=include_internal)[0]


def check_permit_access(permit: dict, user: dict) -> None:
    if has_permission(user, "permits.manage"):
        return
    if permit["applicant_user_id"] == user["id"]:
        return
    raise HTTPException(status_code=403, detail="Access denied")


def link_counter_applications(conn: Conn, *, permit_id: int | None = None, user_id: int | None = None) -> None:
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
