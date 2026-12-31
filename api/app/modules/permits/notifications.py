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

from ...text.search_words import containing
from ...values.money import format_cents
from ...values.dates import in_words
from ...people.public_names import STAFF_BYLINE, names_for_public
from ...registry.notification_items import MOST_OF_A_KIND, ActionItem, Bell, permit_label, snippet
from ...sla import evaluate_sla_alerts
from .inspections.visit_rules import visit_state
from .schema import FINISHED_PERMIT_STATUSES
from .links import own_permit_link, staff_contractor_link, staff_permit_link
from ...text.words import in_sentence


def resident_permit_items(bell: Bell, has_messages: bool) -> list[ActionItem]:
    """The signed-in person's own permits that need them, and new messages on them."""
    items: list[ActionItem] = []
    rows = bell.rows_waiting(
        """
        SELECT id, permit_number, property_address, permit_type_name,
               status, payment_status, fee_amount_cents, updated_at
        FROM permits
        WHERE applicant_user_id = %s
          AND (
            (status = 'approved' AND payment_status = 'unpaid')
            OR status = 'needs_info'
            OR (status IN ('approved', 'issued') AND updated_at > now() - interval '14 days')
          )
        ORDER BY updated_at DESC
        """,
        (bell.uid,),
    )
    for row in rows:
        pid = row["id"]
        pnum = row["permit_number"]
        addr = row["property_address"]
        ptype = row["permit_type_name"]
        status = row["status"]
        pay_status = row["payment_status"]
        fee = format_cents(row["fee_amount_cents"])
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
                "route": own_permit_link(pid),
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
                "route": own_permit_link(pid),
                "created_at": ts,
            })
        elif status in ("approved", "issued"):
            items.append({
                "key": f"permit-status-{pid}-{status}",
                "category": "permits",
                "badge": "Issued" if status == "issued" else "Approved",
                "severity": "standard",
                "title": label,
                "detail": f"Your permit has been {in_sentence('permit_status', status)}.",
                "route": own_permit_link(pid),
                "created_at": ts,
            })

    if has_messages:
        rows = bell.rows_waiting(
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
            """,
            (bell.uid, bell.username),
        )
        names = names_for_public(bell.cur.connection, [row["sender_username"] for row in rows])
        for row in rows:
            mid = row["id"]
            pid = row["permit_id"]
            pnum = row["permit_number"]
            addr = row["property_address"]
            ptype = row["permit_type_name"]
            sender = names.get(row["sender_username"].strip().lower(), STAFF_BYLINE)
            body = row["body"]
            created_at = row["created_at"]
            items.append({
                "key": f"permit-res-msg-{mid}",
                "category": "permits",
                "badge": "New Message",
                "severity": "standard",
                "title": permit_label(pnum, addr, ptype),
                "detail": f"From {sender}: {snippet(body)}",
                "route": own_permit_link(pid),
                "created_at": created_at.isoformat() if created_at else "",
            })
    return items


def routed_step_items(bell: Bell) -> list[ActionItem]:
    """Review steps assigned to this person, or unassigned in their department."""
    items: list[ActionItem] = []
    clean_title = bell.user_title.strip()
    title_pattern = containing(clean_title) if clean_title else ""
    rows = bell.rows_waiting(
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
              AND (ws.department ILIKE %s OR ws.step_name ILIKE %s)
            )
          )
        ORDER BY ws.created_at DESC
        """,
        (list(FINISHED_PERMIT_STATUSES), bell.username, title_pattern, title_pattern, title_pattern),
    )
    for row in rows:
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
            "severity": "urgent" if st == "pending" else "standard",
            "title": permit_label(pnum, addr, ptype),
            "detail": f"{step_name}{dept_info} — awaiting your review.",
            "route": staff_permit_link(pid),
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items


# The deadline rule in pages.py. A city's own settings are saved under this name.
DECISION_RULE = "permit_decision"


def decision_items(bell: Bell) -> list[ActionItem]:
    """Applications that must be decided soon, or should have been. How soon is set under SLA & Escalations."""
    alerts = evaluate_sla_alerts(bell.cur.connection, {DECISION_RULE})["alerts"]
    if len(alerts) > MOST_OF_A_KIND:
        bell.cut_short = True
    return [
        {
            # An overdue one comes back for whoever put the warning away.
            "key": f"permit-decision-{a['record_id']}-{a['severity']}",
            "category": "permits",
            "badge": "Decision Overdue" if a["severity"] == "overdue" else "Decide Soon",
            "severity": "urgent",
            "title": permit_label(a["reference"], a["title"], a["detail"]),
            "detail": f"The deadline to decide {'was' if a['severity'] == 'overdue' else 'is'} {in_words(a['due_date'])}.",
            "route": a["link_hash"],
            "created_at": a["due_date"],
        }
        for a in alerts[:MOST_OF_A_KIND]
    ]


def submitted_permit_items(bell: Bell) -> list[ActionItem]:
    """New applications waiting for intake."""
    items: list[ActionItem] = []
    rows = bell.rows_waiting(
        """
        SELECT id, permit_number, property_address, permit_type_name,
               applicant_name, created_at
        FROM permits
        WHERE status = 'submitted'
        ORDER BY created_at DESC
        """
    )
    for row in rows:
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
            "severity": "standard",
            "title": permit_label(pnum, addr, ptype),
            "detail": f"Submitted by {who} — ready for intake.",
            "route": staff_permit_link(pid),
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items


def unassigned_inspection_items(bell: Bell) -> list[ActionItem]:
    """Inspections that wait for staff to confirm them, or that nobody has been given."""
    rows = bell.rows_waiting(
        """
        SELECT i.id, i.permit_id, i.inspection_type, i.scheduled_date, i.created_at, i.awaiting_confirmation, i.result,
               p.permit_number, p.property_address, p.permit_type_name
        FROM permit_inspections i
        JOIN permits p ON p.id = i.permit_id
        WHERE i.result = 'scheduled' AND (i.awaiting_confirmation OR i.inspector = '')
        ORDER BY i.scheduled_date, i.id
        """
    )
    items: list[ActionItem] = []
    for row in rows:
        when = f" for {in_words(row['scheduled_date'])}" if row["scheduled_date"] else ""
        requested = visit_state(row) == "requested"
        waiting = "not confirmed yet" if requested else "no inspector yet"
        items.append({
            "key": f"permit-inspection-{row['id']}",
            "category": "permits",
            "badge": "Inspection Request" if requested else "Inspection",
            "severity": "standard",
            "title": permit_label(row["permit_number"], row["property_address"], row["permit_type_name"]),
            "detail": f"{row['inspection_type']}{when} — {waiting}.",
            "route": staff_permit_link(row['permit_id']),
            "created_at": row["created_at"].isoformat() if row["created_at"] else "",
        })
    return items


def unassigned_review_items(bell: Bell) -> list[ActionItem]:
    """Permits in review that nobody was asked to look at. They are in the queue, and nobody was told."""
    rows = bell.rows_waiting(
        """
        SELECT p.id, p.permit_number, p.property_address, p.permit_type_name, p.updated_at
        FROM permits p
        WHERE p.status = 'under_review' AND p.assigned_to = ''
          AND NOT EXISTS (
            SELECT 1 FROM permit_workflow_steps w
            WHERE w.permit_id = p.id AND w.status = 'in_progress' AND w.assigned_to <> ''
          )
        ORDER BY p.updated_at
        """
    )
    return [
        {
            "key": f"permit-unassigned-{row['id']}",
            "category": "permits",
            "badge": "Nobody Assigned",
            "severity": "standard",
            "title": permit_label(row["permit_number"], row["property_address"], row["permit_type_name"]),
            "detail": "In review, and nobody is assigned to it.",
            "route": staff_permit_link(row["id"]),
            "created_at": row["updated_at"].isoformat() if row["updated_at"] else "",
        }
        for row in rows
    ]


def as_built_items(bell: Bell) -> list[ActionItem]:
    """As-built drawings waiting for sign-off."""
    items: list[ActionItem] = []
    rows = bell.rows_waiting(
        """
        SELECT id, permit_number, property_address, permit_type_name, updated_at
        FROM permits
        WHERE as_built_status = 'under_review'
        ORDER BY updated_at DESC
        """
    )
    for row in rows:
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
            "route": staff_permit_link(pid),
            "created_at": updated_at.isoformat() if updated_at else "",
        })
    return items


def pending_contractor_items(bell: Bell) -> list[ActionItem]:
    """Contractors who registered themselves and wait for staff to approve them."""
    return [
        {
            "key": f"contractor-{r['id']}",
            "category": "permits",
            "badge": "New Contractor",
            "severity": "standard",
            "title": f"{r['business_name']} ({r['license_number']})",
            "detail": "Registered online and waiting for approval.",
            "route": staff_contractor_link(r["id"]),
            "created_at": r["created_at"].isoformat(),
        }
        for r in bell.rows_waiting(
            "SELECT id, business_name, license_number, created_at FROM contractor_licenses WHERE status = 'pending' ORDER BY id DESC"
        )
    ]


def permit_feedback_items(bell: Bell) -> list[ActionItem]:
    """Recent messages from others on any permit."""
    items: list[ActionItem] = []
    rows = bell.rows_waiting(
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
        """,
        (bell.username,),
    )
    for row in rows:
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
            "severity": "standard",
            "title": permit_label(pnum, addr, ptype),
            "detail": f"From @{sender}{role_tag}: {snippet(body)}",
            "route": staff_permit_link(pid),
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items
