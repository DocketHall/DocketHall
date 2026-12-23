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

from ..registry import is_feature_enabled
from .tool_helpers import _extract_document_text, _extract_search_terms, _read_storage_object_limited
from ..untrusted_text import wrap_untrusted
from ..tool_call import ToolCall, ToolHandler, ToolResult
from .. import agendas, db, registry, storage
from ..auth import roles as auth_roles
from ..agendas import helpers
from .agenda_tools import _check_agenda_mutable

logger = logging.getLogger(__name__)


def _extract_permit_docs_from_storage(canonical_pnum: str, doc_rows: list[tuple]) -> tuple[dict, None]:
    bucket = agendas._bucket()
    client = storage.get_storage_client()
    extracted: list[dict] = []
    for did, fname_doc, dcat, ctype, obj_key, is_sup in doc_rows:
        try:
            obj = client.get_object(bucket, obj_key)
            try:
                data = _read_storage_object_limited(obj)
            finally:
                obj.close()
                obj.release_conn()
            text, truncated = _extract_document_text(fname_doc, ctype or "", data)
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


def read_permit_document_tool(args: dict) -> tuple[dict, None]:
    if not is_feature_enabled("ai_assistant", "permit_document_reading"):
        return ({"ok": False, "error": "Permit attachment reading is disabled in Modules -> Ask City Hall (AI)."}, None)
    pnum = str(args.get("permit_number") or "").strip()
    doc_id = args.get("document_id")
    with db.pool.connection() as conn:
        prow = conn.execute(
            "SELECT id, permit_number FROM permits WHERE UPPER(permit_number) = UPPER(%s)",
            (pnum,),
        ).fetchone()
        if not prow:
            return ({"ok": False, "error": f"Permit '{pnum}' not found"}, None)
        permit_id, canonical_pnum = prow[0], prow[1]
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
        {"ok": True, "permits": [{"permit_number": r[0], "type": r[1], "use": r[2], "address": wrap_untrusted(r[3]), "status": r[4], "fee": r[5]} for r in rows]},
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
        (row[0],),
    ).fetchall()
    return (
        {
            "ok": True,
            "permit": {
                "permit_number": row[1],
                "type": row[2],
                "use": row[3],
                "applicant_name": wrap_untrusted(row[4]),
                "applicant_email": row[5],
                "applicant_phone": wrap_untrusted(row[6]),
                "owner_name": wrap_untrusted(row[7]),
                "property_address": wrap_untrusted(row[8]),
                "parcel_id": wrap_untrusted(row[9]),
                "project_description": wrap_untrusted(row[10]),
                "estimated_value": wrap_untrusted(row[11]),
                "status": row[12],
                "fee_amount": row[13],
                "payment_status": row[14],
                "review_notes": row[15],
                "custom_data": wrap_untrusted(json.dumps(row[16] or {})),
                "planning_data": wrap_untrusted(json.dumps(row[17] or {})),
                "documents": [
                    {
                        "id": d[0],
                        "filename": wrap_untrusted(d[1]),
                        "doc_type": d[2],
                        "content_type": d[3],
                        "size_bytes": d[4],
                        "is_superseded": bool(d[5]),
                        "revision_round": d[6] if d[6] is not None else 1,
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
                {"id": r[7], "permit_number": r[0], "property_address": wrap_untrusted(r[1]), "inspection_type": wrap_untrusted(r[2]), "scheduled_date": r[3], "inspector": r[4], "result": r[5], "notes": wrap_untrusted((r[6] or "")[:200])}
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
                {"license_number": r[0], "business_name": wrap_untrusted(r[1]), "license_type": wrap_untrusted(r[2]), "contact_name": wrap_untrusted(r[3]), "email": r[4], "phone": wrap_untrusted(r[5]), "expires_at": r[6].isoformat() if r[6] else None, "status": r[7]}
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
    terms = _extract_search_terms(q)
    where_parts = []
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
                    "id": r[0],
                    "program_type": r[1],
                    "property_address": r[2],
                    "parcel_id": r[3],
                    "unit_count": r[4],
                    "owner_name": r[5],
                    "local_agent_name": r[6],
                    "cycle_months": r[7],
                    "last_inspected_date": r[8].isoformat() if r[8] else None,
                    "next_inspection_date": r[9].isoformat() if r[9] else None,
                    "last_result": r[10],
                    "inspector": r[11],
                    "certificate_number": r[12],
                    "status": r[13],
                    "notes": (r[14] or "")[:300],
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
    err = _check_agenda_mutable(conn, ag_id, user)
    if err:
        return {"ok": False, "error": err}, None
    next_pos = conn.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id = %s", (ag_id,)).fetchone()[0]
    title = f"{pnum}: {p[1]} — {p[2]}"
    desc = f"Applicant: {p[3] or 'N/A'}\nProperty: {p[2] or 'N/A'}"
    it = conn.execute(
        "INSERT INTO agenda_items (agenda_id, position, section, title, description) VALUES (%s, %s, %s, %s, %s) RETURNING id",
        (ag_id, next_pos, sec, title, desc),
    ).fetchone()
    helpers._touch_agenda(conn, ag_id)
    return (
        {"ok": True, "item_id": it[0], "agenda_id": ag_id, "permit_number": pnum},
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
        {"ok": True, "parcels": [{"id": r[0], "parcel_id": r[1], "address": r[2], "owner_name": r[3], "zoning_district": r[4]} for r in rows]},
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
