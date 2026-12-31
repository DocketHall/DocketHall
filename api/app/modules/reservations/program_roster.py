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
from ...audit import record_audit
from ...values.civic_time import city_timezone
from ...answers.csv_utils import Downloaded, csv_download, csv_moment
from ...messages.told import was_told, who_is_told
from ...saving.ask_first import ask_first
from ...db import pool
from ...values.money import Fee
from ...registry.notification_items import ActionItem, Bell
from ...payments.payment_receipts import ask_to_settle, email_payment_receipt
from ...db.rows import Conn, Row
from . import program_queries as queries
from .links import roster_link
from .program_mail import Promotion, email_new_status, email_promotions
from .program_models import RegistrationPatch
from .program_places import is_current, promote_waitlist, sweep_expired_holds
from .program_registration import registration_dict
from ...text.words import in_sentence, words_for, counted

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


def _cell(registration: Row, column: str) -> object:
    if column == "fee_amount":
        return Fee.of(registration).text
    kind = {"status": "registration_status", "payment_status": "payment_status"}.get(column)
    return words_for(kind, registration[column]) if kind else registration[column]


def roster_csv(program_id: int, username: str) -> Response:
    """The roster of a program as a spreadsheet."""
    with pool.connection() as conn:
        title = queries.program_title(conn, program_id)
        if title is None:
            raise HTTPException(status_code=404, detail="Program not found")
        rows = queries.roster(conn, program_id)
    zone = city_timezone()
    lines: list[list] = [[*_CSV_COLUMNS.values(), "Registered At"]]
    for r in rows:
        lines.append([*(_cell(r, column) for column in _CSV_COLUMNS), csv_moment(r["created_at"], zone)])
    safe_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", title).strip("_") or f"program_{program_id}"
    return csv_download(f"{safe_slug}_roster.csv", lines, log=Downloaded(
        username, "calendar.program_roster_export", "recreation_programs", str(program_id), f"Exported roster CSV ({counted(len(rows), 'row')}) for '{title}'",
    ))


def _lock_registration(conn: Conn, registration_id: int) -> tuple[Row, Row]:
    """The registration and its program, both locked: the program first, as when someone registers."""
    program_id = queries.program_of_registration(conn, registration_id)
    program = queries.lock_program(conn, program_id) if program_id is not None else None
    registration = queries.lock_registration(conn, registration_id) if program else None
    if program is None or registration is None:
        raise HTTPException(status_code=404, detail="Registration not found")
    return program, registration


def _require_open_place(conn: Conn, program: Row) -> None:
    if program["capacity"] and queries.count_registrations(conn, program["id"], "confirmed") >= program["capacity"]:
        raise HTTPException(status_code=409, detail="Program is already at capacity")


_LOSES = {
    "cancelled": ("Cancel the registration of {}?", "Cancel Registration", "that it is cancelled"),
    "waitlisted": ("Move {} to the waitlist?", "Move to Waitlist", "that they are on the waitlist"),
}


def _ask_to_take_away(conn: Conn, registration: Row, program: Row, status: str) -> None:
    """Ask before someone loses their place or their turn."""
    title, button, news = _LOSES[status]
    next_in_line = registration["status"] == "confirmed" and queries.count_registrations(conn, program["id"], "waitlisted")
    ask_first(
        "take_away", title.format(registration["participant_name"]), button=button, danger=True,
        because=[
            f"{registration['registration_number']}, {program['title']}.",
            who_is_told(conn, [registration["contact_email"]], news),
            "The next person on the waitlist gets the place and is emailed at once." if next_in_line else "",
            "The fee is marked paid, and this does not refund it."
            if status == "cancelled" and registration["payment_status"] == "paid" else "",
        ],
    )


def update_registration(registration_id: int, body: RegistrationPatch, actor: str) -> dict:
    """Save the changes. When a place opens, the first on the waitlist gets it and their number is added to the answer."""
    changes = body.model_dump(exclude_none=True)
    if body.staff_notes is not None:
        changes["staff_notes"] = body.staff_notes.strip()
    # A spot staff confirm, or whose fee they settle, no longer expires.
    keep_place = body.status == "confirmed" or body.payment_status in ("paid", "waived")
    promoted: list[Promotion] = []
    told = ""
    with pool.connection() as conn, conn.transaction():
        program, before = _lock_registration(conn, registration_id)
        old_status = before["status"]
        moves = body.status is not None and body.status != old_status and is_current(conn, program)
        if moves and (body.status == "cancelled" or old_status == "confirmed"):
            _ask_to_take_away(conn, before, program, str(body.status))
        if body.status == "confirmed" and old_status != "confirmed":
            _require_open_place(conn, program)
        row = queries.update_registration(conn, registration_id, changes, keep_place=keep_place)
        ask_to_settle(
            conn, f"program registration {row['registration_number']}", before["payment_status"], body.payment_status,
            Fee.of(row).total_cents, row["contact_email"],
        )
        if body.payment_status == "paid" and before["payment_status"] != "paid":
            told = email_payment_receipt(
                conn, row["contact_email"], f"program registration {row['registration_number']}",
                Fee.of(row).total_cents,
            )
        lost_place = old_status == "confirmed" and body.status in ("cancelled", "waitlisted")
        if lost_place and program["status"] != "cancelled":
            promoted = promote_waitlist(conn, program, limit=1, passing_over=registration_id)
        email_promotions(conn, promoted, program)
        if moves:
            told = was_told(row["contact_email"], email_new_status(conn, row, program))
        record_audit(actor, "calendar.registration_update", "program_registrations", registration_id, f"Updated registration #{registration_id}", conn=conn)
    result = {**registration_dict(row), "told": told}
    if promoted:
        result["promoted_registration_number"] = promoted[0].number
    return result


def program_registration_items(bell: Bell) -> list[ActionItem]:
    """Recent program registrations, for the notification bell."""
    return [
        {
            "key": f"program-reg-{r['id']}",
            "category": "calendar",
            "badge": "Program Reg",
            "severity": "standard",
            "title": f"{r['registration_number']} · {r['title']}",
            "detail": f"{r['participant_name']} ({in_sentence('registration_status', r['status'])})",
            "route": roster_link(r["program_id"]),
            "created_at": r["created_at"].isoformat(),
        }
        for r in queries.recent_registrations(bell)
    ]
