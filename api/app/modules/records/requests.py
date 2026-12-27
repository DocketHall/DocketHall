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

from fastapi import HTTPException, Request, Response

from ... import mail
from ...file_use import remove_unused_files
from ...told import was_told, who_is_told
from ...ask_first import ask_first, ask_to_delete
from ...auth.sessions import current_user
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...civic_time import city_timezone, city_today
from ...csv_utils import MOST_ROWS, Downloaded, csv_download, rows_that_fit
from ...db import pool
from ...field_errors import field_error
from ...money import require_plain_amount
from ...public_limits import may_email_staff
from ...rate_limit import check_public_confirm_email_rate_limit
from ...rows import Conn, Row
from ...site_settings.contact import city_hall
from ...sla import get_sla_target_days
from .queries import change_request, delete_request_row, insert_request, lock_request, matching_requests, number_request
from .documents import optional_iso_date
from .models import FoiaRequestIn, FoiaRequestPatch
from ...dates import in_words
from .links import request_link
from ...words import in_sentence, words_for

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
    subj = body.subject
    if not subj:
        raise field_error("Say which records you are asking for", "subject")
    today = city_today()
    due = (today + timedelta(days=get_sla_target_days("foia_deadline", 10))).isoformat()
    with pool.connection() as conn, conn.transaction():
        req_id = insert_request(conn, {
            "request_number": f"PRR-{today.year}-{uuid.uuid4().hex[:8].upper()}",
            "requester_name": name,
            "requester_email": body.requester_email,
            "requester_phone": body.requester_phone,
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
                f"Requester: {name or 'No name given'} ({body.requester_email or body.requester_phone or 'no contact details'})\nDue: {in_words(due)}\n\n{body.description.strip()}",
                link_path=f"/app{request_link(req_id)}",
                conn=conn,
                actor=(current_user(request) or {}).get("username", ""),
            )
        held = _acknowledge(full, conn=conn)
    return {**full, "receipt_held_back": held}


def _acknowledge(row: Row, *, conn: Conn) -> bool:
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
            link_path=f"/#records/{row['request_number']}",
            conn=conn,
        )
    return held


# status: (headline, what happened, what to contact City Hall for when no file is waiting)
_ANSWERS = {
    "ready": ("Ready", "The city has finished your public records request", "to ask how to get the records"),
    "fulfilled": ("Answered", "The city has answered your public records request", "if something is missing"),
    "denied": ("Denied", "The city has denied your public records request", "if you have questions about this decision"),
}


def _next_step(conn: Conn, row: Row, reason_to_ask: str) -> str:
    """What the requester does now. Without the site's address the message has no link, so it names none."""
    if not (row["fulfillment_filename"] and row["status"] in ("ready", "fulfilled")):
        return f"Contact {city_hall(conn)} {reason_to_ask}."
    if mail.email_base_url():
        return "A file is waiting for you. Open the link below and select Download."
    return (
        f"A file is waiting for you. Look up request {row['request_number']} under Public Records on the city's website, "
        f"or contact {city_hall(conn)} to get it."
    )


def _explanation(row: Row) -> str:
    """What staff wrote to the requester. A denial without a reason says that there is none."""
    if row["response_notes"].strip():
        return f"The city's reason: {row['response_notes']}" if row["status"] == "denied" else row["response_notes"]
    return "The city did not write down a reason. You can ask for one." if row["status"] == "denied" else ""


def email_requester(row: Row, *, conn: Conn) -> str:
    """Tell the requester their request was answered (packet ready, fulfilled or denied). Says whether they were emailed."""
    headline, happened, reason_to_ask = _ANSWERS[row["status"]]
    parts = (
        f"Hello{' ' + row['requester_name'] if row['requester_name'] else ''},",
        f"{happened} ({row['request_number']}: {row['subject']}).",
        _explanation(row),
        _next_step(conn, row, reason_to_ask),
    )
    sent = mail.send_direct_email(
        [row["requester_email"]],
        f"[DocketHall] Public Records Request {row['request_number']} — {headline}",
        "\n\n".join(part for part in parts if part),
        link_path=f"/#records/{row['request_number']}",
        conn=conn,
    )
    return was_told(row["requester_email"], sent)


def _ask_to_deny(conn: Conn, row: Row) -> None:
    ask_first(
        "deny_request", f"Deny records request {row['request_number']}?", button="Deny Request", danger=True,
        because=[
            f"{row['requester_name'] or 'Somebody who gave no name'} asked for “{row['subject']}”.",
            who_is_told(conn, [row["requester_email"]], "that it is denied"),
            "" if row["response_notes"].strip() else
            "There are no Response Notes, so they are told that no reason was written down. To give one, write it there first.",
        ],
    )


def _require_answer(row: Row) -> None:
    """A fulfilled request hands over a file, or says in writing why there is none."""
    if row["status"] == "fulfilled" and not (row["fulfillment_filename"] or row["response_notes"].strip()):
        raise field_error(
            "Upload the response file first, or explain in Response Notes why there is none, "
            "such as no matching records or records handed over another way.",
            "response_notes",
        )


def _require_due_after_received(conn: Conn, due_date: str, locked: Row) -> None:
    """Refuse a new due date before the day the request came in. One saved earlier does not stop other changes."""
    received = locked["created_at"].astimezone(city_timezone(conn)).date()
    if due_date and due_date != locked["due_date"] and due_date < received.isoformat():
        raise field_error(f"The request came in on {in_words(received)}. Choose that day or a later one.", "due_date")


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
        if due_date is not None:
            _require_due_after_received(conn, due_date, locked)
        prev_status = (locked["status"] or "").strip().lower()
        row = change_request(conn, req_id, {name: value for name, value in changes.items() if value is not None})
        if norm_status is not None or body.response_notes is not None:
            _require_answer(row)
        told = ""
        if norm_status != prev_status and norm_status in ("ready", "fulfilled", "denied"):
            if norm_status == "denied":
                _ask_to_deny(conn, row)
            told = email_requester(row, conn=conn)
    record_audit(user["username"], "records.foia_update", "public_records_requests", req_id, f"Updated {row['request_number']} -> {in_sentence('records_request_status', row['status'])}")
    return {**request_answer(row), "told": told}


def requests_as_csv(username: str) -> Response:
    """Every request as a spreadsheet, newest first."""
    with pool.connection() as conn:
        rows, cut = rows_that_fit(matching_requests(conn, status="", words="", limit=MOST_ROWS + 1, offset=0))
    lines: list[list] = [["Request #", "Requester", "Email", "Subject", "Assigned To", "Due Date", "Status", "Phone"]]
    for r in rows:
        lines.append([
            r["request_number"], r["requester_name"], r["requester_email"], r["subject"], r["assigned_to"],
            r["due_date"], words_for("records_request_status", r["status"]), r["requester_phone"],
        ])
    return csv_download("foia-requests.csv", lines, cut_short=cut, log=Downloaded(
        username, "records.foia_export", "public_records_requests", "", f"Exported {len(rows)} records request(s) as CSV",
    ))


def remove_request(req_id: int, user: dict) -> None:
    require_not_demo_mode("Deleting FOIA requests")
    with pool.connection() as conn:
        row = delete_request_row(conn, req_id)
        if not row:
            raise HTTPException(status_code=404, detail="Records request not found")
        ask_to_delete(f"records request {row['request_number']}", because=[
            "Its answer file is deleted too." if row["fulfillment_object_key"] else "",
            "" if row["status"] in ("fulfilled", "denied") else
            f"It is not answered yet, and an answer is due by {in_words(row['due_date'])}. The requester is not told.",
        ])
    remove_unused_files([row["fulfillment_object_key"]])
    record_audit(user["username"], "records.foia_delete", "public_records_requests", req_id, f"Deleted {row['request_number']}")
