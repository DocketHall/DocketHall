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

"""Requests from residents for an accessible version of a document."""
from __future__ import annotations

from datetime import UTC, datetime, time, timedelta, tzinfo
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

from ..dates import long_date
from ..paging import PAGE_SIZE, Limit, Offset, cut_page
from ..rows import Conn, Cursor, Row, returned_row
from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..civic_time import city_timezone, is_business_day
from ..db import pool
from ..email_addresses import validate_optional_email
from ..field_errors import field_error
from ..phone_numbers import PHONE_ERROR, validate_optional_phone
from ..notification_items import snippet
from ..pdf.access import require_pdf_tools
from ..registry import find_stored_pdf_kind
from .companions import get_pdf_settings_row, public_file_states
from .exemptions import is_public_document
from .models import AccessibilityContactOut, RemediationRequestReceiptOut
from .request_emails import send_receipt, send_result, tell_staff
from .status import get_accessibility_contact

router = APIRouter(prefix="/api/pdf", tags=["pdf"])

_VALID_REQUEST_STATUSES = ("open", "in_progress", "fulfilled", "declined")
_MAX_CONFIRMATIONS_PER_ADDRESS_PER_DAY = 3
# Anyone may send a request. Past this, staff still see them in the list and in the menu.
_MAX_STAFF_EMAILS_PER_HOUR = 20


def add_business_days(start: datetime, days: int) -> datetime:
    """The end of the ``days``-th business day after ``start``: not a weekend and not a federal holiday."""
    day = start.date()
    while days > 0:
        day += timedelta(days=1)
        if is_business_day(day):
            days -= 1
    return datetime.combine(day, time(23, 59), tzinfo=start.tzinfo)


class RemediationRequestCreateIn(BaseModel):
    source_type: str = Field("", max_length=64)
    source_id: int | None = None
    document_title: str = Field(..., min_length=1, max_length=240)
    document_url: str = Field("", max_length=500)
    requester_name: str = Field("", max_length=160)
    requester_email: str = Field("", max_length=240)
    requester_phone: str = Field("", max_length=40)
    notes: str = Field("", max_length=1500)


class RemediationRequestUpdateIn(BaseModel):
    status: str = Field(..., max_length=32)
    resolution_note: str = Field("", max_length=1000)


def _row_to_req(r: Row, tz: tzinfo) -> dict[str, Any]:
    """A request as staff see it. ``due_date`` is the day in the city's time zone, not the database's."""
    return {
        "id": r["id"],
        "source_type": r["source_type"],
        "source_id": r["source_id"],
        "document_title": r["document_title"],
        "document_url": r["document_url"],
        "requester_name": r["requester_name"],
        "requester_email": r["requester_email"],
        "notes": r["notes"],
        "status": r["status"],
        "sla_target_days": int(r["sla_target_days"] or 5),
        "due_at": r["due_at"].isoformat() if r["due_at"] else None,
        "due_date": r["due_at"].astimezone(tz).date().isoformat() if r["due_at"] else "",
        "resolution_note": r["resolution_note"],
        "resolved_by": r["resolved_by"],
        "resolved_at": r["resolved_at"].isoformat() if r["resolved_at"] else None,
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        "requester_phone": r["requester_phone"],
    }


_REQ_COLS = (
    "id, source_type, source_id, document_title, document_url, requester_name, requester_email, "
    "notes, status, sla_target_days, due_at, resolution_note, resolved_by, resolved_at, created_at, updated_at, "
    "requester_phone"
)


def request_link(title: str, document_url: str, source_type: str, source_id: int) -> str:
    """Where a resident asks for an accessible version of this document, for a page made here. Not escaped."""
    return "/pages/accessibility-statement?" + urlencode({
        "document": title, "document_url": document_url, "source_type": source_type, "source_id": source_id,
    })


def _web_version_path(conn: Conn, source_type: str, source_id: int | None) -> str:
    """The published web version the person who asked can open, or ''."""
    if not source_id or not is_public_document(conn, source_type, source_id):
        return ""
    return public_file_states(conn, source_type, [source_id])[source_id]["web_page_url"]


@router.post("/public/remediation-requests", response_model=RemediationRequestReceiptOut, response_model_exclude_unset=True)
def create_public_remediation_request(body: RemediationRequestCreateIn):
    """Public intake for requesting an accessible version of a document."""
    require_not_demo_mode("Submitting accessibility remediation requests")
    st = (body.source_type or "").strip().lower()
    if st and not find_stored_pdf_kind(st):
        st = ""
    doc_url = (body.document_url or "").strip()
    if doc_url and not (doc_url.startswith("/") or doc_url.startswith("http://") or doc_url.startswith("https://")):
        doc_url = ""
    try:
        email = validate_optional_email(body.requester_email)
    except ValueError as exc:
        raise field_error("Enter a valid email address, or leave it empty and give a phone number.", "requester_email") from exc
    try:
        phone = validate_optional_phone(body.requester_phone)
    except ValueError as exc:
        raise field_error(PHONE_ERROR, "requester_phone") from exc
    if not email and not phone:
        raise field_error("Give an email address or a phone number so that we can reply.", "requester_email", "requester_phone")
    with pool.connection() as conn, conn.transaction():
        settings = get_pdf_settings_row(conn)
        contact = get_accessibility_contact(conn)
        sla_days = max(1, min(30, int(settings["remediation_sla_days"] or 5)))
        tz = city_timezone(conn)
        due = add_business_days(datetime.now(tz), sla_days)
        recent = 0
        if email:
            recent = returned_row(conn.execute(
                "SELECT COUNT(*) FROM pdf_remediation_requests "
                "WHERE LOWER(requester_email) = LOWER(%s) AND created_at > now() - interval '1 day'",
                (email,),
            ))[0]
        in_last_hour = returned_row(conn.execute(
            "SELECT COUNT(*) FROM pdf_remediation_requests WHERE created_at > now() - interval '1 hour'"
        ))[0]
        row = returned_row(conn.execute(
            "INSERT INTO pdf_remediation_requests "
            "(source_type, source_id, document_title, document_url, requester_name, requester_email, requester_phone, "
            " notes, status, sla_target_days, due_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'open', %s, %s) "
            f"RETURNING {_REQ_COLS}",
            (
                st,
                body.source_id,
                body.document_title.strip(),
                doc_url,
                body.requester_name.strip(),
                email,
                phone,
                body.notes.strip(),
                sla_days,
                due,
            ),
        ))
        due_text = f"{due:%A}, {long_date(due)}"
        days_text = f"{sla_days} business day{'' if sla_days == 1 else 's'}"
        answer_by = f"{due_text} ({days_text}, not counting federal holidays)"
        emailed = bool(email) and recent < _MAX_CONFIRMATIONS_PER_ADDRESS_PER_DAY and send_receipt(conn, email, contact, row["id"], answer_by)
        if contact["contact_email"] and in_last_hour < _MAX_STAFF_EMAILS_PER_HOUR:
            tell_staff(
                conn, contact, row["id"], answer_by, source_type=st, source_id=body.source_id, document_url=doc_url,
            )

    message = (
        f"Accessibility request #{row['id']} received. "
        f"We aim to answer by {answer_by}."
    )
    return {
        **_row_to_req(row, tz),
        "message": message,
        "reply_possible": True,
        "confirmation_emailed": emailed,
    }


@router.get("/public/accessibility-contact", response_model=AccessibilityContactOut, response_model_exclude_unset=True)
def public_accessibility_contact():
    """Who to phone or write to about an inaccessible document."""
    with pool.connection() as conn:
        return get_accessibility_contact(conn)


@router.get("/remediation-requests")
def list_remediation_requests(
    response: Response,
    status: Annotated[str, Query(max_length=64)] = "all",
    limit: Limit = PAGE_SIZE,
    offset: Offset = 0,
    _: dict = Depends(require_pdf_tools),
):
    st = (status or "all").strip().lower()
    with pool.connection() as conn:
        if st in _VALID_REQUEST_STATUSES:
            rows = conn.execute(
                f"SELECT {_REQ_COLS} FROM pdf_remediation_requests WHERE status = %s "
                "ORDER BY due_at ASC NULLS LAST, created_at DESC, id DESC LIMIT %s OFFSET %s",
                (st, limit + 1, offset),
            ).fetchall()
        else:
            rows = conn.execute(
                f"SELECT {_REQ_COLS} FROM pdf_remediation_requests "
                "ORDER BY CASE status WHEN 'open' THEN 0 WHEN 'in_progress' THEN 1 ELSE 2 END, "
                "due_at ASC NULLS LAST, created_at DESC, id DESC LIMIT %s OFFSET %s",
                (limit + 1, offset),
            ).fetchall()
        tz = city_timezone(conn)
        items = [
            {**_row_to_req(r, tz), "web_version_url": _web_version_path(conn, r["source_type"], r["source_id"])}
            for r in cut_page(response, rows, limit, offset)
        ]
    return {"items": items}


@router.patch("/remediation-requests/{request_id}")
def update_remediation_request(
    request_id: int,
    body: RemediationRequestUpdateIn,
    user: dict = Depends(require_pdf_tools),
):
    require_not_demo_mode("Updating accessibility remediation requests")
    new_status = (body.status or "").strip().lower()
    if new_status not in _VALID_REQUEST_STATUSES:
        raise HTTPException(status_code=400, detail="Unsupported request status")
    is_done = new_status in ("fulfilled", "declined")
    note = body.resolution_note.strip() if "resolution_note" in body.model_fields_set else None
    with pool.connection() as conn, conn.transaction():
        previous = conn.execute(
            "SELECT status FROM pdf_remediation_requests WHERE id = %s FOR UPDATE", (request_id,)
        ).fetchone()
        contact = get_accessibility_contact(conn)
        row = conn.execute(
            "UPDATE pdf_remediation_requests "
            "SET status = %s, resolution_note = COALESCE(%s, resolution_note), "
            "    resolved_by = CASE WHEN %s THEN %s ELSE resolved_by END, "
            "    resolved_at = CASE WHEN %s THEN now() ELSE resolved_at END, "
            "    updated_at = now() "
            f"WHERE id = %s RETURNING {_REQ_COLS}",
            (new_status, note, is_done, user["username"], is_done, request_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Remediation request not found")
        result = _row_to_req(row, city_timezone(conn))
        result["result_emailed"] = False
        newly_done = is_done and previous and previous["status"] != new_status
        web_version = _web_version_path(conn, result["source_type"], result["source_id"]) if newly_done else ""
        if newly_done and new_status == "fulfilled" and not web_version and not result["resolution_note"].strip():
            raise HTTPException(  # undoes the change
                status_code=400,
                detail="There is no published web version to open. Say in the resolution note where to get the accessible copy.",
            )
        if newly_done and result["requester_email"]:
            result["result_emailed"] = send_result(conn, contact, result, web_version)
    record_audit(
        user["username"],
        "pdf.remediation_request_update",
        "pdf_remediation_request",
        str(request_id),
        f"Updated PDF accessibility request #{request_id} to {new_status}",
    )
    return result


def remediation_request_items(cur: Cursor) -> list[dict]:
    """Open accessibility requests, for the notification bell."""
    items: list[dict] = []
    cur.execute(
        """
        SELECT id, document_title, requester_name, due_at, status, created_at
        FROM pdf_remediation_requests
        WHERE status IN ('open', 'in_progress')
        ORDER BY due_at ASC NULLS LAST, created_at DESC
        LIMIT 25
        """
    )
    requests = cur.fetchall()
    tz = city_timezone(cur)
    for r in requests:
        req_id, doc_title, req_name = r["id"], r["document_title"], r["requester_name"]
        due_at, req_status, created_at = r["due_at"], r["status"], r["created_at"]
        is_overdue = bool(due_at and due_at < datetime.now(UTC))
        who = f" from {req_name}" if (req_name or "").strip() else ""
        due_txt = f" (due {long_date(due_at.astimezone(tz))})" if due_at else ""
        items.append({
            "key": f"pdf-req-{req_id}",
            "category": "accessibility",
            "badge": "Overdue a11y request" if is_overdue else "Accessibility request",
            "severity": "urgent" if is_overdue else "normal",
            "title": f"Accessible version of {snippet(doc_title, 64)}",
            "detail": f"Requested{who}{due_txt} · status: {req_status.replace('_', ' ')}",
            "route": "#pdf-accessibility?tab=requests",
            "created_at": created_at.isoformat() if created_at else "",
        })
    return items
