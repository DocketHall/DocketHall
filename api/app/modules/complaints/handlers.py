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

"""What the assistant's tools for this module do. ``complaints_tools.py`` says who may use each."""
from __future__ import annotations

import re

from ...values.dates import day_text
from ...auth.roles import has_permission
from .casework import edit_complaint
from .filing import create_complaint_row
from .listings import case_open_to, cases_open_to
from .models import ComplaintCreateIn, ComplaintPatchIn
from .public import (
    WorkOrderIn,
    WorkOrderPatch,
    add_work_order,
    edit_work_order,
)
from .work_orders import find_orders
from ...registry.tool_call import ToolCall, ToolResult
from ...registry.tool_helpers import id_by_number, sent_args, text_arg
from ...text.untrusted_text import wrap_untrusted
from ...text.words import in_sentence


def anonymous_without_a_name(args: dict) -> dict:
    """A complaint with no name on it is anonymous, unless it was said either way."""
    if args.get("is_anonymous") is None:
        args["is_anonymous"] = not str(args.get("complainant_name") or "").strip()
    return args


def list_complaints_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    q = str(args.get("query") or "").strip()
    st_f = str(args.get("status") or "").strip().lower()
    rows = cases_open_to(conn, user, q, st_f, limit=12)
    return (
        {
            "ok": True,
            "complaints": [
                {
                    "complaint_number": r["complaint_number"],
                    "property_address": wrap_untrusted(r["subject_property_address"]),
                    "ordinance_section": wrap_untrusted(r["ordinance_section"]),
                    "description": wrap_untrusted((r["conduct_description"] or "")[:300]),
                    "status": r["status"],
                    "enforcement_stage": r["enforcement_stage"],
                    "date_observed": day_text(r["date_observed"]),
                }
                for r in rows
            ],
        },
        None,
    )


def get_complaint_details_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    cnum = str(args.get("complaint_number") or "").strip()
    candidates = [cnum]
    m_cmp = re.match(r"^(CMP-\d{4}-)(\d+)$", cnum, re.IGNORECASE)
    if m_cmp:
        candidates.append(f"{m_cmp.group(1)}{int(m_cmp.group(2)):04d}")
    case = next((found for number in candidates if (found := case_open_to(conn, user, number))), None)
    if not case:
        return {"ok": False, "error": f"Complaint '{cnum}' not found"}, None
    may_name = case["can_view_private"] and not case["is_anonymous"]
    return (
        {
            "ok": True,
            "complaint": {
                "complaint_number": case["complaint_number"],
                "intake_channel": case["intake_channel"],
                "is_anonymous": case["is_anonymous"],
                "complainant_name": wrap_untrusted(case["complainant_name"]) if may_name else "[Redacted]",
                "subject_property_address": wrap_untrusted(case["subject_property_address"]),
                "subject_person_name": wrap_untrusted(case["subject_person_name"]),
                "ordinance_section": wrap_untrusted(case["ordinance_section"]),
                "conduct_description": wrap_untrusted(case["conduct_description"]),
                "date_observed": case["date_observed"],
                "status": case["status"],
                "assigned_to": case["assigned_to"],
                "investigation_report": case["investigation_report"],
                "enforcement_stage": case["enforcement_stage"],
                "nov_required_action": case["nov_required_action"],
                "nov_compliance_deadline": case["nov_compliance_deadline"],
                "final_resolution": case["final_resolution"],
                "documents": [
                    {"filename": wrap_untrusted(d["filename"]), "category": wrap_untrusted(d["doc_category"]), "title": wrap_untrusted(d["title"]), "content_type": d["content_type"], "size_bytes": d["size_bytes"]}
                    for d in case["documents"]
                ],
            },
        },
        None,
    )


def list_work_orders_tool(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    q = str(args.get("query") or "").strip()
    st_f = str(args.get("status") or "").strip().lower()
    rows = find_orders(conn, st_f, 15, text=q)
    return (
        {
            "ok": True,
            "work_orders": [
                {"work_order_number": r["work_order_number"], "category": wrap_untrusted(r["category"]), "location": wrap_untrusted(r["location"]), "description": wrap_untrusted((r["description"] or "")[:250]), "priority": r["priority"], "status": r["status"], "assigned_crew": r["assigned_crew"]}
                for r in rows
            ],
        },
        None,
    )


def create_complaint_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    name, address = text_arg(args, "complainant_name"), text_arg(args, "property_address")
    anonymous = args.get("is_anonymous")
    is_staff = has_permission(user, "complaints.manage")
    row = create_complaint_row(
        ComplaintCreateIn(
            intake_channel="oral" if is_staff else "written",
            is_anonymous=(not name) if anonymous is None else bool(anonymous),
            complainant_name=name,
            subject_property_address=address,
            ordinance_section=text_arg(args, "ordinance_section"),
            conduct_description=text_arg(args, "description"),
        ),
        user,
        allow_staff_channel=is_staff,
    )
    return (
        {"ok": True, "complaint_id": row["id"], "complaint_number": row["complaint_number"], "property_address": address},
        {"summary": f"Logged complaint {row['complaint_number']}" + (f" ({address})" if address else ""), "route": "/app/complaints-manage"},
    )


def update_complaint_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    fields = sent_args(args, "status", "enforcement_stage", "assigned_to", "investigation_report", "final_resolution")
    if not fields:
        return {"ok": False, "error": "No fields provided to update"}, None
    if "status" in fields:
        fields["status"] = fields["status"].lower()
    complaint_id = id_by_number("complaints", "complaint_number", text_arg(args, "complaint_number"), "Complaint")
    row = edit_complaint(complaint_id, ComplaintPatchIn.model_validate(fields), user)
    return (
        {"ok": True, "complaint_id": complaint_id, "complaint_number": row["complaint_number"], "status": row["status"]},
        {"summary": f"Updated complaint {row['complaint_number']} ({in_sentence('complaint_status', row['status'])})", "route": "/app/complaints-manage"},
    )


def create_work_order_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    row = add_work_order(
        WorkOrderIn(
            category=text_arg(args, "category", "Pothole / Street"),
            location=text_arg(args, "location"),
            description=text_arg(args, "description"),
            priority=_work_order_priority(args) or "normal",
        ),
        user,
    )
    return (
        {"ok": True, "work_order_id": row["id"], "work_order_number": row["work_order_number"], "location": row["location"]},
        {"summary": f"Created work order {row['work_order_number']} ({row['location']})", "route": "/app/complaints-manage/work_orders"},
    )


def _work_order_priority(args: dict) -> str:
    priority = text_arg(args, "priority").lower()
    return "emergency" if priority == "urgent" else priority


def update_work_order_tool(args: dict, user: dict) -> tuple[dict, dict | None]:
    fields = sent_args(args, "status", "assigned_crew", "completion_notes")
    if _work_order_priority(args):
        fields["priority"] = _work_order_priority(args)
    if not fields:
        return {"ok": False, "error": "No fields provided to update"}, None
    wo_id = id_by_number("public_works_orders", "work_order_number", text_arg(args, "work_order_number"), "Work order")
    row = edit_work_order(wo_id, WorkOrderPatch.model_validate(fields), user)
    return (
        {"ok": True, "work_order_id": row["id"], "work_order_number": row["work_order_number"], "status": row["status"]},
        {"summary": f"Updated work order {row['work_order_number']} ({in_sentence('work_order_status', row['status'])})", "route": "/app/complaints-manage/work_orders"},
    )
