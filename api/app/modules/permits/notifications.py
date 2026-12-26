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

"""Action items about permits for the notification bell."""
from __future__ import annotations

from ...money import money_text
from ...dates import in_words
from ...notification_items import permit_label, snippet
from ...rows import Cursor
from .schema import FINISHED_PERMIT_STATUSES


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")


def resident_permit_items(cur: Cursor, uid: int, username: str, has_messages: bool) -> list[dict]:
    """The signed-in person's own permits that need them, and new messages on them."""
    items: list[dict] = []
    cur.execute(
        """
        SELECT id, permit_number, property_address, permit_type_name,
               status, payment_status, fee_amount, updated_at
        FROM permits
        WHERE applicant_user_id = %s
          AND (
            (status = 'approved' AND payment_status = 'unpaid')
            OR status = 'needs_info'
            OR (status IN ('approved', 'issued') AND updated_at > now() - interval '14 days')
          )
        ORDER BY updated_at DESC
        LIMIT 25
        """,
        (uid,),
    )
    for row in cur.fetchall():
        pid = row["id"]
        pnum = row["permit_number"]
        addr = row["property_address"]
        ptype = row["permit_type_name"]
        status = row["status"]
        pay_status = row["payment_status"]
        fee = money_text(row["fee_amount"])
        updated_at = row["updated_at"]
        label = permit_label(pnum, addr, ptype)
        ts = updated_at.isoformat() if updated_at else ""
        if status == "approved" and pay_status == "unpaid":
            fee_txt = f" ({fee})" if fee else ""
            items.append({
                "key": f"permit-pay-{pid}",
                "category": "permits",
                "badge": "Payment Due",
                "severity": "urgent",
                "title": label,
                "detail": f"Approved — fee payment{fee_txt} required to issue permit.",
                "route": f"#my-permits/{pid}",
                "created_at": ts,
            })
        elif status == "needs_info":
            items.append({
                "key": f"permit-info-{pid}",
                "category": "permits",
                "badge": "Info Needed",
                "severity": "urgent",
                "title": label,
                "detail": "Staff requested additional information or revisions.",
                "route": f"#my-permits/{pid}",
                "created_at": ts,
            })
        elif status in ("approved", "issued"):
            items.append({
                "key": f"permit-status-{pid}-{status}",
                "category": "permits",
                "badge": "Issued" if status == "issued" else "Approved",
                "severity": "action",
                "title": label,
                "detail": f"Your permit has been {status}.",
                "route": f"#my-permits/{pid}",
                "created_at": ts,
            })

    if has_messages:
        cur.execute(
            """
            SELECT * FROM (
            SELECT DISTINCT ON (pm.permit_id)
                   pm.id, pm.permit_id, p.permit_number, p.property_address,
                   p.permit_type_name, pm.sender_username, pm.body, pm.created_at
            FROM permit_messages pm
            JOIN permits p ON p.id = pm.permit_id
            WHERE p.applicant_user_id = %s
              AND pm.is_internal = FALSE
              AND LOWER(pm.sender_username) <> LOWER(%s)
              AND pm.created_at > now() - interval '14 days'
            ORDER BY pm.permit_id, pm.id DESC
            ) latest
            ORDER BY latest.id DESC
            LIMIT 20
            """,
            (uid, username),
        )
        for row in cur.fetchall():
            mid = row["id"]
            pid = row["permit_id"]
            pnum = row["permit_number"]
            addr = row["property_address"]
            ptype = row["permit_type_name"]
            sender = row["sender_username"]
            body = row["body"]
            created_at = row["created_at"]
            items.append({
                "key": f"permit-res-msg-{mid}",
                "category": "permits",
                "badge": "New Message",
                "severity": "action",
                "title": permit_label(pnum, addr, ptype),
                "detail": f"From @{sender}: {snippet(body)}",
                "route": f"#my-permits/{pid}",
                "created_at": created_at.isoformat() if created_at else "",
            })
    return items


def routed_step_items(cur: Cursor, username: str, user_title: str) -> list[dict]:
    """Review steps assigned to this person, or unassigned in their department."""
    items: list[dict] = []
    clean_title = user_title.strip()
    title_pattern = f"%{_escape_like(clean_title)}%" if clean_title else ""
    cur.execute(
        """
        SELECT ws.id, ws.permit_id, p.permit_number, p.property_address,
               p.permit_type_name, ws.step_name, ws.department, ws.status, ws.created_at
        FROM permit_workflow_steps ws
        JOIN permits p ON p.id = ws.permit_id
        WHERE ws.status IN ('pending', 'in_progress')
          AND p.status <> ALL(%s)
          AND (
            LOWER(ws.assigned_to) = LOWER(%s)
            OR (
              %s <> ''
              AND ws.assigned_to = ''
              AND (ws.department ILIKE %s ESCAPE '\\' OR ws.step_name ILIKE %s ESCAPE '\\')
            )
          )
        ORDER BY ws.created_at DESC
        LIMIT 25
        """,
        (list(FINISHED_PERMIT_STATUSES), username, title_pattern, title_pattern, title_pattern),
    )
    for row in cur.fetchall():
        sid = row["id"]
        pid = row["permit_id"]
        pnum = row["permit_number"]
        addr = row["property_address"]
        ptype = row["permit_type_name"]
        step_name = row["step_name"]
        dept = row["department"]
        st = row["status"]
        created_at = row["created_at"]
        dept_info = f" ({dept})" if dept else ""
        items.append({
            "key": f"permit-step-{sid}",
            "category": "permits",
            "badge": "Routed to You",
            "severity": "urgent" if st == "pending" else "action",
            "title": permit_label(pnum, addr, ptype),
            "detail": f"{step_name}{dept_info} — awaiting your review.",
            "route": f"#permits-review/{pid}",
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items


def submitted_permit_items(cur: Cursor) -> list[dict]:
    """New applications waiting for intake."""
    items: list[dict] = []
    cur.execute(
        """
        SELECT id, permit_number, property_address, permit_type_name,
               applicant_name, created_at
        FROM permits
        WHERE status = 'submitted'
        ORDER BY created_at DESC
        LIMIT 20
        """
    )
    for row in cur.fetchall():
        pid = row["id"]
        pnum = row["permit_number"]
        addr = row["property_address"]
        ptype = row["permit_type_name"]
        app_name = row["applicant_name"]
        created_at = row["created_at"]
        who = (app_name or "").strip() or "applicant"
        items.append({
            "key": f"permit-submitted-{pid}",
            "category": "permits",
            "badge": "New Permit",
            "severity": "action",
            "title": permit_label(pnum, addr, ptype),
            "detail": f"Submitted by {who} — ready for intake.",
            "route": f"#permits-review/{pid}",
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items


def unassigned_inspection_items(cur: Cursor) -> list[dict]:
    """Inspections that wait for staff to confirm them, or that nobody has been given."""
    cur.execute(
        """
        SELECT i.id, i.permit_id, i.inspection_type, i.scheduled_date, i.created_at, i.awaiting_confirmation,
               p.permit_number, p.property_address, p.permit_type_name
        FROM permit_inspections i
        JOIN permits p ON p.id = i.permit_id
        WHERE i.result = 'scheduled' AND (i.awaiting_confirmation OR i.inspector = '')
        ORDER BY (i.scheduled_date = ''), i.scheduled_date, i.id
        LIMIT 20
        """
    )
    items: list[dict] = []
    for row in cur.fetchall():
        when = f" for {in_words(row['scheduled_date'])}" if row["scheduled_date"] else ""
        waiting = "not confirmed yet" if row["awaiting_confirmation"] else "no inspector yet"
        items.append({
            "key": f"permit-inspection-{row['id']}",
            "category": "permits",
            "badge": "Inspection Request" if row["awaiting_confirmation"] else "Inspection",
            "severity": "action",
            "title": permit_label(row["permit_number"], row["property_address"], row["permit_type_name"]),
            "detail": f"{row['inspection_type']}{when} — {waiting}.",
            "route": f"#permits-review/{row['permit_id']}",
            "created_at": row["created_at"].isoformat() if row["created_at"] else "",
        })
    return items


def as_built_items(cur: Cursor) -> list[dict]:
    """As-built drawings waiting for sign-off."""
    items: list[dict] = []
    cur.execute(
        """
        SELECT id, permit_number, property_address, permit_type_name, updated_at
        FROM permits
        WHERE as_built_status = 'under_review'
        ORDER BY updated_at DESC
        LIMIT 20
        """
    )
    for row in cur.fetchall():
        pid = row["id"]
        pnum = row["permit_number"]
        addr = row["property_address"]
        ptype = row["permit_type_name"]
        updated_at = row["updated_at"]
        items.append({
            "key": f"permit-as-built-{pid}",
            "category": "permits",
            "badge": "As-Built Review",
            "severity": "urgent",
            "title": permit_label(pnum, addr, ptype),
            "detail": "As-Built drawing submitted — awaiting sign-off before closing.",
            "route": f"#permits-review/{pid}",
            "created_at": updated_at.isoformat() if updated_at else "",
        })
    return items


def permit_feedback_items(cur: Cursor, username: str) -> list[dict]:
    """Recent messages from others on any permit."""
    items: list[dict] = []
    cur.execute(
        """
        SELECT * FROM (
        SELECT DISTINCT ON (pm.permit_id)
               pm.id, pm.permit_id, p.permit_number, p.property_address,
               p.permit_type_name, pm.sender_username, pm.sender_role,
               pm.body, pm.created_at
        FROM permit_messages pm
        JOIN permits p ON p.id = pm.permit_id
        WHERE LOWER(pm.sender_username) <> LOWER(%s)
          AND pm.created_at > now() - interval '14 days'
        ORDER BY pm.permit_id, pm.id DESC
        ) latest
        ORDER BY latest.id DESC
        LIMIT 20
        """,
        (username,),
    )
    for row in cur.fetchall():
        mid = row["id"]
        pid = row["permit_id"]
        pnum = row["permit_number"]
        addr = row["property_address"]
        ptype = row["permit_type_name"]
        sender = row["sender_username"]
        srole = row["sender_role"]
        body = row["body"]
        created_at = row["created_at"]
        role_tag = f" ({srole})" if srole else ""
        items.append({
            "key": f"permit-msg-{mid}",
            "category": "permits",
            "badge": "Feedback",
            "severity": "action",
            "title": permit_label(pnum, addr, ptype),
            "detail": f"From @{sender}{role_tag}: {snippet(body)}",
            "route": f"#permits-review/{pid}",
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items
