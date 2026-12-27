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

"""Places in a program: how long one is held, when it is released, and who gets it from the waitlist.

Callers hold the row lock on the program, so that two requests never give away the same place.
"""
from __future__ import annotations

import hashlib
import secrets

from ...stand_ins import SYSTEM
from ...audit import record_audit
from ...civic_time import city_today
from ...db import pool
from ...money import parse_fee_cents
from ...rows import Conn, Row
from . import program_queries as queries
from .program_mail import Promotion, email_new_status, email_promotions

# How long an unpaid or unconfirmed spot is held, and how long for a free spot confirmed by email.
HOLD_DAYS = 7
EMAIL_CONFIRM_DAYS = 3
# How long a place, or a turn on the waitlist, is kept for somebody who has not yet opened the emailed link.
UNCONFIRMED_DAYS = 1


def is_current(conn: Conn, program: Row) -> bool:
    """Whether a place in it still means something: it was not cancelled, and is not over."""
    return program["status"] != "cancelled" and (program["end_date"] or program["start_date"]) >= city_today(conn)


def new_token() -> str:
    """What an emailed link carries to confirm a place. Only its hash is stored."""
    return secrets.token_urlsafe(24)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest() if token else ""


def hold_until(registration: Row) -> str | None:
    """When the place is released, or None when it is not held."""
    expires_at = registration["hold_expires_at"]
    if not expires_at or registration["status"] != "confirmed" or registration["payment_status"] == "paid":
        return None
    return expires_at.isoformat()


def release_expired_holds(conn: Conn, program: Row) -> list[Promotion]:
    """Release spots and waitlist turns whose time ran out, then fill them from the waitlist. Returns the promotions to email."""
    expired = queries.cancel_expired_holds(conn, program["id"])
    for r in expired:
        record_audit(
            SYSTEM, "calendar.registration_expire", "program_registrations", str(r["id"]),
            f"Released unconfirmed registration {r['registration_number']}", conn=conn,
        )
        if r["contact_verified"]:  # An address that nobody confirmed gets no more email.
            email_new_status(conn, r, program, why="It was not paid or confirmed in time.")
    return promote_waitlist(conn, program) if expired else []


def reopen(conn: Conn, program: Row) -> tuple[list[Promotion], list[Row]]:
    """Fill the places of a program that was cancelled, now that it runs after all. Nobody moved up in the meantime.

    Nobody could pay or was to pay while it was cancelled, so held places get their whole time again.
    Returns the promotions to email, and the others who have a place or a turn on the waitlist.
    """
    queries.renew_holds(conn, program["id"], HOLD_DAYS)
    promoted = release_expired_holds(conn, program) + promote_waitlist(conn, program)
    numbers = {p.number for p in promoted}
    return promoted, [r for r in queries.active_registrants(conn, program["id"]) if r["registration_number"] not in numbers]


def sweep_expired_holds() -> None:
    """Release expired holds in every current program. Runs when programs or rosters are listed."""
    with pool.connection() as conn:
        due = queries.programs_with_expired_holds(conn, city_today(conn))
    for program_id in due:
        with pool.connection() as conn, conn.transaction():
            # Another request that holds the lock is already releasing this program's spots.
            program = queries.lock_program(conn, program_id, skip_locked=True)
            if program:
                email_promotions(conn, release_expired_holds(conn, program), program)


def _open_places(conn: Conn, program: Row) -> int | None:
    """How many places nobody has, or None when the program has no limit."""
    if not program["capacity"]:
        return None
    return max(0, program["capacity"] - queries.count_registrations(conn, program["id"], "confirmed"))


def promote_waitlist(conn: Conn, program: Row, limit: int | None = None, passing_over: int | None = None) -> list[Promotion]:
    """Give open spots to the earliest waitlisted participants, at most `limit` of them.

    `passing_over` is the ID of a registration that gets none, because staff just took its place away.

    A spot that is neither paid nor confirmed is held for a limited time, and only briefly for somebody who has not
    opened the emailed link. Returns the promotions to email.
    """
    bounds = [n for n in (_open_places(conn, program), limit) if n is not None]
    waiting = queries.lock_waitlist(conn, program["id"], min(bounds, default=None), passing_over)
    return [_promote(conn, registration) for registration in waiting]


def _promote(conn: Conn, registration: Row) -> Promotion:
    email = registration["contact_email"].strip()
    held = registration["confirmed_at"] is None and registration["payment_status"] != "paid"
    unconfirmed = held and registration["confirm_expires_at"] is not None
    hold_days = (UNCONFIRMED_DAYS if unconfirmed else HOLD_DAYS) if held else None
    token = new_token() if held and email and (unconfirmed or parse_fee_cents(registration["fee_amount"]) == 0) else ""
    queries.give_place(
        conn, registration["id"], token_hash=hash_token(token), hold_days=hold_days,
        confirm_days=UNCONFIRMED_DAYS if unconfirmed else None,
    )
    # What was typed is only repeated to an address whose owner has confirmed it.
    participant = registration["participant_name"] if registration["contact_verified"] else ""
    return Promotion(registration["registration_number"], participant, email, registration["fee_amount"], registration["payment_status"], hold_days, token)
