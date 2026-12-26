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

"""Requests for public records: when one is due, who is told, and what its status allows."""
from datetime import timedelta
import secrets
import uuid

from fastapi import HTTPException, Request

from ... import mail
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...civic_time import city_today
from ...db import pool
from ...field_errors import field_error
from ...money import require_plain_amount
from ...public_limits import may_email_staff
from ...rate_limit import check_public_confirm_email_rate_limit
from ...rows import Conn, Row
from ...sla import get_sla_target_days
from ...storage import remove_storage_objects
from .queries import change_request, delete_request_row, insert_request, lock_request, number_request
from .documents import optional_iso_date
from .models import FoiaRequestIn, FoiaRequestPatch
from ...dates import in_words

FOIA_STATUSES = ("submitted", "in_review", "ready", "fulfilled", "denied")


def request_answer(r: Row) -> dict:
    return {
        "id": r["id"],
        "request_number": r["request_number"],
        "requester_name": r["requester_name"],
        "requester_email": r["requester_email"],
        "requester_phone": r["requester_phone"],
        "subject": r["subject"],
        "description": r["description"],
        "department": r["department"],
        "status": r["status"],
        "due_date": r["due_date"],
        "assigned_to": r["assigned_to"],
        "fee_estimate": r["fee_estimate"],
        "response_notes": r["response_notes"],
        "fulfillment_filename": r["fulfillment_filename"] or "",
        "fulfilled_at": r["fulfilled_at"].isoformat() if r["fulfilled_at"] else None,
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
    }


def submit_request(body: FoiaRequestIn, request: Request) -> dict:
    """Save a resident's request, and tell the staff who answer them.

    ``receipt_held_back`` in the answer says the requester's address had its limit of receipts.
    """
    name = body.requester_name.strip()
    subj = body.subject.strip()
    if not subj:
        raise field_error("Say which records you are asking for", "subject")
    today = city_today()
    due = (today + timedelta(days=get_sla_target_days("foia_deadline", 10))).isoformat()
    with pool.connection() as conn, conn.transaction():
        req_id = insert_request(conn, {
            "request_number": f"PRR-{today.year}-{uuid.uuid4().hex[:8].upper()}",
            "requester_name": name,
            "requester_email": body.requester_email.strip(),
            "requester_phone": body.requester_phone.strip(),
            "subject": subj,
            "description": body.description.strip(),
            "department": body.department.strip() or "City Clerk",
            "due_date": due,
        })
        # The random part keeps others from guessing the number, which is all it takes to look a request up.
        full = number_request(conn, req_id, f"PRR-{today.year}-{req_id:04d}-{secrets.token_hex(6).upper()}")
        if may_email_staff(request, "records_foia"):
            mail.send_notification_email(
                "records_foia",
                f"[DocketHall] New FOIA Request {full['request_number']}: {subj}",
                f"Requester: {name or 'No name given'} ({body.requester_email.strip() or body.requester_phone.strip() or 'no contact details'})\nDue: {in_words(due)}\n\n{body.description.strip()}",
                link_path="/app#records-repo/foia",
                conn=conn,
            )
        held = _acknowledge(full, request, conn=conn)
    return {**full, "receipt_held_back": held}


def _acknowledge(row: Row, request: Request, *, conn: Conn) -> bool:
    """Send the requester the number of their request.

    Anyone can type someone else's address, so this repeats nothing that was typed and is limited for each address.
    True when that limit held the message back.
    """
    email = row["requester_email"] or ""
    if "@" not in email:
        return False
    held = not check_public_confirm_email_rate_limit(email, "records_request")
    if not held:
        mail.send_direct_email(
            [email],
            f"[DocketHall] We received your public records request {row['request_number']}",
            f"Hello,\n\nThe city received your public records request. Its number is {row['request_number']}, "
            f"and a response is due by {in_words(row['due_date'])}.\n\n"
            "Keep this number: it is how you check on the request. We email you when it is answered.",
            link_path="/#records",
            request=request,
            conn=conn,
        )
    return held


# status: (headline, what happened, what to do next when no file is waiting)
_ANSWERS = {
    "ready": ("Ready", "The city has finished your public records request", "Contact City Hall to ask how to get the records."),
    "fulfilled": ("Answered", "The city has answered your public records request", "Contact City Hall if something is missing."),
    "denied": ("Denied", "The city has denied your public records request", "Contact City Hall if you have questions about this decision."),
}


def email_requester(row: Row, *, conn: Conn) -> None:
    """Tell the requester their request was answered (packet ready, fulfilled or denied)."""
    if not row["requester_email"] or "@" not in row["requester_email"]:
        return
    headline, happened, without_file = _ANSWERS[row["status"]]
    has_file = row["fulfillment_filename"] and row["status"] in ("ready", "fulfilled")
    parts = (
        f"Hello{' ' + row['requester_name'] if row['requester_name'] else ''},",
        f"{happened} ({row['request_number']}: {row['subject']}).",
        row["response_notes"] or "",
        "A file is waiting for you. Open the link below and select Download." if has_file else without_file,
    )
    mail.send_direct_email(
        [row["requester_email"]],
        f"[DocketHall] Public Records Request {row['request_number']} — {headline}",
        "\n\n".join(part for part in parts if part),
        link_path=f"/#records/{row['request_number']}",
        conn=conn,
    )


def _require_answer(row: Row) -> None:
    """A fulfilled request hands over a file, or says in writing why there is none."""
    if row["status"] == "fulfilled" and not (row["fulfillment_filename"] or row["response_notes"].strip()):
        raise field_error(
            "Upload the response file first, or explain in Response Notes why there is none, "
            "such as no matching records or records handed over another way.",
            "response_notes",
        )


def edit_foia_request(req_id: int, body: FoiaRequestPatch, user: dict) -> dict:
    """Change a records request, and tell the requester when it is ready, fulfilled or denied."""
    require_not_demo_mode("Updating FOIA requests")
    norm_status = body.status.strip().lower() if body.status is not None else None
    if norm_status is not None and norm_status not in FOIA_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid FOIA request status")
    due_date = optional_iso_date(body.due_date, "due_date") if body.due_date is not None else None
    if body.fee_estimate is not None:
        require_plain_amount(body.fee_estimate, "fee_estimate")
    changes = {
        "status": norm_status,
        "assigned_to": body.assigned_to.strip() if body.assigned_to is not None else None,
        "due_date": due_date,
        "fee_estimate": body.fee_estimate.strip() if body.fee_estimate is not None else None,
        "response_notes": body.response_notes.strip() if body.response_notes is not None else None,
    }
    with pool.connection() as conn, conn.transaction():
        locked = lock_request(conn, req_id)
        if not locked:
            raise HTTPException(status_code=404, detail="Records request not found")
        prev_status = (locked["status"] or "").strip().lower()
        row = change_request(conn, req_id, {name: value for name, value in changes.items() if value is not None})
        if norm_status is not None or body.response_notes is not None:
            _require_answer(row)
        if norm_status is not None and norm_status != prev_status and norm_status in ("ready", "fulfilled", "denied"):
            email_requester(row, conn=conn)
    record_audit(user["username"], "records.foia_update", "public_records_requests", req_id, f"Updated {row['request_number']} -> {row['status']}")
    return request_answer(row)


def remove_request(req_id: int, user: dict) -> None:
    require_not_demo_mode("Deleting FOIA requests")
    with pool.connection() as conn:
        row = delete_request_row(conn, req_id)
        if not row:
            raise HTTPException(status_code=404, detail="Records request not found")
    remove_storage_objects([row["fulfillment_object_key"]])
    record_audit(user["username"], "records.foia_delete", "public_records_requests", req_id, f"Deleted {row['request_number']}")
