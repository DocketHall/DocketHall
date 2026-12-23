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

"""Assistant tools for complaints and work orders."""
from __future__ import annotations

import re

from ..auth.roles import has_permission
from ..untrusted_text import wrap_untrusted
from ..tool_call import ToolCall, ToolHandler, ToolResult


def _list_complaints(call: ToolCall) -> ToolResult:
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


def _get_complaint_details(call: ToolCall) -> ToolResult:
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


def _list_work_orders(call: ToolCall) -> ToolResult:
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


TOOLS: dict[str, ToolHandler] = {
    "list_complaints": _list_complaints,
    "get_complaint_details": _get_complaint_details,
    "list_work_orders": _list_work_orders,
}
