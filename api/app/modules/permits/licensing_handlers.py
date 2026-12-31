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


"""What the assistant's tools for contractors and compliance programs do. ``licensing_tools.py`` says who may use each."""
from __future__ import annotations

from ...registry.tool_call import ToolCall, ToolResult
from ...registry.tool_helpers import (
    INSPECTION_RESULT_ALIASES,
    date_arg,
    extract_search_terms,
    id_by_number,
    sent_args,
    text_arg,
)
from ...text.untrusted_text import wrap_untrusted
from ...text.words import in_sentence
from .compliance.programs import add_compliance_program, save_compliance_inspection
from .contractors.changes import add_contractor, edit_contractor
from .models import ComplianceProgramIn, ComplianceRecordInspectionIn, ContractorIn, ContractorPatch
from .queries import search_compliance_programs, search_contractors


def list_contractor_licenses_tool(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    q = str(args.get("query") or "").strip()
    st_f = str(args.get("status") or "").strip().lower()
    rows = search_contractors(conn, q, st_f, limit=20)
    return (
        {
            "ok": True,
            "contractors": [
                {"license_number": wrap_untrusted(r["license_number"]), "business_name": wrap_untrusted(r["business_name"]), "license_type": wrap_untrusted(r["license_type"]), "contact_name": wrap_untrusted(r["contact_name"]), "email": wrap_untrusted(r["email"]), "phone": wrap_untrusted(r["phone"]), "expires_at": r["license_expires_at"].isoformat() if r["license_expires_at"] else None, "status": r["status"]}
                for r in rows
            ],
        },
        None,
    )


def list_compliance_programs_tool(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    q = str(args.get("query") or "").strip()
    ptype = str(args.get("program_type") or "").strip()
    st_f = str(args.get("status") or "").strip().lower()
    rows = search_compliance_programs(conn, extract_search_terms(q), ptype, st_f, limit=20)
    return (
        {
            "ok": True,
            "compliance_programs": [
                {
                    "id": r["id"],
                    "program_type": r["program_type"],
                    "property_address": wrap_untrusted(r["property_address"]),
                    "parcel_id": wrap_untrusted(r["parcel_id"]),
                    "unit_count": r["unit_count"],
                    "owner_name": wrap_untrusted(r["owner_name"]),
                    "local_agent_name": wrap_untrusted(r["local_agent_name"]),
                    "cycle_months": r["cycle_months"],
                    "last_inspected_date": r["last_inspected_date"].isoformat() if r["last_inspected_date"] else None,
                    "next_inspection_date": r["next_inspection_date"].isoformat() if r["next_inspection_date"] else None,
                    "last_result": r["last_result"],
                    "inspector": r["inspector"],
                    "certificate_number": r["certificate_number"],
                    "status": r["status"],
                    "notes": wrap_untrusted((r["notes"] or "")[:300]),
                }
                for r in rows
            ],
        },
        None,
    )


def add_contractor_license_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    row = add_contractor(
        ContractorIn(
            license_number=text_arg(args, "license_number"),
            business_name=text_arg(args, "business_name"),
            license_type=text_arg(args, "license_type", "General Contractor"),
            email=text_arg(args, "email"),
            phone=text_arg(args, "phone"),
            insurance_expires_at=date_arg(args, "insurance_expires_at"),
        ),
        user,
    )
    return (
        {"ok": True, "contractor_id": row["id"], "business_name": row["business_name"], "license_number": row["license_number"]},
        {"summary": f"Added contractor: {row['business_name']} ({row['license_number']})", "route": "/app/contractors"},
    )


def update_contractor_license_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    fields = sent_args(args, "status", "email", "phone", "license_type")
    if not fields:
        return {"ok": False, "error": "No fields provided"}, None
    if "status" in fields:
        fields["status"] = fields["status"].lower()
    contractor_id = args.get("contractor_id")
    if contractor_id is None:
        contractor_id = id_by_number("contractor_licenses", "license_number", text_arg(args, "license_number"), "Contractor license")
    row = edit_contractor(int(contractor_id), ContractorPatch(**fields), user)
    return (
        {"ok": True, "contractor_id": row["id"], "business_name": row["business_name"], "license_number": row["license_number"], "status": row["status"]},
        {"summary": f"Updated contractor {row['business_name']} ({in_sentence('contractor_status', row['status'])})", "route": "/app/contractors"},
    )


def create_compliance_program_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    row = add_compliance_program(
        ComplianceProgramIn(
            program_type=text_arg(args, "program_type"),
            property_address=text_arg(args, "property_address"),
            owner_name=text_arg(args, "owner_name"),
            cycle_months=int(args.get("cycle_months") or 12),
            next_inspection_date=date_arg(args, "next_inspection_date"),
            notes=text_arg(args, "notes"),
        ),
        user,
    )
    return (
        {"ok": True, "program_id": row["id"], "program_type": row["program_type"], "property_address": row["property_address"]},
        {"summary": f"Created {row['program_type']} compliance program at {row['property_address']}", "route": "/app/compliance-programs"},
    )


def record_compliance_inspection_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    result = text_arg(args, "result").lower()
    result = INSPECTION_RESULT_ALIASES.get(result, result)
    row = save_compliance_inspection(
        int(args["program_id"]),
        ComplianceRecordInspectionIn(result=result, inspector=text_arg(args, "inspector"), notes=text_arg(args, "notes")),
        user,
    )
    return (
        {"ok": True, "program_id": row["id"], "result": result, "status": row["status"], "next_inspection_date": row["next_inspection_date"]},
        {"summary": f"Recorded {in_sentence('compliance_result', result)} on {row['program_type']} ({row['property_address']})", "route": "/app/compliance-programs"},
    )
