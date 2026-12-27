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

from fastapi import HTTPException

from ...dates import date_and_time, in_words, long_date, parse_date
from ...told import who_is_told
from ...ask_first import ask_first
from ...audit import record_audit
from ...auth.roles import has_permission
from ...civic_time import city_now, city_timezone, city_today
from ...db import pool
from ...field_errors import REQUIRED, field_error
from ...mail import send_notification_email
from ...pdf.letterhead import letterhead_html
from ...pdf.lists import typed_html
from ...pdf.ua import esc, kv_table_html, render_pdf_ua
from ...pdf_accessibility.status import other_format_html
from ...rows import Conn, Row
from ...writes import NOW
from . import queries
from .case_status import reopening_note, reopens, status_changes
from .case_view import load_staff_case, serialize_public
from .casework import COMPLAINANT, tell_of_status
from .city_code import linked_section
from .models import NoticeOfViolationIn
from .schema import load_complaint_settings
from .links import staff_complaint_link

VIOLATION_TIME_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(T[0-9]{2}:[0-9]{2})?")


def _read_dates(deadline: str, happened: str) -> tuple[date, datetime]:
    due = parse_date(deadline, "Deadline must be YYYY-MM-DD")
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


def _official(conn: Conn, typed: str, user: dict) -> str:
    """The issuing official as the notice prints them: a person's name and title, never a sign-in name.

    Staff who give only their own sign-in name or full name get the name and title on their account.
    """
    account = queries.account_name(conn, user["id"])
    name = " ".join(part for part in (account["first_name"], account["last_name"]) if part) if account else ""
    title = account["title"] if account else ""
    own = typed.casefold() in {user["username"].casefold(), name.casefold()}
    if own and name:
        return f"{name}, {title}" if title else name
    if own or "@" in typed:
        raise field_error("Enter the issuing official's name and title", "issuing_official")
    return typed


def _check_case(row: Row) -> None:
    """A notice must say which ordinance was broken, and where or by whom."""
    if not (row["ordinance_section"] or "").strip() and not row["code_section_id"]:
        raise HTTPException(
            status_code=409, detail="Record the ordinance cited on the case and save it before issuing a notice"
        )
    if not (row["subject_property_address"] or "").strip() and not (row["subject_person_name"] or "").strip():
        raise HTTPException(
            status_code=409,
            detail="Record the property address or the person named on the case and save it before issuing a notice",
        )


def _ask(conn: Conn, prev: Row, row: Row) -> None:
    """Ask before a formal notice starts the deadlines of the law."""
    replaced = (
        f"It replaces the notice issued on {in_words(prev['nov_issued_at'].astimezone(city_timezone(conn)).date())}."
        if prev["nov_issued_at"] else "A notice cannot be withdrawn here. You can only issue a corrected one."
    )
    ask_first(
        "notice", f"Issue a Notice of Violation for complaint {row['complaint_number']}?", button="Issue Notice", danger=True,
        because=[
            f"The deadline to comply is {in_words(row['nov_compliance_deadline'])}. The city must deliver the notice itself.",
            who_is_told(conn, [row["complainant_email"]], "that a notice was issued", who=COMPLAINANT)
            if row["complainant_email"] else "",
            replaced,
        ],
    )


def issue_notice(complaint_id: int, body: NoticeOfViolationIn, user: dict) -> dict:
    official = body.issuing_official
    action = body.required_action
    deadline = body.compliance_deadline.strip()
    if not deadline:
        raise field_error(REQUIRED, "compliance_deadline")
    observed = body.observed_violation
    happened = body.violation_datetime.strip()
    due, happened_at = _read_dates(deadline, happened)
    deadline = due.isoformat()

    with pool.connection() as conn:
        _check_dates(conn, due, happened_at)
        hearing_days = load_complaint_settings(conn)["hearing_request_days"]
        with conn.transaction():
            official = _official(conn, official, user)
            prev = queries.lock_before_change(conn, complaint_id)
            if not prev:
                raise HTTPException(status_code=404, detail="Complaint not found")
            row = queries.update_case(conn, complaint_id, {
                **status_changes(prev, "notice_of_violation"),
                "enforcement_stage": "formal_nov",  # A new notice starts the enforcement again, however far it was.
                "nov_issued_at": NOW,
                "nov_issuing_official": official,
                "nov_violation_datetime": happened,
                "nov_observed_violation": observed,
                "nov_required_action": action,
                "nov_compliance_deadline": deadline,
                "nov_hearing_days": hearing_days,
            })
            _check_case(row)  # refusing here undoes the notice just recorded
            _ask(conn, prev, row)
            if reopens(prev, row["status"]):
                queries.add_activity(conn, complaint_id, "updated", user["username"], reopening_note(prev))
            queries.add_activity(
                conn, complaint_id, "notice_of_violation", user["username"],
                f"Notice of Violation issued by {official}; compliance deadline {in_words(deadline)} ({hearing_days}-day public hearing request window).",
            )
            record_audit(
                user["username"],
                "complaints.nov_issued",
                "complaints",
                str(complaint_id),
                f"Issued Notice of Violation by {official} (deadline {deadline})",
                conn=conn,
            )
            case = load_staff_case(conn, complaint_id, has_permission(user, "complaints.view_private"), row=row)
            send_notification_email(
                "complaints_escalated",
                f"[DocketHall] Notice of Violation Issued: {case['complaint_number']}",
                f"A Notice of Violation was issued for complaint {case['complaint_number']} by {official}. Compliance deadline: {in_words(deadline)}.",
                link_path=f"/app{staff_complaint_link(complaint_id)}",
                conn=conn,
                not_to=user.get("email", ""),
            )
            told = tell_of_status(conn, row)
    return {**case, "told": told}


def _in_words(saved: str) -> str:
    """5 Jan 2026, 14:30, for a saved date with or without a time. Text that is no date stays as it is."""
    try:
        when = datetime.fromisoformat(saved)
    except ValueError:
        return saved
    return date_and_time(when) if "T" in saved else long_date(when)


def _hearing_text(issued: date, days: int, settings: dict) -> str:
    last_day = _in_words((issued + timedelta(days=days)).isoformat())
    return (
        f"You have the right to request a public hearing before the {settings['hearing_body']} "
        f"within {days} {'day' if days == 1 else 'days'} of this Notice. The last day to ask is {last_day}.\n"
        f"{settings['hearing_instructions'] or 'To ask for a hearing, contact the city.'}"
    )


def notice_pdf(complaint_id: int) -> tuple[bytes, str]:
    """The printed notice, and the case's number."""
    with pool.connection() as conn:
        row = queries.case_row(conn, complaint_id)
        if not row:
            raise HTTPException(status_code=404, detail="Complaint not found")
        if not row["nov_issued_at"]:
            raise HTTPException(status_code=409, detail="Issue the Notice of Violation before printing it")
        # The complaint itself is never printed in its place: its words can tell the owner who complained.
        if not row["nov_observed_violation"]:
            raise HTTPException(
                status_code=409, detail="This notice does not say what the city observed. Add the observed violation to the case, then print it"
            )
        section = linked_section(conn, row["code_section_id"])
        # The day the notice was issued, however often it is printed: the time to ask for a hearing runs from it.
        issued = row["nov_issued_at"].astimezone(city_timezone(conn)).date()
        hearing = _hearing_text(issued, row["nov_hearing_days"], load_complaint_settings(conn))
        letterhead = letterhead_html(conn)
        other_format = other_format_html(conn)

    c = serialize_public(row, linked_code_section=section)
    fined = bool(row["citation_amount_cents"])
    title = "Administrative Citation & Notice of Violation" if fined else "Notice of Municipal Code Violation"
    cited = c["ordinance_section"] or (f"§ {section['section_number']} {section['title']}" if section else "")
    # A notice names a property, a person or both. The one it does not have is left off.
    named = [("Property / Location", c["subject_property_address"]), ("Subject / Owner", c["subject_person_name"])]
    facts = [
        *[(label, value) for label, value in named if value],
        ("Ordinance Cited", cited or "None cited"),
        ("Date of Violation", _in_words(c["nov_violation_datetime"]) or "Not recorded"),
        ("Compliance Deadline", _in_words(c["nov_compliance_deadline"]) or "None set"),
        ("Next Reinspection", _in_words(c["reinspection_date"]) or "None scheduled"),
        ("Administrative Citation", c["citation_amount"] if fined else "None assessed"),
        ("Issuing Official", c["nov_issuing_official"] or "City Code Enforcement"),
    ]
    code_html = ""
    if section:
        code_html = (
            f"<h2>Cited City Code — § {esc(section['section_number'])} {esc(section['title'])}</h2>"
            f"{typed_html(section['summary'] or 'See official Municipal Code for full section text.')}"
        )
    action = c["nov_required_action"] or "Bring property into full compliance with the cited municipal code section prior to the reinspection date."
    body = (
        f"{letterhead}"
        f"<h1>{esc(title)}</h1>"
        f'<p class="meta">Case Number: <strong>{esc(c['complaint_number'])}</strong> · Date Issued: {_in_words(issued.isoformat())}</p>'
        f"{kv_table_html(facts, caption='Case Summary')}"
        f"{code_html}"
        "<h2>Observed Violation</h2>"
        f"{typed_html(row['nov_observed_violation'])}"
        "<h2>Required Corrective Action</h2>"
        f"{typed_html(action)}"
        "<h2>Your Right to a Hearing</h2>"
        f"{typed_html(hearing)}"
        f"{other_format}"
    )
    pdf = render_pdf_ua(
        f"{title} — {c['complaint_number']}", body,
        extra_css=".kv-table th { background: #fef2f2; }",
    )
    return pdf, str(c["complaint_number"] or "")
