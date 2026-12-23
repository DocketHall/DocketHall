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

"""Assistant tools for permits, inspections, contractors, parcels and compliance."""
from __future__ import annotations

import json
import logging
from psycopg import sql

from ..rows import Row, returned_row
from ..registry import is_feature_enabled
from .tool_helpers import extract_document_text, extract_search_terms, read_storage_object_limited, require_screen_limits
from ..untrusted_text import wrap_untrusted
from ..tool_call import ToolCall, ToolHandler, ToolResult
from .. import db, registry, storage
from ..auth import roles as auth_roles
from ..agendas import helpers
from ..agendas import queries as agenda_queries
from ..agendas.models import ItemIn
from .agenda_tools import check_agenda_mutable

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
            "filename": fname_doc,
            "doc_type": dcat,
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
        prow = conn.execute(
            "SELECT id, permit_number FROM permits WHERE UPPER(permit_number) = UPPER(%s)",
            (pnum,),
        ).fetchone()
        if not prow:
            return ({"ok": False, "error": f"Permit '{pnum}' not found"}, None)
        permit_id, canonical_pnum = prow["id"], prow["permit_number"]
        if doc_id is not None:
            doc_rows = conn.execute(
                "SELECT id, filename, doc_category, content_type, object_key, is_superseded "
                "FROM permit_documents WHERE permit_id = %s AND id = %s",
                (permit_id, int(doc_id)),
            ).fetchall()
        else:
            doc_rows = conn.execute(
                "SELECT id, filename, doc_category, content_type, object_key, is_superseded "
                "FROM permit_documents WHERE permit_id = %s AND COALESCE(is_superseded, FALSE) = FALSE "
                "ORDER BY id ASC LIMIT 8",
                (permit_id,),
            ).fetchall()
    if not doc_rows:
        return ({"ok": True, "permit_number": canonical_pnum, "documents": []}, None)
    return _extract_permit_docs_from_storage(canonical_pnum, doc_rows)


def _list_permits(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    q = str(args.get("query") or "").strip()
    st_f = str(args.get("status") or "").strip().lower()
    like = f"%{q}%"
    rows = conn.execute(
        "SELECT permit_number, permit_type_name, permit_use_name, property_address, status, fee_amount "
        "FROM permits WHERE (%s = '' OR property_address ILIKE %s OR permit_number ILIKE %s OR permit_type_name ILIKE %s) "
        "AND (%s = '' OR status = %s) ORDER BY id DESC LIMIT 12",
        (q, like, like, like, st_f, st_f),
    ).fetchall()
    return (
        {"ok": True, "permits": [{"permit_number": r["permit_number"], "type": r["permit_type_name"], "use": r["permit_use_name"], "address": wrap_untrusted(r["property_address"]), "status": r["status"], "fee": r["fee_amount"]} for r in rows]},
        None,
    )


def _get_permit_details(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    pnum = str(args.get("permit_number") or "").strip()
    row = conn.execute(
        "SELECT id, permit_number, permit_type_name, permit_use_name, applicant_name, applicant_email, "
        "applicant_phone, owner_name, property_address, parcel_id, project_description, estimated_value, "
        "status, fee_amount, payment_status, review_notes, custom_data, planning_data "
        "FROM permits WHERE UPPER(permit_number) = UPPER(%s)",
        (pnum,),
    ).fetchone()
    if not row:
        return {"ok": False, "error": f"Permit '{pnum}' not found"}, None
    docs = conn.execute(
        "SELECT id, filename, doc_category, content_type, size_bytes, is_superseded, revision_round "
        "FROM permit_documents WHERE permit_id = %s ORDER BY id ASC",
        (row["id"],),
    ).fetchall()
    return (
        {
            "ok": True,
            "permit": {
                "permit_number": row["permit_number"],
                "type": row["permit_type_name"],
                "use": row["permit_use_name"],
                "applicant_name": wrap_untrusted(row["applicant_name"]),
                "applicant_email": row["applicant_email"],
                "applicant_phone": wrap_untrusted(row["applicant_phone"]),
                "owner_name": wrap_untrusted(row["owner_name"]),
                "property_address": wrap_untrusted(row["property_address"]),
                "parcel_id": wrap_untrusted(row["parcel_id"]),
                "project_description": wrap_untrusted(row["project_description"]),
                "estimated_value": wrap_untrusted(row["estimated_value"]),
                "status": row["status"],
                "fee_amount": row["fee_amount"],
                "payment_status": row["payment_status"],
                "review_notes": row["review_notes"],
                "custom_data": wrap_untrusted(json.dumps(row["custom_data"] or {})),
                "planning_data": wrap_untrusted(json.dumps(row["planning_data"] or {})),
                "documents": [
                    {
                        "id": d["id"],
                        "filename": wrap_untrusted(d["filename"]),
                        "doc_type": d["doc_category"],
                        "content_type": d["content_type"],
                        "size_bytes": d["size_bytes"],
                        "is_superseded": bool(d["is_superseded"]),
                        "revision_round": d["revision_round"] if d["revision_round"] is not None else 1,
                    }
                    for d in docs
                ],
            },
        },
        None,
    )


def _list_inspections(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    pnum = str(args.get("permit_number") or "").strip()
    res_f = str(args.get("result") or "").strip().lower()
    rows = conn.execute(
        "SELECT p.permit_number, p.property_address, i.inspection_type, i.scheduled_date, i.inspector, i.result, i.notes, i.id "
        "FROM permit_inspections i JOIN permits p ON p.id = i.permit_id "
        "WHERE (%s = '' OR UPPER(p.permit_number) = UPPER(%s)) "
        "AND (%s = '' OR LOWER(i.result) = %s) ORDER BY i.id DESC LIMIT 20",
        (pnum, pnum, res_f, res_f),
    ).fetchall()
    return (
        {
            "ok": True,
            "inspections": [
                {"id": r["id"], "permit_number": r["permit_number"], "property_address": wrap_untrusted(r["property_address"]), "inspection_type": wrap_untrusted(r["inspection_type"]), "scheduled_date": r["scheduled_date"], "inspector": r["inspector"], "result": r["result"], "notes": wrap_untrusted((r["notes"] or "")[:200])}
                for r in rows
            ],
        },
        None,
    )


def _list_contractor_licenses(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    q = str(args.get("query") or "").strip()
    st_f = str(args.get("status") or "").strip().lower()
    like = f"%{q}%"
    rows = conn.execute(
        "SELECT license_number, business_name, license_type, contact_name, email, phone, license_expires_at, status "
        "FROM contractor_licenses "
        "WHERE (%s = '' OR business_name ILIKE %s OR license_number ILIKE %s OR license_type ILIKE %s) "
        "AND (%s = '' OR LOWER(status) = %s) ORDER BY id DESC LIMIT 20",
        (q, like, like, like, st_f, st_f),
    ).fetchall()
    return (
        {
            "ok": True,
            "contractors": [
                {"license_number": r["license_number"], "business_name": wrap_untrusted(r["business_name"]), "license_type": wrap_untrusted(r["license_type"]), "contact_name": wrap_untrusted(r["contact_name"]), "email": r["email"], "phone": wrap_untrusted(r["phone"]), "expires_at": r["license_expires_at"].isoformat() if r["license_expires_at"] else None, "status": r["status"]}
                for r in rows
            ],
        },
        None,
    )


def _list_compliance_programs(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    q = str(args.get("query") or "").strip()
    ptype = str(args.get("program_type") or "").strip()
    st_f = str(args.get("status") or "").strip().lower()
    terms = extract_search_terms(q)
    params: list = []
    where_parts: list[sql.Composable] = []
    if terms:
        term_clauses = sql.SQL(" AND ").join(
            sql.SQL("(property_address ILIKE %s OR parcel_id ILIKE %s OR owner_name ILIKE %s OR certificate_number ILIKE %s OR program_type ILIKE %s)")
            for _ in terms
        )
        where_parts.append(sql.SQL("({})").format(term_clauses))
        for t in terms:
            like = f"%{t}%"
            params.extend([like, like, like, like, like])
    if ptype:
        where_parts.append(sql.SQL("program_type ILIKE %s"))
        params.append(f"%{ptype}%")
    if st_f:
        where_parts.append(sql.SQL("LOWER(status) = %s"))
        params.append(st_f)
    where_sql = (sql.SQL("WHERE ") + sql.SQL(" AND ").join(where_parts) + sql.SQL(" ")) if where_parts else sql.SQL("")
    rows = conn.execute(
        sql.SQL(
            "SELECT id, program_type, property_address, parcel_id, unit_count, owner_name, local_agent_name, "
            "cycle_months, last_inspected_date, next_inspection_date, last_result, inspector, certificate_number, status, notes "
            "FROM recurring_compliance_programs {}ORDER BY next_inspection_date ASC NULLS LAST, id DESC LIMIT 20"
        ).format(where_sql),
        tuple(params),
    ).fetchall()
    return (
        {
            "ok": True,
            "compliance_programs": [
                {
                    "id": r["id"],
                    "program_type": r["program_type"],
                    "property_address": r["property_address"],
                    "parcel_id": r["parcel_id"],
                    "unit_count": r["unit_count"],
                    "owner_name": r["owner_name"],
                    "local_agent_name": r["local_agent_name"],
                    "cycle_months": r["cycle_months"],
                    "last_inspected_date": r["last_inspected_date"].isoformat() if r["last_inspected_date"] else None,
                    "next_inspection_date": r["next_inspection_date"].isoformat() if r["next_inspection_date"] else None,
                    "last_result": r["last_result"],
                    "inspector": r["inspector"],
                    "certificate_number": r["certificate_number"],
                    "status": r["status"],
                    "notes": (r["notes"] or "")[:300],
                }
                for r in rows
            ],
        },
        None,
    )


def _push_permit_to_agenda(call: ToolCall) -> ToolResult:
    conn, name, args, user = call.conn, call.name, call.args, call.user
    if not registry.is_module_enabled("agendas"):
        return {"ok": False, "error": "The 'agendas' module is currently disabled."}, None
    if not auth_roles.has_permission(user, "agendas.manage"):
        return {"ok": False, "error": "Insufficient permissions: agendas.manage required"}, None
    pnum, ag_id = str(args["permit_number"]).strip(), int(args["agenda_id"])
    sec = str(args.get("section_name") or "New Business").strip() or "New Business"
    p = conn.execute("SELECT id, permit_type_name, property_address, applicant_name FROM permits WHERE permit_number = %s", (pnum,)).fetchone()
    if not p:
        return {"ok": False, "error": f"Permit {pnum} not found"}, None
    err = check_agenda_mutable(conn, ag_id, user)
    if err:
        return {"ok": False, "error": err}, None
    next_pos = returned_row(conn.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id = %s", (ag_id,)))[0]
    title = f"{pnum}: {p['permit_type_name']} — {p['property_address']}"
    desc = f"Applicant: {p['applicant_name'] or 'N/A'}\nProperty: {p['property_address'] or 'N/A'}"
    values = {"section": sec, "title": title, "description": desc}
    require_screen_limits(ItemIn, **values)
    item_id = agenda_queries.insert_item(conn, {"agenda_id": ag_id, "position": next_pos, **values})
    helpers.touch_agenda(conn, ag_id)
    return (
        {"ok": True, "item_id": item_id, "agenda_id": ag_id, "permit_number": pnum},
        {"tool": name, "summary": f"Pushed {pnum} onto agenda #{ag_id}", "route": f"/app/agendas/{ag_id}"},
    )


def _list_parcels(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    lim = max(1, min(int(args.get("limit") or 15), 30))
    q = str(args.get("search") or "").strip()
    if q:
        rows = conn.execute(
            "SELECT id, parcel_id, address, owner_name, zoning_district FROM permit_parcels "
            "WHERE parcel_id ILIKE %s OR address ILIKE %s OR owner_name ILIKE %s ORDER BY id DESC LIMIT %s",
            (f"%{q}%", f"%{q}%", f"%{q}%", lim),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT id, parcel_id, address, owner_name, zoning_district FROM permit_parcels ORDER BY id DESC LIMIT %s",
            (lim,),
        ).fetchall()
    return (
        {"ok": True, "parcels": [{"id": r["id"], "parcel_id": r["parcel_id"], "address": r["address"], "owner_name": r["owner_name"], "zoning_district": r["zoning_district"]} for r in rows]},
        None,
    )


TOOLS: dict[str, ToolHandler] = {
    "list_permits": _list_permits,
    "get_permit_details": _get_permit_details,
    "list_inspections": _list_inspections,
    "list_contractor_licenses": _list_contractor_licenses,
    "list_compliance_programs": _list_compliance_programs,
    "push_permit_to_agenda": _push_permit_to_agenda,
    "list_parcels": _list_parcels,
}
