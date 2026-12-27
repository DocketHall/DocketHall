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
from ...money import parse_fee_cents
from . import related_records as related
from .certificate_rule import certificate_state
from .contractors import contractors_with_insurance
from .fees import asked_for, normalize_valuation_brackets, with_quoted_fee, compute_permit_ledger_cents, owed_on_fee_line
from .schema import _DEFAULT_PORTAL_SETTINGS, FINISHED_PERMIT_STATUSES, UNCOLLECTED_PERMIT_STATUSES
from .visit_rules import closing_issues
from .workflow import effective_workflow_template
from ...registry import is_feature_enabled, permit_types_sold_by_modules, permits_sold_by_modules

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
            "       requires_plans, requires_coi, requires_survey, gives_occupancy, sort_order, is_active, gl_account_code, "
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
            "gives_occupancy": bool(r["gives_occupancy"]),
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
    totals = compute_permit_ledger_cents(
        f_entries if r["status"] == "draft" else with_quoted_fee(f_entries, r["fee_amount"], r["payment_status"])
    )
    fee_summary = asked_for(totals, r["status"])
    escrow_required = int(r["escrow_required_cents"] or 0)
    fee_summary["escrow_required_cents"] = escrow_required
    # Counts deposits, not the balance held, so releasing escrow does not ask for it again.
    escrow_due = max(0, escrow_required - fee_summary["escrow_deposited_cents"])
    fee_summary["escrow_due_cents"] = 0 if r["status"] in UNCOLLECTED_PERMIT_STATUSES else escrow_due
    return fee_summary


def _unassessed_fee(r: Row, f_entries: list[dict], listed_fees: dict[int, str]) -> str:
    """The fee the item lists, when the permit has been charged nothing: staff may still have to assess it."""
    if r["status"] in ("draft", *FINISHED_PERMIT_STATUSES) or r["payment_status"] == "waived":
        return ""
    if any(e["entry_type"] == "fee" for e in f_entries) or parse_fee_cents(r["fee_amount"]):
        return ""
    cents = parse_fee_cents(listed_fees.get(r["permit_use_id"]))
    return f"${cents / 100:,.2f}" if cents else ""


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
        "revocation_reason": r["revocation_reason"],
        "revoked_from_status": r["revoked_from_status"] if include_internal else "",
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
    docs_by_permit = related.documents_by_permit(conn, ids)
    wf_by_permit = related.workflow_steps_by_permit(conn, ids, include_internal)
    insp_by_permit = related.inspections_by_permit(conn, ids)
    msgs_by_permit = related.messages_by_permit(conn, ids, include_internal)
    logs_by_permit = related.activity_by_permit(conn, ids)
    links = related.links_by_permit(
        conn, ids, include_internal, {r["applicant_user_id"] for r in rows if r["applicant_user_id"] is not None}
    )
    fees = related.fees_by_permit(conn, ids, include_internal)
    watchers = related.watchers_by_permit(conn, ids) if include_internal else {}
    type_meta = related.type_settings_by_id(conn, list({r["permit_type_id"] for r in rows if r["permit_type_id"] is not None}))
    checklists = related.checklists_by_use(conn, sorted({r["permit_use_id"] for r in rows if r["permit_use_id"]}))
    listed_fees = related.listed_fees_by_use(conn, [r["permit_use_id"] for r in rows]) if include_internal else {}
    renewal_revoked = related.revoked_renewals(conn, ids)
    purchased = permits_sold_by_modules(conn) if include_internal else set()
    entered = related.entered_for_others(conn, rows) if include_internal else set()
    occupancy = related.occupancy_uses(conn, sorted({r["permit_use_id"] for r in rows if r["permit_use_id"]}))
    insured = contractors_with_insurance(conn, sorted({r["contractor_id"] for r in rows if r["contractor_id"]}))

    today = city_today(conn)
    inspections_on = is_feature_enabled("permits", "inspections")
    out = []
    for r in rows:
        documents = docs_by_permit.get(r["id"], [])
        permit_links = links.get(r["id"], [])
        unmet_prereqs = [
            lp for lp in permit_links
            if lp["direction"] == "prerequisite" and lp["status"] not in _SATISFIED_PREREQ_STATUSES
        ]
        f_entries = fees.get(r["id"], [])
        fee_summary = _fee_summary(r, f_entries)
        unpaid_cents = fee_summary["balance_due_cents"] + fee_summary["not_collected_cents"]
        for entry in f_entries:
            unpaid_fee = entry["entry_type"] == "fee" and entry["status"] == "unpaid"
            entry["owed_cents"] = owed_on_fee_line(f_entries, entry, unpaid_cents) if unpaid_fee else 0
        checklist = _document_checklist(r, documents, checklists.get(r["permit_use_id"], []), insured)
        inspections = insp_by_permit.get(r["id"], [])
        out.append({
            **_permit_fields(r, include_internal, type_meta.get(r["permit_type_id"], {}), today),
            "renewal_revoked": r["id"] in renewal_revoked,
            "purchased": r["id"] in purchased,
            "entered_by": r["applicant_username"] if r["id"] in entered else "",
            "linked_permits": permit_links,
            "unmet_prerequisites": unmet_prereqs,
            "documents": documents,
            "document_checklist": checklist,
            "missing_documents": [i["name"] for i in checklist if i["required"] and not i["done"]],
            "workflow_steps": wf_by_permit.get(r["id"], []),
            "inspections": inspections,
            "certificate_of_occupancy": certificate_state(
                r["status"], inspections, r["certificate_override_at"], inspections_on=inspections_on
            ),
            "closing_inspection_issues": closing_issues(inspections) if inspections_on and include_internal else [],
            "certificate_name": f"Certificate of {'Occupancy' if r['permit_use_id'] in occupancy else 'Completion'}",
            "messages": msgs_by_permit.get(r["id"], []),
            "activity_log": logs_by_permit.get(r["id"], []) if include_internal else [],
            "as_built_note": _revision_note(r["as_built_status"], logs_by_permit.get(r["id"], [])),
            "fee_entries": f_entries,
            "fee_summary": fee_summary,
            "unassessed_listed_fee": _unassessed_fee(r, f_entries, listed_fees),
            "watchers": watchers.get(r["id"], []) if include_internal else [],
        })
    return out


def _revision_note(as_built_status: str, log: list[dict]) -> str:
    """What the reviewer asked to have changed in the as-built drawing, while that is awaited."""
    if as_built_status != "revision_requested":
        return ""
    return next((e["note"] for e in reversed(log) if e["action"] == "As-Built Revisions Requested"), "")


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
    is_final = status == "issued" or status in FINISHED_PERMIT_STATUSES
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


_PLANNING_TEXT_KEYS = (
    "complete_date", "extension_notice_date", "zoning_district",
    "planning_commission_date", "public_hearing_date",
    "neighbor_notice_sent_date", "council_hearing_date", "conditions_of_approval",
    "hearing_time", "hearing_place", "hearing_comments_to",
)
_PLANNING_TEXT_LIMITS = {"conditions_of_approval": 10000, "hearing_place": 500, "hearing_comments_to": 500}


def _planning_text(raw: dict[str, Any], key: str) -> str:
    """One text value of the planning data, cut to length. A date or a time must be written as one."""
    v = str(raw.get(key) or "").strip()[:_PLANNING_TEXT_LIMITS.get(key, 200)]
    if key.endswith("_date") and v:
        try:
            date.fromisoformat(v)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"{key.replace('_', ' ').title()} must be YYYY-MM-DD") from None
    if key == "hearing_time" and v and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v):
        raise HTTPException(status_code=400, detail="Hearing Time must be a time such as 18:30")
    return v


def _abutting_owners(owners: Any) -> list[dict[str, str]]:
    if not isinstance(owners, list):
        return []
    if len(owners) > 500:
        raise HTTPException(status_code=400, detail="Abutting owners list exceeds maximum of 500 entries")
    abut = []
    for entry in owners[:500]:
        if not isinstance(entry, dict):
            continue
        nm = str(entry.get("name") or "").strip()[:200]
        ad = str(entry.get("address") or "").strip()[:200]
        pid = str(entry.get("parcel_id") or "").strip()[:200]
        if nm or ad:
            abut.append({"name": nm, "address": ad, "parcel_id": pid})
    return abut


def clean_planning_data(raw: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    out: dict[str, Any] = {k: _planning_text(raw, k) for k in _PLANNING_TEXT_KEYS}
    out["extended_60_days"] = bool(raw.get("extended_60_days"))
    if raw.get("agenda_backlog_id"):
        out["agenda_backlog_id"] = int(raw["agenda_backlog_id"])
    out["abutting_owners"] = _abutting_owners(raw.get("abutting_owners"))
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
    "assessment_final_date, escrow_required_cents, certificate_override_at, revocation_reason, revoked_from_status"
)


def get_permit_or_404(conn: Conn, permit_id: int, include_internal: bool = True) -> dict:
    row = conn.execute(
        sql.SQL("SELECT {} FROM permits WHERE id = %s").format(sql.SQL(_PERMIT_COLS)),
        (permit_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Permit not found")
    return hydrate_permits(conn, [row], include_internal=include_internal)[0]


def check_permit_access(permit: dict | Row, user: dict, refusal: str = "Access denied") -> None:
    """Refuse, in these words, everybody but the applicant and the staff who handle permits."""
    if permit["applicant_user_id"] != user["id"] and not has_permission(user, "permits.manage"):
        raise HTTPException(status_code=403, detail=refusal)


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
