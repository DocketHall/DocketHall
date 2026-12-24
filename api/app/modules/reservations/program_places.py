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

from ...audit import record_audit
from ...civic_time import city_today
from ...db import pool
from ...money import parse_fee_cents
from ...rows import Conn, Row
from . import program_queries as queries
from .program_mail import Promotion, email_promotions

# How long an unpaid or unconfirmed spot is held, and how long for a free spot confirmed by email.
HOLD_DAYS = 7
EMAIL_CONFIRM_DAYS = 3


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
    """Release spots whose hold ran out, then fill them from the waitlist. Returns the promotions to email."""
    expired = queries.cancel_expired_holds(conn, program["id"])
    for r in expired:
        record_audit(
            "system", "calendar.registration_expire", "program_registrations", str(r["id"]),
            f"Released unconfirmed registration {r['registration_number']}", conn=conn,
        )
    return promote_waitlist(conn, program) if expired else []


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

    A spot that is neither paid nor confirmed is held for a limited time. Returns the promotions to email.
    """
    bounds = [n for n in (_open_places(conn, program), limit) if n is not None]
    waiting = queries.lock_waitlist(conn, program["id"], min(bounds, default=None), passing_over)
    return [_promote(conn, registration) for registration in waiting]


def _promote(conn: Conn, registration: Row) -> Promotion:
    email = registration["contact_email"].strip()
    held = registration["confirmed_at"] is None and registration["payment_status"] != "paid"
    hold_days = HOLD_DAYS if held else None
    token = new_token() if held and email and parse_fee_cents(registration["fee_amount"]) == 0 else ""
    queries.give_place(conn, registration["id"], token_hash=hash_token(token), hold_days=hold_days)
    return Promotion(
        registration["registration_number"], registration["participant_name"], email, registration["fee_amount"], hold_days, token
    )
