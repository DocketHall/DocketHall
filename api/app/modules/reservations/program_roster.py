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

"""What staff see and change about the people registered for a program."""
from __future__ import annotations


import re

from fastapi import HTTPException, Response

from ...csv_utils import Downloaded, csv_download
from ...db import pool
from ...money import parse_fee_cents
from ...payment_receipts import email_payment_receipt
from ...rows import Conn, Cursor, Row
from . import program_queries as queries
from .program_mail import Promotion, email_promotions
from .program_models import RegistrationPatch
from .program_places import promote_waitlist, sweep_expired_holds
from .program_registration import registration_dict

_CSV_COLUMNS = {
    "registration_number": "Registration #", "participant_name": "Participant", "participant_age": "Age",
    "guardian_name": "Guardian", "contact_email": "Email", "contact_phone": "Phone",
    "emergency_contact": "Emergency Contact", "status": "Status", "fee_amount": "Fee",
    "payment_status": "Payment Status", "notes": "Notes",
}


def list_registrations(program_id: int, limit: int, offset: int) -> list[dict]:
    sweep_expired_holds()
    with pool.connection() as conn:
        if queries.program_title(conn, program_id) is None:
            raise HTTPException(status_code=404, detail="Program not found")
        return [registration_dict(r, program=r) for r in queries.registrations_of_program(conn, program_id, limit, offset)]


def roster_csv(program_id: int, username: str) -> Response:
    """The roster of a program as a spreadsheet."""
    with pool.connection() as conn:
        title = queries.program_title(conn, program_id)
        if title is None:
            raise HTTPException(status_code=404, detail="Program not found")
        rows = queries.roster(conn, program_id)
    lines: list[list] = [[*_CSV_COLUMNS.values(), "Registered At"]]
    for r in rows:
        lines.append([*(r[column] for column in _CSV_COLUMNS), r["created_at"].isoformat()])
    safe_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", title).strip("_") or f"program_{program_id}"
    return csv_download(f"{safe_slug}_roster.csv", lines, log=Downloaded(
        username, "calendar.program_roster_export", "recreation_programs", str(program_id), f"Exported roster CSV ({len(rows)} row(s)) for '{title}'",
    ))


def _lock_registration(conn: Conn, registration_id: int) -> tuple[Row, str]:
    """The registration's program and its status, both locked: the program first, as when someone registers."""
    program_id = queries.program_of_registration(conn, registration_id)
    program = queries.lock_program(conn, program_id) if program_id is not None else None
    status = queries.lock_registration_status(conn, registration_id) if program else None
    if program is None or status is None:
        raise HTTPException(status_code=404, detail="Registration not found")
    return program, status


def _require_open_place(conn: Conn, program: Row) -> None:
    if program["capacity"] and queries.count_registrations(conn, program["id"], "confirmed") >= program["capacity"]:
        raise HTTPException(status_code=409, detail="Program is already at capacity")


def update_registration(registration_id: int, body: RegistrationPatch) -> dict:
    """Save the changes. When a place opens, the first on the waitlist gets it and their number is added to the answer."""
    changes = body.model_dump(exclude_none=True)
    if body.staff_notes is not None:
        changes["staff_notes"] = body.staff_notes.strip()
    # A spot staff confirm, or whose fee they settle, no longer expires.
    keep_place = body.status == "confirmed" or body.payment_status in ("paid", "waived")
    promoted: list[Promotion] = []
    with pool.connection() as conn, conn.transaction():
        program, old_status = _lock_registration(conn, registration_id)
        if body.status == "confirmed" and old_status != "confirmed":
            _require_open_place(conn, program)
        was_paid = queries.registration_is_paid(conn, registration_id)
        row = queries.update_registration(conn, registration_id, changes, keep_place=keep_place)
        if body.payment_status == "paid" and not was_paid:
            email_payment_receipt(
                conn, row["contact_email"], f"program registration {row['registration_number']}",
                parse_fee_cents(row["fee_amount"]),
            )
        lost_place = old_status == "confirmed" and body.status in ("cancelled", "waitlisted")
        if lost_place and program["status"] != "cancelled":
            promoted = promote_waitlist(conn, program, limit=1, passing_over=registration_id)
        email_promotions(conn, promoted, program)
    result = registration_dict(row)
    if promoted:
        result["promoted_registration_number"] = promoted[0].number
    return result


def program_registration_items(cur: Cursor) -> list[dict]:
    """Recent program registrations, for the notification bell."""
    return [
        {
            "key": f"program-reg-{r['id']}",
            "category": "calendar",
            "badge": "Program Reg",
            "severity": "action",
            "title": f"{r['registration_number']} · {r['title']}",
            "detail": f"{r['participant_name']} ({r['status']})",
            "route": "#calendar-manage/programs",
            "created_at": r["created_at"].isoformat(),
        }
        for r in queries.recent_registrations(cur)
    ]
