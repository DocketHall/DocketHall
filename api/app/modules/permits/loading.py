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

"""Permits with what hangs off them: a summary of each for a list, and the full record of one."""
import re
from datetime import date
from zoneinfo import ZoneInfo
from typing import Any

from ...values.dates import day_from
from ...db.rows import Conn, Row
from ...values.civic_time import city_date_text, city_timezone, city_today
from ...values.money import format_cents
from . import related_records as related
from .access import permit_row
from .inspections.certificate_rule import certificate_state
from .catalog.decision_deadline import compute_statutory_clock, type_days
from .contractors.licenses import contractors_with_insurance
from .fees.totals import owed_on_fee_line, permit_fee_totals, payment_text
from .applications.holder_rules import why_not_cancel, why_not_withdraw
from .renewals.bills import fees_on_bills
from .schema import FINISHED_PERMIT_STATUSES, GRANTED_PERMIT_STATUSES, RENEWABLE_PERMIT_STATUSES, UNPAYABLE_PERMIT_STATUSES
from .status.emails import what_next
from .inspections.visit_rules import closing_issues
from .applications.whose_permit import entered_for_others
from .review.agencies import outstanding
from .review.as_built import as_built_need
from .review.conditions import conditions_before
from .review.reviewers import as_built_deciders, reviewers
from ...text.words import words_for
from ...registry import is_feature_enabled, permits_sold_by_modules

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _owner_does_the_work(r: Row) -> bool:
    """Only a construction permit asks who does the work, and the form requires a contractor's name where insurance is needed."""
    named = r["contractor_id"] or r["contractor_name"].strip() or r["contractor_license"].strip()
    return r["permit_kind"] != "annual_license" and not named


def _document_checklist(r: Row, documents: list[dict], wanted: list[dict], insured: set) -> list[dict]:
    """What the permit is asked for, and which of it has arrived."""
    current = [d for d in documents if not d["is_superseded"]]
    on_file = " ".join(d["doc_category"].lower() for d in current)
    # A registered contractor's certificate covers the permit.
    if r["contractor_id"] in insured:
        on_file += " insurance"
    answered = {d["checklist_item"].lower() for d in current}
    if _owner_does_the_work(r):
        wanted = [item for item in wanted if item["word"] != "insurance"]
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


def _missing(checklist: list[dict]) -> list[str]:
    return [item["name"] for item in checklist if item["required"] and not item["done"]]


def _fee_summary(r: Row, f_entries: list[dict]) -> dict:
    """Ledger totals, including what is still owed into escrow."""
    fee_summary = permit_fee_totals(r, f_entries)
    escrow_required = int(r["escrow_required_cents"] or 0)
    fee_summary["escrow_required_cents"] = escrow_required
    # Counts deposits, not the balance held, so releasing escrow does not ask for it again. Consultant costs that the
    # applicant owes directly are in the balance, so the deposit that would have paid them is not asked for as well.
    escrow_due = max(0, escrow_required - fee_summary["escrow_deposited_cents"] - fee_summary["escrow_shortfall_cents"])
    fee_summary["escrow_due_cents"] = 0 if r["status"] in UNPAYABLE_PERMIT_STATUSES else escrow_due
    return fee_summary


def _unassessed_fee(r: Row, f_entries: list[dict], listed_fees: dict[int, str], fee_on_bill: dict | None) -> str:
    """The fee the item lists, when it has been charged nowhere: staff may still have to assess it."""
    if fee_on_bill or r["status"] in ("draft", *FINISHED_PERMIT_STATUSES) or r["payment_status"] == "waived":
        return ""
    if any(e["entry_type"] == "fee" for e in f_entries) or r["fee_amount_cents"]:
        return ""
    return listed_fees.get(r["permit_use_id"], "")


def _permit_fields(r: Row, include_internal: bool, type_info: dict, today: date, zone: ZoneInfo) -> dict:
    """The values that come from the permit row itself and its type."""
    need = as_built_need(type_info, r)
    submitted = city_date_text(r["submitted_at"].isoformat() if r["submitted_at"] else "", zone)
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
        "estimated_value": format_cents(r["estimated_value_cents"]),
        "estimated_value_cents": r["estimated_value_cents"],
        "accepted_terms": bool(r["accepted_terms"]),
        "status": r["status"],
        "fee_amount": format_cents(r["fee_amount_cents"]),
        "fee_amount_cents": r["fee_amount_cents"],
        "payment_status": r["payment_status"],
        "review_notes": r["review_notes"],
        "reviewed_by": r["reviewed_by"] if include_internal else "",
        "assigned_to": r["assigned_to"] if include_internal else "",
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "submitted_at": r["submitted_at"].isoformat() if r["submitted_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        "issued_at": r["issued_at"].isoformat() if r["issued_at"] else None,
        "closed_at": r["closed_at"].isoformat() if r["closed_at"] else None,
        "expires_at": r["expires_at"].isoformat() if r["expires_at"] else None,
        "permit_kind": r["permit_kind"] or "construction",
        "renewed_from_id": r["renewed_from_id"],
        # A construction permit is offered a renewal only when it runs out.
        "renewable": r["status"] in RENEWABLE_PERMIT_STATUSES and (r["permit_kind"] == "annual_license" or bool(r["expires_at"])),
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
        "requires_as_built": need.required,
        "as_built_undecided": need.undecided,
        "as_built_criteria": type_info["as_built_criteria"] if type_info.get("requires_as_built") else [],
        "as_built_criteria_met": r["as_built_criteria_met"] or [],
        "as_built_requirements_text": type_info.get("as_built_requirements_text", ""),
        "as_built_approver_role": type_info.get("as_built_approver_role", "city_engineer"),
        "as_built_approver_job": words_for("as_built_approver", type_info.get("as_built_approver_role") or "city_engineer"),
        "certificate_override_at": r["certificate_override_at"].isoformat() if r["certificate_override_at"] else None,
        "statutory_clock": compute_statutory_clock(r["planning_data"], r["status"], today, type_days(type_info), submitted),
    }


_SUMMARY_FIELDS = (
    "id", "permit_number", "permit_type_name", "permit_use_name", "permit_kind", "applicant_name", "applicant_email", "applicant_phone",
    "property_address", "suite_name", "parcel_id", "status", "assigned_to", "created_at", "submitted_at", "expires_at", "renewable",
    "statutory_clock",
)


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
    on_bills = fees_on_bills(conn, rows)
    renewal_revoked = related.revoked_renewals(conn, ids)
    purchased = permits_sold_by_modules(conn)
    staff = reviewers(conn) if include_internal else []
    entered = entered_for_others(conn, ids) if include_internal else set()
    occupancy = related.occupancy_uses(conn, sorted({r["permit_use_id"] for r in rows if r["permit_use_id"]}))
    insured = contractors_with_insurance(conn, sorted({r["contractor_id"] for r in rows if r["contractor_id"]}))

    today, zone = city_today(conn), city_timezone(conn)
    agencies = related.agency_approvals_by_permit(conn, ids, today)
    all_conditions = related.conditions_by_permit(conn, ids)
    inspections_on = is_feature_enabled("permits", "inspections")
    out = []
    for r in rows:
        documents = docs_by_permit.get(r["id"], [])
        permit_links = links.get(r["id"], [])
        unmet_prereqs = [
            lp for lp in permit_links
            if lp["direction"] == "prerequisite" and lp["status"] not in GRANTED_PERMIT_STATUSES
        ]
        f_entries = fees.get(r["id"], [])
        fee_on_bill = on_bills.get(r["id"])
        fee_summary = _fee_summary(r, f_entries)
        for entry in f_entries:
            unpaid_fee = entry["entry_type"] == "fee" and entry["status"] == "unpaid"
            entry["owed_cents"] = owed_on_fee_line(f_entries, entry, fee_summary) if unpaid_fee else 0
        checklist = _document_checklist(r, documents, checklists.get(r["permit_use_id"], []), insured)
        conditions = all_conditions.get(r["id"], [])
        inspections = insp_by_permit.get(r["id"], [])
        for visit in inspections:
            visit["can_cancel"] = not include_internal and not why_not_cancel(visit["state"], day_from(visit["scheduled_date"]), today)
        out.append({
            **_permit_fields(r, include_internal, type_meta.get(r["permit_type_id"], {}), today, zone),
            "renewal_revoked": r["id"] in renewal_revoked,
            "purchased": include_internal and r["id"] in purchased,
            "can_withdraw": not include_internal and not why_not_withdraw(r["status"], r["id"] in purchased),
            "entered_by": r["applicant_username"] if r["id"] in entered else "",
            "linked_permits": permit_links,
            "unmet_prerequisites": unmet_prereqs,
            "documents": documents,
            "document_checklist": checklist,
            "missing_documents": _missing(checklist),
            "workflow_steps": wf_by_permit.get(r["id"], []),
            "agency_approvals": agencies.get(r["id"], []),
            "outstanding_agencies": outstanding(agencies.get(r["id"], [])),
            "conditions": conditions,
            "conditions_before_issue": conditions_before(conditions, "issued"),
            # What was passed over at issue is still to be met before the permit is closed.
            "conditions_before_closing": conditions_before(conditions, "issued", "closed"),
            "inspections": inspections,
            "certificate_of_occupancy": certificate_state(
                r["status"], inspections, r["certificate_override_at"], fee_summary, inspections_on=inspections_on
            ),
            "closing_inspection_issues": closing_issues(inspections) if inspections_on and include_internal else [],
            "certificate_name": f"Certificate of {'Occupancy' if r['permit_use_id'] in occupancy else 'Completion'}",
            "messages": msgs_by_permit.get(r["id"], []),
            "activity_log": logs_by_permit.get(r["id"], []) if include_internal else [],
            "as_built_deciders": [
                u["username"] for u in as_built_deciders(staff, type_meta.get(r["permit_type_id"], {}).get("as_built_approver_role", ""))
            ],
            "as_built_note": _revision_note(r["as_built_status"], logs_by_permit.get(r["id"], [])),
            "fee_entries": f_entries,
            "fee_summary": fee_summary,
            "payment_text": payment_text(r, fee_summary, fee_on_bill),
            "fee_on_bill": fee_on_bill,
            "unassessed_listed_fee": _unassessed_fee(r, f_entries, listed_fees, fee_on_bill),
            "watchers": watchers.get(r["id"], []) if include_internal else [],
        })
        out[-1]["what_next"] = what_next(out[-1], inspections_on)
    if not include_internal:
        related.without_sign_in_names(conn, out)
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


def get_permit_or_404(conn: Conn, permit_id: int, include_internal: bool = True) -> dict:
    """The full record. To check access, or for the permit's own fields, ``access.basic_permit`` is enough."""
    return hydrate_permits(conn, [permit_row(conn, permit_id)], include_internal=include_internal)[0]


def summarize_permits(conn: Conn, rows: list[Row], include_internal: bool = True) -> list[dict]:
    """What a list shows of these permits: see ``PermitSummaryOut``."""
    ids = [r["id"] for r in rows]
    documents = related.documents_by_permit(conn, ids)
    steps = related.workflow_steps_by_permit(conn, ids, include_internal)
    fees = related.fees_by_permit(conn, ids, include_internal)
    types = related.type_settings_by_id(conn, list({r["permit_type_id"] for r in rows if r["permit_type_id"] is not None}))
    wanted = related.checklists_by_use(conn, sorted({r["permit_use_id"] for r in rows if r["permit_use_id"]}))
    insured = contractors_with_insurance(conn, sorted({r["contractor_id"] for r in rows if r["contractor_id"]}))
    renewal_revoked = related.revoked_renewals(conn, ids)
    today, zone = city_today(conn), city_timezone(conn)
    out = []
    for r in rows:
        fields = _permit_fields(r, include_internal, types.get(r["permit_type_id"], {}), today, zone)
        checklist = _document_checklist(r, documents.get(r["id"], []), wanted.get(r["permit_use_id"], []), insured)
        out.append({
            **{name: fields[name] for name in _SUMMARY_FIELDS},
            "renewal_revoked": r["id"] in renewal_revoked,
            "missing_documents": _missing(checklist),
            "workflow_steps": steps.get(r["id"], []),
            "fee_summary": _fee_summary(r, fees.get(r["id"], [])),
        })
    return out
