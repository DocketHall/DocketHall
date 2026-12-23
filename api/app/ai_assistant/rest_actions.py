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

"""AI tools that run the same code as the matching REST route.

Checks, notifications and history therefore cannot differ between the assistant and the app. Each
function manages its own database connection, because some steps must happen after the commit.
"""

from __future__ import annotations

from datetime import date
import math

from fastapi import HTTPException
from psycopg import sql
from pydantic import ValidationError

from ..audit import record_audit
from ..auth import has_permission
from ..db import pool
from ..registry import is_module_enabled
from ..spots_core import refuse_if_sold_by_spot
from .tool_helpers import _find_cms_record, _format_blog_body

_INSPECTION_RESULT_ALIASES = {"pass": "passed", "fail": "failed"}


def _text(args: dict, key: str, default: str = "") -> str:
    return str(args.get(key) or "").strip() or default


def _sent(args: dict, *keys: str) -> dict[str, str]:
    """The named text arguments that were sent, including ones sent empty to clear a field."""
    return {k: str(args[k]).strip() for k in keys if args.get(k) is not None}


def _iso_date(args: dict, key: str) -> str:
    raw = _text(args, key)
    if raw:
        try:
            date.fromisoformat(raw)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"{key} must be a valid YYYY-MM-DD date") from exc
    return raw


def _id_by_number(table: str, column: str, number: str, label: str) -> int:
    with pool.connection() as conn:
        row = conn.execute(
            sql.SQL("SELECT id FROM {} WHERE UPPER({}) = UPPER(%s)").format(sql.Identifier(table), sql.Identifier(column)),
            (number,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"{label} {number} not found")
    return row[0]


def _require_new_title(table: str, title: str, kind: str, update_tool: str, *, has_slug: bool) -> None:
    """Creating never edits or publishes something that is already there."""
    if not title:
        raise HTTPException(status_code=400, detail=f"A title is required for the {kind}")
    with pool.connection() as conn:
        found = _find_cms_record(conn, table, None, title, has_slug=has_slug)
    if found:
        raise HTTPException(
            status_code=409,
            detail=f"A {kind} titled '{found[1]}' already exists (ID {found[0]}). Use {update_tool} to change or publish it.",
        )


def _require_cms_record(table: str, rec_id, title: str, kind: str, list_tool: str, *, has_slug: bool) -> int:
    with pool.connection() as conn:
        found = _find_cms_record(conn, table, rec_id, title, has_slug=has_slug)
    if not found:
        raise HTTPException(
            status_code=404, detail=f"{kind} not found. Use {list_tool} to find its ID or exact title."
        )
    return found[0]


def _find_permit(pnum: str) -> tuple[int, str] | None:
    with pool.connection() as conn:
        return conn.execute(
            "SELECT id, permit_number FROM permits WHERE UPPER(permit_number) = UPPER(%s)", (pnum,)
        ).fetchone()


def _update_permit_status(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..permits.helpers import apply_permit_status_change, notify_permit_status_change

    pnum = str(args.get("permit_number") or "").strip()
    permit = _find_permit(pnum)
    if not permit:
        return {"ok": False, "error": f"Permit '{pnum}' not found"}, None
    # Overrides stay a staff decision on the permit page, so none are offered here.
    with pool.connection() as conn, conn.transaction():
        change = apply_permit_status_change(
            conn,
            permit[0],
            str(args.get("status") or "").strip().lower(),
            user,
            review_notes=str(args.get("notes") or "").strip() or None,
        )
        notify_permit_status_change(change, conn=conn)
    return (
        {"ok": True, "permit_id": change["id"], "permit_number": change["permit_number"], "status": change["status"]},
        {"summary": f"Updated {change['permit_number']} status to {change['status']}", "route": "/app/permits-review"},
    )


def _add_permit_fee(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..permits.fees_and_renewals import add_fee_entry
    from ..permits.models import FeeEntryIn

    try:
        amount = float(args["amount_dollars"])
    except (TypeError, ValueError):
        return {"ok": False, "error": "Invalid amount_dollars"}, None
    if not math.isfinite(amount) or amount <= 0 or amount > 1_000_000.0:
        return {"ok": False, "error": "amount_dollars must be a finite value between $0.01 and $1,000,000"}, None
    etype = str(args.get("entry_type") or "fee").strip().lower()
    if etype not in {"fee", "payment", "refund", "waiver", "adjustment"}:
        return {"ok": False, "error": f"Invalid entry_type '{etype}'"}, None
    pnum = str(args["permit_number"]).strip()
    permit = _find_permit(pnum)
    if not permit:
        return {"ok": False, "error": f"Permit {pnum} not found"}, None
    add_fee_entry(
        permit[0],
        FeeEntryIn(
            entry_type=etype,
            description=str(args["description"]),
            amount_dollars=amount,
            notes=str(args.get("notes") or ""),
        ),
        None,
        user,
    )
    return (
        {"ok": True, "permit_id": permit[0], "permit_number": permit[1], "amount_cents": int(round(amount * 100))},
        {"summary": f"Added ${amount:.2f} {etype} to {permit[1]}", "route": "/app/permits-review"},
    )


def _finalize_agenda(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..agendas.routes import finalize_agenda, notify_agenda_finalized, prewarm_agenda_pdfs

    with pool.connection() as conn, conn.transaction():
        agenda, newly_finalized = finalize_agenda(conn, int(args["agenda_id"]), user)
        if newly_finalized:
            notify_agenda_finalized(agenda, user, conn=conn)
    if newly_finalized:
        prewarm_agenda_pdfs(agenda["id"])
    verb = "Finalized agenda" if newly_finalized else "Already finalized: agenda"
    return (
        {"ok": True, "agenda_id": agenda["id"], "title": agenda["title"], "status": agenda["status"]},
        {"summary": f"{verb} #{agenda['id']}: {agenda['title']}", "route": f"/app/agendas/{agenda['id']}"},
    )


def _assign_todo_to_agenda(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..agendas.backlog import assign_backlog_item_to_agenda

    agenda_id = int(args["agenda_id"])
    section = str(args.get("section_name") or "").strip() or "New Business"
    with pool.connection() as conn, conn.transaction():
        item_id = assign_backlog_item_to_agenda(conn, int(args["todo_id"]), agenda_id, user, section=section)
        title = conn.execute("SELECT title FROM agenda_items WHERE id = %s", (item_id,)).fetchone()[0]
    return (
        {"ok": True, "item_id": item_id, "agenda_id": agenda_id, "title": title},
        {"summary": f"Assigned '{title}' to agenda #{agenda_id}", "route": f"/app/agendas/{agenda_id}"},
    )


def _decide_council_submission(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..agendas.council_submissions import (
        AcceptSubmissionIn,
        DeclineSubmissionIn,
        accept_council_submission,
        decline_council_submission,
    )

    decision = str(args["decision"]).strip().lower()
    if decision not in ("accept", "decline"):
        return {"ok": False, "error": "Invalid decision. Must be 'accept' or 'decline'."}, None
    sub_id = int(args["submission_id"])
    if decision == "decline":
        decline_council_submission(
            sub_id, DeclineSubmissionIn(review_note=str(args.get("review_note") or "")), None, user
        )
        return (
            {"ok": True, "submission_id": sub_id, "status": "declined"},
            {"summary": f"Declined submission #{sub_id}", "route": "/app/council"},
        )
    if args.get("agenda_id") is None:
        return {"ok": False, "error": "agenda_id is required to accept a submission"}, None
    res = accept_council_submission(sub_id, AcceptSubmissionIn(agenda_id=int(args["agenda_id"])), None, user)
    return (
        {"ok": True, "submission_id": sub_id, **res},
        {
            "summary": f"Accepted submission #{sub_id} onto agenda #{res['agenda_id']}",
            "route": f"/app/agendas/{res['agenda_id']}",
        },
    )


def _update_code_section(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..codification.routes import SectionPatch, update_section

    section_id = args.get("section_id")
    number = str(args.get("section_number") or "").strip()
    if section_id is None and not number:
        return {"ok": False, "error": "Either section_id or section_number is required"}, None
    if section_id is None:
        with pool.connection() as conn:
            matches = conn.execute(
                "SELECT id FROM code_sections WHERE LOWER(section_number) = LOWER(%s) LIMIT 2", (number,)
            ).fetchall()
        if not matches:
            return {"ok": False, "error": "Code section not found"}, None
        if len(matches) > 1:
            return {"ok": False, "error": f"Multiple code sections match '{number}'; specify section_id"}, None
        section_id = matches[0][0]
    fields = {
        k: args[k] for k in ("title", "body", "summary", "ordinance_ref", "is_published") if args.get(k) is not None
    }
    if not fields:
        return {"ok": False, "error": "No fields provided to update"}, None
    changes_text = any(k in fields for k in ("title", "body", "ordinance_ref"))
    row = update_section(
        int(section_id),
        SectionPatch(**fields, change_summary="Section updated via AI assistant" if changes_text else ""),
        None,
        user,
    )
    return (
        {"ok": True, "section_id": row["id"], "section_number": row["section_number"], "title": row["title"]},
        {"summary": f"Updated code section {row['section_number']}: {row['title']}", "route": "/app/codification-admin"},
    )


def _update_foia_request(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..records import FOIA_STATUSES, FoiaRequestPatch, update_foia_request

    fields = {k: str(args[k]) for k in ("status", "assigned_to", "response_notes") if args.get(k) is not None}
    status = fields.get("status", "").strip().lower()
    if "status" in fields and status not in FOIA_STATUSES:
        return {"ok": False, "error": f"Invalid status '{status}'. Must be one of: {', '.join(FOIA_STATUSES)}"}, None
    fee = args.get("fee_estimate") if args.get("fee_estimate") is not None else args.get("estimated_fee")
    if fee is not None:
        fields["fee_estimate"] = str(fee)
    number = str(args["request_number"]).strip()
    with pool.connection() as conn:
        found = conn.execute(
            "SELECT id FROM public_records_requests WHERE request_number = %s", (number,)
        ).fetchone()
    if not found:
        return {"ok": False, "error": f"FOIA request {number} not found"}, None
    row = update_foia_request(found[0], FoiaRequestPatch(**fields), user)
    return (
        {"ok": True, "request_id": row["id"], "request_number": row["request_number"], "status": row["status"]},
        {"summary": f"Updated FOIA {row['request_number']} ({row['status']})", "route": "/app/records-repo"},
    )


def find_permit_choice(args: dict) -> tuple[tuple[int, str], tuple[int, str]]:
    """The active permit type and use named in the arguments. A near match is never guessed."""
    type_name, use_name = _text(args, "permit_type_name"), _text(args, "permit_use_name")
    with pool.connection() as conn:
        types = conn.execute("SELECT id, name FROM permit_types WHERE is_active = TRUE ORDER BY sort_order, id").fetchall()
        ptype = next((t for t in types if t[1].strip().lower() == type_name.lower()), None)
        if not ptype:
            raise HTTPException(
                status_code=400,
                detail=f"Permit type '{type_name}' not found. Available types: {', '.join(t[1] for t in types) or 'none'}",
            )
        refuse_if_sold_by_spot(conn, ptype[0])
        uses = conn.execute(
            "SELECT id, name FROM permit_uses WHERE permit_type_id = %s AND is_active = TRUE ORDER BY sort_order, id",
            (ptype[0],),
        ).fetchall()
    puse = next((u for u in uses if u[1].strip().lower() == use_name.lower()), None)
    if not puse and not use_name and len(uses) == 1:
        puse = uses[0]
    if not puse:
        problem = f"Permit use '{use_name}' not found" if use_name else "A permit use is required"
        raise HTTPException(
            status_code=400,
            detail=f"{problem}. Available uses for {ptype[1]}: {', '.join(u[1] for u in uses) or 'none'}",
        )
    return (ptype[0], ptype[1]), (puse[0], puse[1])


def _create_permit(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..permits.models import PermitCreateIn
    from ..permits.routes import create_permit

    ptype, puse = find_permit_choice(args)
    # The assistant cannot accept the application terms for anyone, so without them this is a draft.
    accepted = args.get("accepted_terms") is True
    permit = create_permit(
        PermitCreateIn(
            permit_type_id=ptype[0],
            permit_use_id=puse[0],
            applicant_name=_text(args, "applicant_name"),
            applicant_email=_text(args, "applicant_email"),
            applicant_phone=_text(args, "applicant_phone"),
            property_address=_text(args, "property_address"),
            project_description=_text(args, "description"),
            accepted_terms=accepted,
            save_as_draft=not accepted,
        ),
        None,
        user,
    )
    number = permit["permit_number"]
    summary = (
        f"Submitted {ptype[1]} ({number})"
        if accepted
        else f"Saved draft {ptype[1]} ({number}). Open it in My Permits to accept the terms and submit it"
    )
    return (
        {
            "ok": True,
            "permit_id": permit["id"],
            "permit_number": number,
            "permit_type": ptype[1],
            "permit_use": puse[1],
            "status": permit["status"],
        },
        {"summary": summary, "route": "/app/permits-review" if accepted else "/app/my-permits"},
    )


def _schedule_inspection(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..permits.models import InspectionIn
    from ..permits.workflow_and_inspections import add_inspection

    pnum = _text(args, "permit_number")
    permit = _find_permit(pnum)
    if not permit:
        return {"ok": False, "error": f"Permit '{pnum}' not found"}, None
    itype, when = _text(args, "inspection_type", "Site Inspection"), _iso_date(args, "scheduled_date")
    updated = add_inspection(
        permit[0],
        InspectionIn(
            inspection_type=itype,
            scheduled_date=when,
            inspector=_text(args, "inspector"),
            notes=_text(args, "notes"),
        ),
        None,
        user,
    )
    inspection_id = max((i["id"] for i in updated.get("inspections") or []), default=None)
    return (
        {"ok": True, "inspection_id": inspection_id, "permit_number": permit[1], "inspection_type": itype, "scheduled_date": when},
        {"summary": f"Scheduled {itype} on {permit[1]}" + (f" for {when}" if when else ""), "route": "/app/field-inspector"},
    )


def _update_inspection(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..permits import INSPECTION_RESULTS
    from ..permits.models import InspectionPatch
    from ..permits.workflow_and_inspections import update_inspection

    insp_id = int(args["inspection_id"])
    fields = _sent(args, "inspector", "notes")
    if _text(args, "result"):
        result = _text(args, "result").lower()
        fields["result"] = _INSPECTION_RESULT_ALIASES.get(result, result)
        if fields["result"] not in INSPECTION_RESULTS:
            return {"ok": False, "error": f"Invalid inspection result '{result}'. Must be one of: {', '.join(INSPECTION_RESULTS)}"}, None
    if _text(args, "scheduled_date"):
        fields["scheduled_date"] = _iso_date(args, "scheduled_date")
    if not fields:
        return {"ok": False, "error": "No fields provided"}, None
    with pool.connection() as conn:
        found = conn.execute(
            "SELECT permit_id, inspection_type, result FROM permit_inspections WHERE id = %s", (insp_id,)
        ).fetchone()
    if not found:
        return {"ok": False, "error": f"Inspection #{insp_id} not found"}, None
    update_inspection(found[0], insp_id, InspectionPatch(**fields), None, user)
    result = fields.get("result", found[2])
    return (
        {"ok": True, "inspection_id": insp_id, "inspection_type": found[1], "result": result},
        {"summary": f"Updated inspection #{insp_id} ({found[1]}: {result})", "route": "/app/field-inspector"},
    )


def _send_permit_message(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..permits.models import PermitMessageIn
    from ..permits.workflow_and_inspections import post_permit_message

    pnum = _text(args, "permit_number")
    permit = _find_permit(pnum)
    if not permit:
        return {"ok": False, "error": f"Permit {pnum} not found"}, None
    internal = bool(args.get("is_internal"))
    post_permit_message(permit[0], PermitMessageIn(body=_text(args, "body"), is_internal=internal), None, user)
    return (
        {"ok": True, "permit_id": permit[0], "permit_number": permit[1], "is_internal": internal},
        {"summary": f"Posted {'internal note' if internal else 'message'} on permit {permit[1]}", "route": "/app/permits-review"},
    )


def _create_parcel(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..permits.imports_and_contractors import create_or_update_parcel
    from ..permits.models import ParcelIn

    parcel_id, address = _text(args, "parcel_id"), _text(args, "address")
    with pool.connection() as conn:
        if conn.execute("SELECT 1 FROM permit_parcels WHERE parcel_id = %s", (parcel_id,)).fetchone():
            return {"ok": False, "error": f"Parcel {parcel_id} already exists. Change it in the parcel registry instead."}, None
    row = create_or_update_parcel(
        ParcelIn(
            parcel_id=parcel_id,
            address=address,
            owner_name=_text(args, "owner_name"),
            zoning_district=_text(args, "zoning_district"),
            notes=_text(args, "notes"),
        ),
        user,
    )
    return (
        {"ok": True, "id": row["id"], "parcel_id": row["parcel_id"], "address": row["address"]},
        {"summary": f"Added parcel {row['parcel_id']} ({row['address']})", "route": "/app/permits-review"},
    )


def _add_contractor_license(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..permits.imports_and_contractors import create_contractor
    from ..permits.models import ContractorIn

    row = create_contractor(
        ContractorIn(
            license_number=_text(args, "license_number"),
            business_name=_text(args, "business_name"),
            license_type=_text(args, "license_type", "General Contractor"),
            email=_text(args, "email"),
            phone=_text(args, "phone"),
        ),
        user,
    )
    return (
        {"ok": True, "contractor_id": row["id"], "business_name": row["business_name"], "license_number": row["license_number"]},
        {"summary": f"Added contractor: {row['business_name']} ({row['license_number']})", "route": "/app/contractors"},
    )


def _update_contractor_license(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..permits.imports_and_contractors import update_contractor
    from ..permits.models import ContractorPatch

    fields = _sent(args, "status", "email", "phone", "license_type")
    if not fields:
        return {"ok": False, "error": "No fields provided"}, None
    if "status" in fields:
        fields["status"] = fields["status"].lower()
    contractor_id = args.get("contractor_id")
    if contractor_id is None:
        contractor_id = _id_by_number("contractor_licenses", "license_number", _text(args, "license_number"), "Contractor license")
    row = update_contractor(int(contractor_id), ContractorPatch(**fields), user)
    return (
        {"ok": True, "contractor_id": row["id"], "business_name": row["business_name"], "license_number": row["license_number"], "status": row["status"]},
        {"summary": f"Updated contractor {row['business_name']} ({row['status']})", "route": "/app/contractors"},
    )


def _create_compliance_program(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..permits.compliance import create_compliance_program
    from ..permits.models import ComplianceProgramIn

    row = create_compliance_program(
        ComplianceProgramIn(
            program_type=_text(args, "program_type"),
            property_address=_text(args, "property_address"),
            owner_name=_text(args, "owner_name"),
            cycle_months=int(args.get("cycle_months") or 12),
            next_inspection_date=_iso_date(args, "next_inspection_date"),
            notes=_text(args, "notes"),
        ),
        user,
    )
    return (
        {"ok": True, "program_id": row["id"], "program_type": row["program_type"], "property_address": row["property_address"]},
        {"summary": f"Created {row['program_type']} compliance program at {row['property_address']}", "route": "/app/compliance-programs"},
    )


def _record_compliance_inspection(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..permits.compliance import record_compliance_inspection
    from ..permits.models import ComplianceRecordInspectionIn

    result = _text(args, "result").lower()
    result = _INSPECTION_RESULT_ALIASES.get(result, result)
    row = record_compliance_inspection(
        int(args["program_id"]),
        ComplianceRecordInspectionIn(result=result, inspector=_text(args, "inspector"), notes=_text(args, "notes")),
        user,
    )
    return (
        {"ok": True, "program_id": row["id"], "result": result, "status": row["status"], "next_inspection_date": row["next_inspection_date"]},
        {"summary": f"Recorded {result} on {row['program_type']} ({row['property_address']})", "route": "/app/compliance-programs"},
    )


def _create_complaint(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..complaints.helpers import ComplaintCreateIn
    from ..complaints.public import file_complaint

    name, address = _text(args, "complainant_name"), _text(args, "property_address")
    anonymous = args.get("is_anonymous")
    row = file_complaint(
        ComplaintCreateIn(
            intake_channel="oral" if has_permission(user, "complaints.manage") else "written",
            is_anonymous=(not name) if anonymous is None else bool(anonymous),
            complainant_name=name,
            subject_property_address=address,
            ordinance_section=_text(args, "ordinance_section"),
            conduct_description=_text(args, "description"),
        ),
        None,
        user,
    )
    return (
        {"ok": True, "complaint_id": row["id"], "complaint_number": row["complaint_number"], "property_address": address},
        {"summary": f"Logged complaint {row['complaint_number']}" + (f" ({address})" if address else ""), "route": "/app/complaints-manage"},
    )


def _update_complaint(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..complaints.helpers import ComplaintPatchIn
    from ..complaints.routes import update_complaint

    fields = _sent(args, "status", "enforcement_stage", "assigned_to", "investigation_report", "final_resolution")
    if not fields:
        return {"ok": False, "error": "No fields provided to update"}, None
    if "status" in fields:
        fields["status"] = fields["status"].lower()
    complaint_id = _id_by_number("complaints", "complaint_number", _text(args, "complaint_number"), "Complaint")
    row = update_complaint(complaint_id, ComplaintPatchIn(**fields), None, user)
    return (
        {"ok": True, "complaint_id": complaint_id, "complaint_number": row["complaint_number"], "status": row["status"]},
        {"summary": f"Updated complaint {row['complaint_number']} ({row['status']})", "route": "/app/complaints-manage"},
    )


def _create_work_order(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..complaints.public import WorkOrderIn, create_work_order_staff

    row = create_work_order_staff(
        WorkOrderIn(
            category=_text(args, "category", "Pothole / Street"),
            location=_text(args, "location"),
            description=_text(args, "description"),
            priority=_work_order_priority(args) or "normal",
        ),
        user,
    )
    return (
        {"ok": True, "work_order_id": row["id"], "work_order_number": row["work_order_number"], "location": row["location"]},
        {"summary": f"Created work order {row['work_order_number']} ({row['location']})", "route": "/app/complaints-manage"},
    )


def _work_order_priority(args: dict) -> str:
    priority = _text(args, "priority").lower()
    return "emergency" if priority == "urgent" else priority


def _update_work_order(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..complaints.public import WorkOrderPatch, update_work_order

    fields = _sent(args, "status", "assigned_crew", "completion_notes")
    if _work_order_priority(args):
        fields["priority"] = _work_order_priority(args)
    if not fields:
        return {"ok": False, "error": "No fields provided to update"}, None
    wo_id = _id_by_number("public_works_orders", "work_order_number", _text(args, "work_order_number"), "Work order")
    row = update_work_order(wo_id, WorkOrderPatch(**fields), user)
    return (
        {"ok": True, "work_order_id": row["id"], "work_order_number": row["work_order_number"], "status": row["status"]},
        {"summary": f"Updated work order {row['work_order_number']} ({row['status']})", "route": "/app/complaints-manage"},
    )


def _create_public_record(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..records import RecordCreateIn, create_record

    row = create_record(
        RecordCreateIn(
            title=_text(args, "title"),
            category=_text(args, "category", "Policy"),
            counterparty=_text(args, "counterparty"),
            notes=_text(args, "notes"),
            is_public=bool(args.get("is_public")),
        ),
        None,
        user,
    )
    return (
        {"ok": True, "record_id": row["id"], "doc_number": row["doc_number"], "title": row["title"], "category": row["category"], "is_public": row["is_public"]},
        {"summary": f"Created {row['category']} {row['doc_number']}: {row['title']}", "route": "/app/records-repo"},
    )


def _update_public_record(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..records import RecordPatchIn, update_record

    fields: dict = _sent(args, "title", "category", "notes")
    if args.get("is_public") is not None:
        fields["is_public"] = bool(args["is_public"])
    if not fields:
        return {"ok": False, "error": "No fields provided to update"}, None
    row = update_record(int(args["doc_id"]), RecordPatchIn(**fields), user)
    return (
        {"ok": True, "doc_id": row["id"], "doc_number": row["doc_number"], "title": row["title"], "is_public": row["is_public"]},
        {"summary": f"Updated record {row['doc_number']} ('{row['title']}')", "route": "/app/records-repo"},
    )


def _create_code_chapter(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..codification.routes import ChapterIn, create_chapter

    with pool.connection() as conn:
        next_sort = conn.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM code_chapters").fetchone()[0]
    row = create_chapter(
        ChapterIn(
            code_prefix=_text(args, "code_prefix"),
            title=_text(args, "title"),
            description=_text(args, "description"),
            sort_order=next_sort,
            is_published=bool(args.get("is_published")),
        ),
        user,
    )
    return (
        {"ok": True, "chapter_id": row["id"], "code_prefix": row["code_prefix"], "title": row["title"], "is_published": row["is_published"]},
        {"summary": f"Created code chapter {row['code_prefix']}: {row['title']}", "route": "/app/codification-admin"},
    )


def _create_code_section(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..codification.routes import SectionIn, create_section

    chapter_id = int(args["chapter_id"])
    with pool.connection() as conn:
        if not conn.execute("SELECT 1 FROM code_chapters WHERE id = %s", (chapter_id,)).fetchone():
            return {"ok": False, "error": f"Code chapter #{chapter_id} not found"}, None
        next_sort = conn.execute(
            "SELECT COALESCE(MAX(sort_order), 0) + 1 FROM code_sections WHERE chapter_id = %s", (chapter_id,)
        ).fetchone()[0]
    row = create_section(
        SectionIn(
            chapter_id=chapter_id,
            section_number=_text(args, "section_number"),
            title=_text(args, "title"),
            body=_text(args, "body"),
            summary=_text(args, "summary"),
            ordinance_ref=_text(args, "ordinance_ref"),
            sort_order=next_sort,
            is_published=bool(args.get("is_published")),
        ),
        None,
        user,
    )
    return (
        {"ok": True, "section_id": row["id"], "section_number": row["section_number"], "title": row["title"], "is_published": row["is_published"]},
        {"summary": f"Created code section {row['section_number']}: {row['title']}", "route": "/app/codification-admin"},
    )


def _notice_category(args: dict) -> str:
    raw = _text(args, "category").lower()
    return {"news": "news", "bid": "bid", "bid / rfp": "bid", "rfp": "bid", "job": "job", "job posting": "job"}.get(
        raw, "public_notice"
    )


def _create_notice(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..notices import NoticeIn, create_notice

    title, summary = _text(args, "title"), _text(args, "summary")
    _require_new_title("city_notices", title, "notice", "update_notice", has_slug=False)
    row = create_notice(
        NoticeIn(
            title=title,
            category=_notice_category(args),
            summary=summary,
            body=_text(args, "body", summary or title),
            is_published=bool(args.get("is_public")),
        ),
        None,
        user,
    )
    return (
        {"ok": True, "notice_id": row["id"], "title": row["title"], "category": row["category"], "is_published": row["is_published"]},
        {"summary": f"Created {row['category']} ({_state(row['is_published'])}): {row['title']}", "route": "/app/notices-manage"},
    )


def _update_notice(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..notices import NoticePatch, update_notice

    notice_id = _require_cms_record(
        "city_notices", args.get("notice_id"), _text(args, "title_match") or _text(args, "title"),
        "Notice", "list_notices", has_slug=False,
    )
    fields = _content_fields(args, summary_field="summary", flag="is_public")
    if _text(args, "category"):
        fields["category"] = _notice_category(args)
    row = update_notice(notice_id, NoticePatch(**fields), None, user)
    return (
        {"ok": True, "notice_id": row["id"], "title": row["title"], "is_published": row["is_published"]},
        {"summary": f"Updated notice '{row['title']}' ({_state(row['is_published'])})", "route": "/app/notices-manage"},
    )


def _content_fields(args: dict, *, summary_field: str, flag: str) -> dict:
    """Changed fields of a notice or blog post. An empty title or body leaves the saved one alone."""
    fields: dict = {k: _text(args, k) for k in ("title", "body") if _text(args, k)}
    if args.get("summary") is not None:
        fields[summary_field] = _text(args, "summary")
    if args.get(flag) is not None:
        fields["is_published"] = bool(args[flag])
    return fields


def _state(published: bool) -> str:
    return "published" if published else "draft"


def _create_blog_post(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..blog.helpers import PostIn
    from ..blog.routes import create_post

    title = _text(args, "title")
    _require_new_title("blog_posts", title, "blog post", "update_blog_post", has_slug=True)
    with pool.connection() as conn:
        category = conn.execute("SELECT id FROM blog_categories ORDER BY id ASC LIMIT 1").fetchone()
        if not category:
            category = conn.execute(
                "INSERT INTO blog_categories (name, slug) VALUES ('City News', 'city-news') RETURNING id"
            ).fetchone()
    row = create_post(
        PostIn(
            category_id=category[0],
            title=title,
            lead_in=_text(args, "summary"),
            body=_format_blog_body(_text(args, "body")),
            is_published=bool(args.get("is_published")),
        ),
        None,
        user,
    )
    return (
        {"ok": True, "post_id": row["id"], "slug": row["slug"], "title": row["title"], "is_published": row["is_published"]},
        {"summary": f"Created blog post ({_state(row['is_published'])}): {row['title']}", "route": "/app/blog-manage"},
    )


def _update_blog_post(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..blog.helpers import PostPatch
    from ..blog.routes import update_post

    post_id = _require_cms_record(
        "blog_posts", args.get("post_id"), _text(args, "title_match") or _text(args, "title"),
        "Blog post", "list_blog_posts", has_slug=True,
    )
    fields = _content_fields(args, summary_field="lead_in", flag="is_published")
    if "body" in fields:
        fields["body"] = _format_blog_body(fields["body"])
    row = update_post(post_id, PostPatch(**fields), None, user)
    return (
        {"ok": True, "post_id": row["id"], "slug": row["slug"], "title": row["title"], "is_published": row["is_published"]},
        {"summary": f"Updated blog post '{row['title']}' ({_state(row['is_published'])})", "route": "/app/blog-manage"},
    )


def _update_bill(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..money import parse_fee_cents
    from ..payments.bills import BillPatchIn, update_bill
    from ..payments.bills import bill_ledger_route

    ref = _text(args, "reference_number")
    with pool.connection() as conn:
        found = conn.execute("SELECT id, bill_type FROM municipal_bills WHERE reference_number = %s", (ref,)).fetchone()
    if not found:
        return {"ok": False, "error": f"Bill or citation {ref} not found"}, None
    module = {"utility": "utilities", "citation": "citations"}.get(found[1])
    if module and not is_module_enabled(module):
        return {"ok": False, "error": f"The '{module}' module is currently disabled."}, None
    fields = _sent(args, "amount_due", "dispute_status", "notes")
    if "amount_due" in fields and parse_fee_cents(str(fields["amount_due"])) > 100_000_000:
        return {"ok": False, "error": "amount_due must be at most $1,000,000"}, None
    if _text(args, "due_date"):
        fields["due_date"] = _iso_date(args, "due_date")
    if not fields:
        return {"ok": False, "error": "No fields provided to update"}, None
    update_bill(found[0], BillPatchIn(**fields), user)
    return (
        {"ok": True, "bill_id": found[0], "reference_number": ref},
        {"summary": f"Updated {ref}", "route": f"/app/{bill_ledger_route(found[1])}"},
    )


def _decide_facility_reservation(args: dict, user: dict) -> tuple[dict, dict | None]:
    from ..calendar_mod import ReservationPatch, update_reservation

    status = _text(args, "status").lower()
    row = update_reservation(
        int(args["reservation_id"]),
        ReservationPatch(
            status="declined" if status == "denied" else status,
            staff_notes=_text(args, "staff_notes") or None,
        ),
        None,
        user,
    )
    return (
        {"ok": True, "reservation_id": row["id"], "reservation_number": row["reservation_number"], "status": row["status"]},
        {"summary": f"Set reservation {row['reservation_number']} to {row['status']}", "route": "/app/calendar-manage"},
    )


REST_ACTIONS = {
    "create_permit": _create_permit,
    "schedule_inspection": _schedule_inspection,
    "update_inspection": _update_inspection,
    "send_permit_message": _send_permit_message,
    "create_parcel": _create_parcel,
    "add_contractor_license": _add_contractor_license,
    "update_contractor_license": _update_contractor_license,
    "create_compliance_program": _create_compliance_program,
    "record_compliance_inspection": _record_compliance_inspection,
    "create_complaint": _create_complaint,
    "update_complaint": _update_complaint,
    "create_work_order": _create_work_order,
    "update_work_order": _update_work_order,
    "create_public_record": _create_public_record,
    "update_public_record": _update_public_record,
    "create_code_chapter": _create_code_chapter,
    "create_code_section": _create_code_section,
    "create_notice": _create_notice,
    "update_notice": _update_notice,
    "create_blog_post": _create_blog_post,
    "update_blog_post": _update_blog_post,
    "update_bill": _update_bill,
    "decide_facility_reservation": _decide_facility_reservation,
    "update_permit_status": _update_permit_status,
    "add_permit_fee": _add_permit_fee,
    "finalize_agenda": _finalize_agenda,
    "assign_todo_to_agenda": _assign_todo_to_agenda,
    "decide_council_submission": _decide_council_submission,
    "update_code_section": _update_code_section,
    "update_foia_request": _update_foia_request,
}


def run_rest_action(name: str, args: dict, user: dict) -> tuple[dict, dict | None]:
    """Run one of REST_ACTIONS and report a refused request as a plain error message."""
    try:
        result, card = REST_ACTIONS[name](args, user)
    except HTTPException as exc:
        return {"ok": False, "error": str(exc.detail)}, None
    except ValidationError as exc:
        first = exc.errors()[0]
        field = ".".join(str(p) for p in first.get("loc", ()))
        return {"ok": False, "error": f"{field}: {first.get('msg', 'invalid value')}"}, None
    if card:
        card = {"tool": name, **card}
        record_audit(user["username"], f"ai.{name}", "ai_tool", "", card["summary"])
    return result, card
