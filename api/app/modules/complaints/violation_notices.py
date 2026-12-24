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

"""The Notice of Violation (Section 618.040): issuing one, and printing it."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from fastapi import HTTPException, Request

from ...audit import record_audit
from ...auth.roles import has_permission
from ...civic_time import city_now, city_timezone, city_today
from ...db import pool
from ...mail import send_notification_email
from ...pdf.ua import esc, kv_table_html, render_pdf_ua
from ...rows import Conn
from . import queries
from .case_view import load_staff_case, serialize_public
from .city_code import linked_section
from .models import NoticeOfViolationIn
from .schema import load_complaint_settings

VIOLATION_TIME_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(T[0-9]{2}:[0-9]{2})?")


def _read_dates(deadline: str, happened: str) -> tuple[date, datetime]:
    try:
        due = date.fromisoformat(deadline)
    except ValueError:
        raise HTTPException(status_code=400, detail="Deadline must be YYYY-MM-DD") from None
    if not VIOLATION_TIME_RE.fullmatch(happened):
        raise HTTPException(status_code=400, detail="Enter the date of the violation, and the time if it is known")
    try:
        return due, datetime.fromisoformat(happened)
    except ValueError:
        raise HTTPException(status_code=400, detail="The violation date or time is not a real one") from None


def _check_dates(conn: Conn, due: date, happened_at: datetime) -> None:
    today = city_today(conn)
    if happened_at > city_now(conn).replace(tzinfo=None):
        raise HTTPException(status_code=400, detail="The violation cannot be in the future")
    if due < today:
        raise HTTPException(status_code=400, detail="Compliance deadline cannot be in the past")
    max_days = load_complaint_settings(conn)["max_compliance_days"]
    if max_days > 0 and due > today + timedelta(days=max_days):
        raise HTTPException(
            status_code=400,
            detail=f"Compliance deadline cannot exceed {max_days} days from the Notice date",
        )


def issue_notice(complaint_id: int, body: NoticeOfViolationIn, user: dict, request: Request) -> dict:
    official = body.issuing_official.strip()
    action = body.required_action.strip()
    deadline = body.compliance_deadline.strip()
    if not official or not action or not deadline:
        raise HTTPException(status_code=400, detail="Issuing official, required action, and deadline are required")
    happened = body.violation_datetime.strip()
    due, happened_at = _read_dates(deadline, happened)

    with pool.connection() as conn:
        _check_dates(conn, due, happened_at)
        with conn.transaction():
            row = queries.record_notice(conn, complaint_id, official=official, happened=happened, action=action, deadline=deadline)
            if not row:
                raise HTTPException(status_code=404, detail="Complaint not found")
            queries.add_activity(
                conn, complaint_id, "notice_of_violation", user["username"],
                f"Notice of Violation issued by {official}; compliance deadline {deadline} (10-day public hearing request window).",
            )
            record_audit(
                user["username"],
                "complaint.nov_issued",
                "complaints",
                str(complaint_id),
                f"Issued Notice of Violation by {official} (deadline {deadline})",
                conn=conn,
            )
            case = load_staff_case(conn, complaint_id, has_permission(user, "complaints.view_private"), row=row)
            send_notification_email(
                "complaints_escalated",
                f"[DocketHall] Notice of Violation Issued: {case['complaint_number']}",
                f"A Notice of Violation was issued for complaint {case['complaint_number']} by {official}. Compliance deadline: {deadline}.",
                link_path=f"/app#complaints-manage/{complaint_id}",
                request=request,
                conn=conn,
            )
    return case


def notice_pdf(complaint_id: int) -> tuple[bytes, str]:
    """The printed notice, and the case's number."""
    with pool.connection() as conn:
        row = queries.case_row(conn, complaint_id)
        if not row:
            raise HTTPException(status_code=404, detail="Complaint not found")
        section = linked_section(conn, row["code_section_id"])
        # The day the notice was issued, however often it is printed: the time to ask for a hearing runs from it.
        issued = row["nov_issued_at"].astimezone(city_timezone(conn)).date().isoformat() if row["nov_issued_at"] else "Not issued"

    c = serialize_public(row, linked_code_section=section)
    title = "Administrative Citation & Notice of Violation" if c["citation_amount"] else "Notice of Municipal Code Violation"
    facts = [
        ("Property / Location", c["subject_property_address"] or "—"),
        ("Subject / Owner", c["subject_person_name"] or "—"),
        ("Ordinance Cited", c["ordinance_section"] or "—"),
        ("Date of Violation", c["nov_violation_datetime"].replace("T", " at ") or "Not recorded"),
        ("Enforcement Stage", c["enforcement_stage"].replace("_", " ").title()),
        ("Compliance Deadline", c["nov_compliance_deadline"] or "—"),
        ("Next Reinspection", c["reinspection_date"] or "—"),
        ("Administrative Citation", c["citation_amount"] or "None assessed"),
        ("Issuing Official", c["nov_issuing_official"] or "City Code Enforcement"),
    ]
    code_html = ""
    if section:
        code_html = (
            f"<h2>Cited City Code — § {esc(section['section_number'])} {esc(section['title'])}</h2>"
            f"<p>{esc(section['summary'] or 'See official Municipal Code for full section text.')}</p>"
        )
    body = (
        f"<h1>{esc(title)}</h1>"
        f'<p class="meta">Case Number: <strong>{esc(c['complaint_number'])}</strong> · Date Issued: {issued}</p>'
        f"{kv_table_html(facts, caption='Case Summary')}"
        f"{code_html}"
        "<h2>Observed Violation / Conduct</h2>"
        f"<p>{esc(c['conduct_description'] or '—')}</p>"
        "<h2>Required Corrective Action</h2>"
        f"<p>{esc(c['nov_required_action'] or 'Bring property into full compliance with the cited municipal code section prior to the reinspection date.')}</p>"
        '<p class="meta" style="margin-top:16pt;">You have the right to request a public hearing before the City Council within 10 days of this Notice.</p>'
    )
    pdf = render_pdf_ua(f"{title} — {c['complaint_number']}", body, extra_css=".kv-table th { background: #fef2f2; }")
    return pdf, str(c["complaint_number"] or "")
