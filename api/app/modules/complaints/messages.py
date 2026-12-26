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

"""Messages between staff and the person who complained, and notes staff keep to themselves."""
from __future__ import annotations

from fastapi import HTTPException, Request

from ...rate_limit import check_public_confirm_email_rate_limit
from ... import mail
from ...auth.roles import has_permission
from ...db import pool
from ...mail import send_notification_email
from ...rows import Conn, Row
from . import queries
from .case_view import (
    MESSAGE_ACTIVITY_NOTE,
    fetch_activity,
    fetch_docs,
    fetch_messages,
    load_staff_case,
    serialize_private,
)
from .models import ComplaintMessageIn

MAX_PUBLIC_COMPLAINT_MESSAGES = 50
_TERMINAL_COMPLAINT_STATUSES = frozenset({"resolved", "dismissed"})


def _check_resident(conn: Conn, row: Row, user: dict) -> None:
    """Residents write only on their own open complaints, and only so often."""
    if row["complainant_user_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="Access denied")
    if (row["status"] or "").strip().lower() in _TERMINAL_COMPLAINT_STATUSES:
        raise HTTPException(status_code=409, detail="Cannot post messages on a closed complaint")
    if queries.count_messages(conn, row["id"]) >= MAX_PUBLIC_COMPLAINT_MESSAGES:
        raise HTTPException(
            status_code=429,
            detail=f"Maximum number of messages per complaint reached ({MAX_PUBLIC_COMPLAINT_MESSAGES})",
        )


def _resident_case(conn: Conn, row: Row, user: dict) -> dict:
    return serialize_private(
        row,
        docs=fetch_docs(
            conn, row["id"], include_confidential=has_permission(user, "complaints.view_private"),
            include_pending=True, own_uploader=user["username"],
        ),
        activity=fetch_activity(conn, row["id"], include_internal=False),
        messages=fetch_messages(
            conn, row["id"], include_internal=False, include_sender=False,
            complainant_username=row["complainant_username"] or "",
        ),
        include_internal=False,
    )


def complaint_link(row: Row) -> str:
    """Where the person who filed reads this complaint: their own reports, or its entry in the public log."""
    if row["complainant_user_id"]:
        return f"/app#my-complaints/{row['id']}"
    return f"/#complaints/{row['complaint_number']}"


def _tell_complainant(conn: Conn, row: Row, text: str, request: Request) -> None:
    email = (row["complainant_email"] or "").strip()
    if not email and row["complainant_user_id"]:
        email = queries.account_email(conn, row["complainant_user_id"])
    # Only the account that filed it can write back here, and only while the case is open.
    can_reply = row["complainant_user_id"] and row["status"] not in _TERMINAL_COMPLAINT_STATUSES
    reply = "open your complaint and send a message" if can_reply else "contact City Hall and give this number"
    if "@" in email:
        mail.send_direct_email(
            [email],
            f"[DocketHall] Update on Complaint {row['complaint_number']}",
            f"City staff posted an update regarding complaint {row['complaint_number']}:\n\n{text}\n\nTo reply, {reply}.",
            link_path=complaint_link(row),
            request=request,
            conn=conn,
        )


def _tell_staff(conn: Conn, row: Row, text: str, request: Request) -> None:
    send_notification_email(
        "complaints_submitted",
        f"[DocketHall] Resident Reply on Complaint {row['complaint_number']}",
        f"The complainant posted a reply on complaint {row['complaint_number']}:\n\n{text}",
        link_path=f"/app#complaints-manage/{row['id']}",
        request=request,
        conn=conn,
    )


def post_message(complaint_id: int, body: ComplaintMessageIn, user: dict, request: Request) -> dict:
    text = body.body.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Message text is required")
    is_mgr = has_permission(user, "complaints.manage")
    internal = bool(body.is_internal and is_mgr)

    with pool.connection() as conn, conn.transaction():
        row = queries.case_row(conn, complaint_id, lock=True)
        if not row:
            raise HTTPException(status_code=404, detail="Complaint not found")
        if not is_mgr:
            _check_resident(conn, row, user)
        queries.add_message(conn, complaint_id, user, text, is_internal=internal)
        # A closed case that people still write on is not old, so retention must not delete it.
        queries.touch_case(conn, complaint_id)
        queries.add_activity(
            conn, complaint_id, "internal_note" if internal else "message", user["username"],
            "Internal note added" if internal else MESSAGE_ACTIVITY_NOTE, is_internal=internal,
        )
        if not is_mgr:
            case = _resident_case(conn, row, user)
            _tell_staff(conn, row, text, request)
            return case
        case = load_staff_case(conn, complaint_id, has_permission(user, "complaints.view_private"), row=row)
        if not internal and user["id"] != row["complainant_user_id"]:
            _tell_complainant(conn, row, text, request)
        return case


def confirm_receipt(
    conn: Conn, email: str, subject: str, body: str, link_path: str, request: Request | None, *, purpose: str
) -> bool:
    """Send the number of what was just sent in to the address given with it.

    Anyone can type someone else's address, so this repeats nothing that was typed and is limited for each address.
    True when that limit held the message back, so that the screen can say so.
    """
    if "@" not in email:
        return False
    if not check_public_confirm_email_rate_limit(email, purpose):
        return True
    mail.send_direct_email([email], subject, body, link_path=link_path, request=request, conn=conn)
    return False

