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

from ..auth.roles import has_permission
from ..complaints.helpers import ComplaintCreateIn, ComplaintPatchIn, create_complaint_row
from ..complaints.public import (
    WorkOrderIn,
    WorkOrderPatch,
    add_work_order,
    edit_work_order,
)
from ..complaints.routes import edit_complaint
from ..tool_call import ToolCall, ToolResult
from ..tool_helpers import id_by_number, sent_args, text_arg
from ..untrusted_text import wrap_untrusted


def anonymous_without_a_name(args: dict) -> dict:
    """A complaint with no name on it is anonymous, unless it was said either way."""
    if args.get("is_anonymous") is None:
        args["is_anonymous"] = not str(args.get("complainant_name") or "").strip()
    return args


def list_complaints_tool(call: ToolCall) -> ToolResult:
    conn, args, user = call.conn, call.args, call.user
    q = str(args.get("query") or "").strip()
    st_f = str(args.get("status") or "").strip().lower()
    like = f"%{q}%"
    is_mgr = has_permission(user, "complaints.manage")
    owner_clause = "" if is_mgr else "AND complainant_user_id = %s "
    c_params: list = [q, like, like, like, like, st_f, st_f]
    if not is_mgr:
        c_params.append(user["id"])
    rows = conn.execute(
        "SELECT complaint_number, subject_property_address, ordinance_section, conduct_description, status, enforcement_stage, date_observed "
        "FROM complaints WHERE (%s = '' OR complaint_number ILIKE %s OR subject_property_address ILIKE %s OR ordinance_section ILIKE %s OR conduct_description ILIKE %s) "
        f"AND (%s = '' OR LOWER(status) = %s) {owner_clause}ORDER BY id DESC LIMIT 12",
        tuple(c_params),
    ).fetchall()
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
                    "date_observed": wrap_untrusted(r["date_observed"]),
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
    row = None
    is_mgr = has_permission(user, "complaints.manage")
    owner_clause = "" if is_mgr else " AND complainant_user_id = %s"
    for cand in candidates:
        c_q_params = (cand,) if is_mgr else (cand, user["id"])
        row = conn.execute(
            "SELECT id, complaint_number, intake_channel, is_anonymous, complainant_name, "
            "subject_property_address, subject_person_name, ordinance_section, conduct_description, "
            "date_observed, status, assigned_to, investigation_report, enforcement_stage, "
            "nov_required_action, nov_compliance_deadline, final_resolution "
            f"FROM complaints WHERE UPPER(complaint_number) = UPPER(%s){owner_clause}",
            c_q_params,
        ).fetchone()
        if row:
            break
    if not row:
        return {"ok": False, "error": f"Complaint '{cnum}' not found"}, None
    can_private = has_permission(user, "complaints.view_private")
    docs = conn.execute(
        "SELECT filename, doc_category, title, content_type, size_bytes, is_confidential "
        "FROM complaint_documents WHERE complaint_id = %s ORDER BY id ASC",
        (row["id"],),
    ).fetchall()
    return (
        {
            "ok": True,
            "complaint": {
                "complaint_number": row["complaint_number"],
                "intake_channel": row["intake_channel"],
                "is_anonymous": row["is_anonymous"],
                "complainant_name": (wrap_untrusted(row["complainant_name"]) if can_private and not row["is_anonymous"] else "[Redacted]"),
                "subject_property_address": wrap_untrusted(row["subject_property_address"]),
                "subject_person_name": wrap_untrusted(row["subject_person_name"]),
                "ordinance_section": wrap_untrusted(row["ordinance_section"]),
                "conduct_description": wrap_untrusted(row["conduct_description"]),
                "date_observed": wrap_untrusted(row["date_observed"]),
                "status": row["status"],
                "assigned_to": row["assigned_to"] if is_mgr else "",
                "investigation_report": row["investigation_report"],
                "enforcement_stage": row["enforcement_stage"],
                "nov_required_action": row["nov_required_action"],
                "nov_compliance_deadline": row["nov_compliance_deadline"],
                "final_resolution": row["final_resolution"],
                "documents": [
                    {"filename": wrap_untrusted(d["filename"]), "category": d["doc_category"], "title": wrap_untrusted(d["title"]), "content_type": d["content_type"], "size_bytes": d["size_bytes"]}
                    for d in docs
                    if can_private or not d["is_confidential"]
                ],
            },
        },
        None,
    )


def list_work_orders_tool(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    q = str(args.get("query") or "").strip()
    st_f = str(args.get("status") or "").strip().lower()
    like = f"%{q}%"
    rows = conn.execute(
        "SELECT work_order_number, category, location, description, priority, status, assigned_crew "
        "FROM public_works_orders "
        "WHERE (%s = '' OR work_order_number ILIKE %s OR location ILIKE %s OR description ILIKE %s OR category ILIKE %s) "
        "AND (%s = '' OR LOWER(status) = %s) ORDER BY id DESC LIMIT 15",
        (q, like, like, like, like, st_f, st_f),
    ).fetchall()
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
        {"summary": f"Updated complaint {row['complaint_number']} ({row['status']})", "route": "/app/complaints-manage"},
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
        {"summary": f"Created work order {row['work_order_number']} ({row['location']})", "route": "/app/complaints-manage"},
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
        {"summary": f"Updated work order {row['work_order_number']} ({row['status']})", "route": "/app/complaints-manage"},
    )
