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


"""What the assistant's tools for this module do. ``tools.py`` says who may use each."""
from __future__ import annotations

import json
import logging
import math
from datetime import datetime

from fastapi import HTTPException

from ... import db, registry, storage
from ...civic_time import city_timezone
from ...db import pool
from ...offers import MeetingItem, MeetingItems
from ...registry import is_feature_enabled
from ...rows import Conn, Row
from ...tool_call import ToolCall, ToolResult
from ...tool_helpers import (
    INSPECTION_RESULT_ALIASES,
    date_arg,
    extract_document_text,
    read_storage_object_limited,
    sent_args,
    text_arg,
)
from ...untrusted_text import wrap_untrusted
from . import queries
from .applications import apply_for_permit
from .fee_routes import record_fee_entry
from .inspections import edit_inspection, schedule_inspection
from .related_records import documents_by_permit
from .messages import add_permit_message
from .models import (
    FeeEntryIn,
    InspectionIn,
    InspectionPatch,
    ParcelIn,
    PermitCreateIn,
    PermitMessageIn,
    PermitPatchIn,
)
from .parcels import save_parcel
from .public_hearing import agenda_text, permit_for_agenda, record_agenda_push
from .routes import edit_permit
from .schema import INSPECTION_RESULTS
from .sold_permits import refuse_if_sold_by_module

logger = logging.getLogger(__name__)


def _extract_permit_docs_from_storage(canonical_pnum: str, doc_rows: list[Row]) -> tuple[dict, None]:
    bucket = storage.document_bucket()
    client = storage.get_storage_client()
    extracted: list[dict] = []
    for r in doc_rows:
        did, fname_doc, dcat = r["id"], r["filename"], r["doc_category"]
        ctype, obj_key, is_sup = r["content_type"], r["object_key"], r["is_superseded"]
        try:
            obj = client.get_object(bucket, obj_key)
            try:
                data = read_storage_object_limited(obj)
            finally:
                obj.close()
                obj.release_conn()
            text, truncated = extract_document_text(fname_doc, ctype or "", data)
        except ValueError as exc:
            text, truncated = f"[Unable to read {fname_doc}: {exc}]", False
        except Exception:
            logger.warning("Unable to read permit document id=%s", did, exc_info=True)
            text, truncated = f"[Unable to read {fname_doc}]", False
        extracted.append({
            "id": did,
            "filename": wrap_untrusted(fname_doc),
            "doc_type": wrap_untrusted(dcat),
            "is_superseded": bool(is_sup),
            "text": wrap_untrusted(text),
            "truncated": truncated,
        })
    return ({"ok": True, "permit_number": canonical_pnum, "documents": extracted}, None)


def document_reading_off() -> str | None:
    if is_feature_enabled("ai_assistant", "permit_document_reading"):
        return None
    return "Permit attachment reading is disabled in Modules -> Ask City Hall (AI)."


def read_permit_document_tool(args: dict) -> tuple[dict, None]:
    if off := document_reading_off():
        return ({"ok": False, "error": off}, None)
    pnum = str(args.get("permit_number") or "").strip()
    doc_id = args.get("document_id")
    with db.pool.connection() as conn:
        permit = queries.permit_by_number(conn, pnum)
        if not permit:
            return ({"ok": False, "error": f"Permit '{pnum}' not found"}, None)
        if doc_id is not None:
            document = queries.permit_document(conn, permit["id"], int(doc_id))
            doc_rows = [document] if document else []
        else:
            doc_rows = queries.current_documents(conn, permit["id"], limit=8)
    if not doc_rows:
        return ({"ok": True, "permit_number": permit["permit_number"], "documents": []}, None)
    return _extract_permit_docs_from_storage(permit["permit_number"], doc_rows)


def _day(conn: Conn, moment: datetime | None) -> str:
    """The city's date of a moment, or "" without one."""
    return moment.astimezone(city_timezone(conn)).date().isoformat() if moment else ""


def list_permits_tool(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    q = str(args.get("query") or "").strip()
    st_f = str(args.get("status") or "").strip().lower()
    rows = queries.search_permits(conn, q, st_f, limit=12, oldest_first=bool(args.get("oldest_first")))
    return (
        {"ok": True, "permits": [{"permit_number": r["permit_number"], "type": r["permit_type_name"], "use": r["permit_use_name"], "address": wrap_untrusted(r["property_address"]), "status": r["status"], "fee": r["fee_amount"], "submitted_on": _day(conn, r["submitted_at"])} for r in rows]},
        None,
    )


def get_permit_details_tool(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    pnum = str(args.get("permit_number") or "").strip()
    row = queries.permit_by_number(conn, pnum)
    if not row:
        return {"ok": False, "error": f"Permit '{pnum}' not found"}, None
    docs = documents_by_permit(conn, [row["id"]]).get(row["id"], [])
    return (
        {
            "ok": True,
            "permit": {
                "permit_number": row["permit_number"],
                "type": row["permit_type_name"],
                "use": row["permit_use_name"],
                "applicant_name": wrap_untrusted(row["applicant_name"]),
                "applicant_email": wrap_untrusted(row["applicant_email"]),
                "applicant_phone": wrap_untrusted(row["applicant_phone"]),
                "owner_name": wrap_untrusted(row["owner_name"]),
                "property_address": wrap_untrusted(row["property_address"]),
                "parcel_id": wrap_untrusted(row["parcel_id"]),
                "project_description": wrap_untrusted(row["project_description"]),
                "estimated_value": wrap_untrusted(row["estimated_value"]),
                "status": row["status"],
                "submitted_on": _day(conn, row["submitted_at"]),
                "fee_amount": row["fee_amount"],
                "payment_status": row["payment_status"],
                "review_notes": row["review_notes"],
                "custom_data": wrap_untrusted(json.dumps(row["custom_data"] or {})),
                "planning_data": wrap_untrusted(json.dumps(row["planning_data"] or {})),
                "documents": [
                    {
                        "id": d["id"],
                        "filename": wrap_untrusted(d["filename"]),
                        "doc_type": wrap_untrusted(d["doc_category"]),
                        "content_type": d["content_type"],
                        "size_bytes": d["size_bytes"],
                        "is_superseded": d["is_superseded"],
                        "revision_round": d["revision_round"],
                    }
                    for d in docs
                ],
            },
        },
        None,
    )


def list_inspections_tool(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    pnum = str(args.get("permit_number") or "").strip()
    res_f = str(args.get("result") or "").strip().lower()
    rows = queries.search_inspections(conn, pnum, res_f, limit=20)
    return (
        {
            "ok": True,
            "inspections": [
                {"id": r["id"], "permit_number": r["permit_number"], "property_address": wrap_untrusted(r["property_address"]), "inspection_type": wrap_untrusted(r["inspection_type"]), "scheduled_date": wrap_untrusted(r["scheduled_date"]), "inspector": r["inspector"], "result": r["result"], "awaiting_confirmation": bool(r["awaiting_confirmation"]), "notes": wrap_untrusted((r["notes"] or "")[:200])}
                for r in rows
            ],
        },
        None,
    )


def push_permit_to_agenda_tool(call: ToolCall) -> ToolResult:
    conn, name, args, user = call.conn, call.name, call.args, call.user
    meetings = registry.find_offer(MeetingItems)
    if not meetings:
        return {"ok": False, "error": "The 'agendas' module is currently disabled."}, None
    pnum, ag_id = str(args["permit_number"]).strip(), int(args["agenda_id"])
    sec = str(args.get("section_name") or "New Business").strip() or "New Business"
    found = queries.permit_by_number(conn, pnum)
    if not found:
        return {"ok": False, "error": f"Permit {pnum} not found"}, None
    permit = permit_for_agenda(conn, found["id"], user)
    pnum = permit["permit_number"]
    title, description = agenda_text(permit)
    item_id = meetings.add(conn, ag_id, MeetingItem(title=title, description=description, section=sec), user)
    record_agenda_push(conn, permit, user, "Pushed to Agenda", f"Item #{item_id} on agenda #{ag_id}")
    return (
        {"ok": True, "item_id": item_id, "agenda_id": ag_id, "permit_number": pnum},
        {"tool": name, "summary": f"Pushed {pnum} onto agenda #{ag_id}", "route": f"/app/agendas/{ag_id}"},
    )


def list_parcels_tool(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    lim = max(1, min(int(args.get("limit") or 15), 30))
    q = str(args.get("search") or "").strip()
    rows = queries.search_parcels(conn, q, limit=lim)
    return (
        {"ok": True, "parcels": [{"id": r["id"], "parcel_id": wrap_untrusted(r["parcel_id"]), "address": wrap_untrusted(r["address"]), "owner_name": wrap_untrusted(r["owner_name"]), "zoning_district": r["zoning_district"]} for r in rows]},
        None,
    )


def find_permit(pnum: str) -> Row | None:
    with pool.connection() as conn:
        return queries.permit_by_number(conn, pnum)


def _refuse_draft(permit: Row) -> None:
    if permit["status"] == "draft":
        raise HTTPException(status_code=409, detail=f"{permit['permit_number']} is a draft that the applicant has not submitted yet")


def check_submitted(args: dict, _planned: list[dict]) -> dict:
    """Refuse a change to a draft before anybody is asked to confirm it."""
    if permit := find_permit(text_arg(args, "permit_number")):
        _refuse_draft(permit)
    return args


def check_status_change(args: dict, planned: list[dict]) -> dict:
    """Also refuse to revoke or reinstate: staff do both on the permit page, where they write why."""
    check_submitted(args, planned)
    permit = find_permit(text_arg(args, "permit_number"))
    if text_arg(args, "status").lower() == "revoked" or (permit and permit["status"] == "revoked"):
        raise HTTPException(
            status_code=409,
            detail="A permit is revoked or reinstated on its page, with a written reason. The assistant cannot do either.",
        )
    return args


def update_permit_status_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    pnum = str(args.get("permit_number") or "").strip()
    permit = find_permit(pnum)
    if not permit:
        return {"ok": False, "error": f"Permit '{pnum}' not found"}, None
    _refuse_draft(permit)
    # Overrides stay a staff decision on the permit page, so none are offered here.
    changed = edit_permit(
        permit["id"],
        PermitPatchIn(status=str(args.get("status") or "").strip().lower(), review_notes=str(args.get("notes") or "").strip() or None),
        user,
    )
    return (
        {"ok": True, "permit_id": changed["id"], "permit_number": changed["permit_number"], "status": changed["status"]},
        {"summary": f"Updated {changed['permit_number']} status to {changed['status'].replace('_', ' ')}", "route": "/app/permits-review"},
    )


def add_permit_fee_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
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
    permit = find_permit(pnum)
    if not permit:
        return {"ok": False, "error": f"Permit {pnum} not found"}, None
    record_fee_entry(
        permit["id"],
        FeeEntryIn(
            entry_type=etype,
            description=str(args["description"]),
            amount_dollars=amount,
            notes=str(args.get("notes") or ""),
        ),
        user,
    )
    return (
        {"ok": True, "permit_id": permit["id"], "permit_number": permit["permit_number"], "amount_cents": int(round(amount * 100))},
        {"summary": f"Added ${amount:,.2f} {etype} to {permit['permit_number']}", "route": "/app/permits-review"},
    )


def find_permit_choice(args: dict) -> tuple[Row, Row]:
    """The active permit type and use named in the arguments. A near match is never guessed."""
    type_name, use_name = text_arg(args, "permit_type_name"), text_arg(args, "permit_use_name")
    with pool.connection() as conn:
        types = conn.execute("SELECT id, name FROM permit_types WHERE is_active = TRUE ORDER BY sort_order, id").fetchall()
        ptype = next((t for t in types if t["name"].strip().lower() == type_name.lower()), None)
        if not ptype:
            raise HTTPException(
                status_code=400,
                detail=f"Permit type '{type_name}' not found. Available types: {', '.join(t['name'] for t in types) or 'none'}",
            )
        refuse_if_sold_by_module(conn, ptype["id"])
        uses = conn.execute(
            "SELECT id, name FROM permit_uses WHERE permit_type_id = %s AND is_active = TRUE ORDER BY sort_order, id",
            (ptype["id"],),
        ).fetchall()
    puse = next((u for u in uses if u["name"].strip().lower() == use_name.lower()), None)
    if not puse and not use_name and len(uses) == 1:
        puse = uses[0]
    if not puse:
        problem = f"Permit use '{use_name}' not found" if use_name else "A permit use is required"
        raise HTTPException(
            status_code=400,
            detail=f"{problem}. Available uses for {ptype['name']}: {', '.join(u['name'] for u in uses) or 'none'}",
        )
    return ptype, puse


def create_permit_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    ptype, puse = find_permit_choice(args)
    # The assistant cannot accept the application terms for anyone, so without them this is a draft.
    accepted = args.get("accepted_terms") is True
    permit = apply_for_permit(
        PermitCreateIn(
            permit_type_id=ptype["id"],
            permit_use_id=puse["id"],
            applicant_name=text_arg(args, "applicant_name"),
            applicant_email=text_arg(args, "applicant_email"),
            applicant_phone=text_arg(args, "applicant_phone"),
            property_address=text_arg(args, "property_address"),
            project_description=text_arg(args, "description"),
            accepted_terms=accepted,
            save_as_draft=not accepted,
        ),
        user,
    )
    number = permit["permit_number"]
    summary = (
        f"Submitted {ptype['name']} ({number})"
        if accepted
        else f"Saved draft {ptype['name']} ({number}). Open it in My Permits to accept the terms and submit it"
    )
    return (
        {
            "ok": True,
            "permit_id": permit["id"],
            "permit_number": number,
            "permit_type": ptype["name"],
            "permit_use": puse["name"],
            "status": permit["status"],
        },
        {"summary": summary, "route": "/app/permits-review" if accepted else "/app/my-permits"},
    )


def schedule_inspection_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    pnum = text_arg(args, "permit_number")
    permit = find_permit(pnum)
    if not permit:
        return {"ok": False, "error": f"Permit '{pnum}' not found"}, None
    itype, when = text_arg(args, "inspection_type", "Site Inspection"), date_arg(args, "scheduled_date")
    updated = schedule_inspection(
        permit["id"],
        InspectionIn(
            inspection_type=itype,
            scheduled_date=when,
            inspector=text_arg(args, "inspector"),
            notes=text_arg(args, "notes"),
        ),
        user,
    )
    inspection_id = max((i["id"] for i in updated.get("inspections") or []), default=None)
    return (
        {"ok": True, "inspection_id": inspection_id, "permit_number": permit["permit_number"], "inspection_type": itype, "scheduled_date": when},
        {"summary": f"Scheduled {itype} on {permit['permit_number']}" + (f" for {when}" if when else ""), "route": "/app/field-inspector"},
    )


def update_inspection_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    insp_id = int(args["inspection_id"])
    fields = sent_args(args, "inspector", "notes")
    if text_arg(args, "result"):
        result = text_arg(args, "result").lower()
        fields["result"] = INSPECTION_RESULT_ALIASES.get(result, result)
        if fields["result"] not in INSPECTION_RESULTS:
            return {"ok": False, "error": f"Invalid inspection result '{result}'. Must be one of: {', '.join(INSPECTION_RESULTS)}"}, None
    if text_arg(args, "scheduled_date"):
        fields["scheduled_date"] = date_arg(args, "scheduled_date")
    if not fields:
        return {"ok": False, "error": "No fields provided"}, None
    with pool.connection() as conn:
        found = conn.execute(
            "SELECT permit_id, inspection_type, result FROM permit_inspections WHERE id = %s", (insp_id,)
        ).fetchone()
    if not found:
        return {"ok": False, "error": f"Inspection #{insp_id} not found"}, None
    edit_inspection(found["permit_id"], insp_id, InspectionPatch.model_validate(fields), user)
    result = fields.get("result", found["result"])
    return (
        {"ok": True, "inspection_id": insp_id, "inspection_type": found["inspection_type"], "result": result},
        {"summary": f"Updated inspection #{insp_id} ({found['inspection_type']}: {result})", "route": "/app/field-inspector"},
    )


def send_permit_message_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    pnum = text_arg(args, "permit_number")
    permit = find_permit(pnum)
    if not permit:
        return {"ok": False, "error": f"Permit {pnum} not found"}, None
    internal = bool(args.get("is_internal"))
    posted = add_permit_message(permit["id"], PermitMessageIn(body=text_arg(args, "body"), is_internal=internal), user)
    unsent = posted.get("message_emailed") is False
    return (
        {
            "ok": True, "permit_id": permit["id"], "permit_number": permit["permit_number"], "is_internal": internal,
            **({"note": "It was not emailed to the applicant: there is no address to use, or email is off."} if unsent else {}),
        },
        {"summary": f"Posted {'internal note' if internal else 'message'} on permit {permit['permit_number']}"
         + (". It was not emailed to the applicant" if unsent else ""), "route": "/app/permits-review"},
    )


def create_parcel_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    parcel_id, address = text_arg(args, "parcel_id"), text_arg(args, "address")
    with pool.connection() as conn:
        if conn.execute("SELECT 1 FROM permit_parcels WHERE parcel_id = %s", (parcel_id,)).fetchone():
            return {"ok": False, "error": f"Parcel {parcel_id} already exists. Change it in the parcel registry instead."}, None
    row = save_parcel(
        ParcelIn(
            parcel_id=parcel_id,
            address=address,
            owner_name=text_arg(args, "owner_name"),
            zoning_district=text_arg(args, "zoning_district"),
            notes=text_arg(args, "notes"),
        ),
        user,
    )
    return (
        {"ok": True, "id": row["id"], "parcel_id": row["parcel_id"], "address": row["address"]},
        {"summary": f"Added parcel {row['parcel_id']} ({row['address']})", "route": "/app/permits-review"},
    )


def name_permit_choice(args: dict, _planned: list[dict]) -> dict:
    """The arguments with the exact names of the permit type and use."""
    ptype, puse = find_permit_choice(args)
    return {**args, "permit_type_name": ptype["name"], "permit_use_name": puse["name"]}
