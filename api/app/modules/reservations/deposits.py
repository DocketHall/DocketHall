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
"""What became of the deposit of a rental: given back, or kept in part or whole, and why.

Staff give the money back themselves. This records it, so that the renter, the ledger and the next clerk know.
"""
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...db import pool
from ...db.rows import Conn, Row, require_row
from ...messages.mail import send_direct_email
from ...messages.told import was_told, who_is_told
from ...refusals import Conflict, NotFound
from ...saving.ask_first import ask_first
from ...saving.writes import NOW
from ...values.civic_time import city_today
from ...values.field_errors import field_error
from ...values.money import format_cents
from . import queries
from .models import DepositIn
from .reservation_mail import reservation_when
from .reservations import reservation_dict


def _lock(conn: Conn, reservation_id: int) -> Row:
    row = queries.lock_reservation(conn, reservation_id)
    if not row:
        raise NotFound("Reservation not found")
    return row


def _checked(conn: Conn, row: Row, body: DepositIn) -> dict:
    """The columns to store, or a refusal."""
    if row["payment_status"] != "paid" or not row["deposit_cents"]:
        raise Conflict("No deposit was paid for this reservation")
    if row["deposit_returned_cents"] is not None:
        raise Conflict("It is already recorded what became of this deposit. Undo that first.")
    reference, reason, today = body.reference.strip(), body.kept_reason.strip(), city_today(conn)
    if body.returned_cents > row["deposit_cents"]:
        raise field_error(f"The deposit was {format_cents(row['deposit_cents'])}, so no more than that can be given back", "returned_cents")
    if body.returned_cents and not reference:
        raise field_error("Enter the check number or receipt of what you gave back", "reference")
    if body.returned_cents < row["deposit_cents"] and not reason:
        raise field_error("Write why the city keeps some of the deposit", "kept_reason")
    if body.settled_on and body.settled_on > today:
        raise field_error("Enter today or an earlier day", "settled_on")
    return {
        "deposit_returned_cents": body.returned_cents,
        "deposit_settled_on": body.settled_on or today,
        "deposit_reference": reference if body.returned_cents else "",
        "deposit_kept_reason": reason if body.returned_cents < row["deposit_cents"] else "",
        "updated_at": NOW,
    }


def _what_happened(row: Row, settled: dict | Row) -> str:
    """Such as "$150.00 of the $200.00 deposit was given back, and the city kept $50.00"."""
    returned, deposit = settled["deposit_returned_cents"], row["deposit_cents"]
    if returned == deposit:
        return f"The {format_cents(deposit)} deposit was given back"
    if not returned:
        return f"The city kept the {format_cents(deposit)} deposit"
    return f"{format_cents(returned)} of the {format_cents(deposit)} deposit was given back, and the city kept {format_cents(deposit - returned)}"


def _tell(conn: Conn, res: dict, happened: str) -> str:
    """Email the renter. Says who was told."""
    given = f" Check or receipt number: {res['deposit_reference']}." if res["deposit_reference"] else ""
    kept = f"\n\nWhy the city kept money: {res['deposit_kept_reason']}" if res["deposit_kept_reason"] else ""
    return was_told(res["requester_email"], send_direct_email(
        [res["requester_email"]],
        f"Deposit for reservation {res['reservation_number']}",
        f"This is about the deposit for your rental of {res['facility_name']} on {reservation_when(res)}.\n\n"
        f"{happened}.{given}{kept}\n\nIf you have a question, contact City Hall.",
        conn=conn,
    ))


def settle(reservation_id: int, body: DepositIn, actor: str) -> dict:
    """Record what became of a deposit, and tell the renter."""
    require_not_demo_mode("Recording deposits")
    with pool.connection() as conn, conn.transaction():
        row = _lock(conn, reservation_id)
        settled = _checked(conn, row, body)
        number, happened = row["reservation_number"], _what_happened(row, settled)
        ask_first(
            "settle_deposit", f"Record the deposit of reservation {number}?", button="Record deposit",
            because=[
                f"{happened}.",
                f"Why: {settled['deposit_kept_reason']}" if settled["deposit_kept_reason"] else "",
                "DocketHall moves no money." if body.returned_cents else "",
                who_is_told(conn, [row["requester_email"]]),
            ],
        )
        saved = reservation_dict(require_row(queries.update_reservation(conn, reservation_id, settled)))
        record_audit(
            actor, "calendar.reservation_deposit", "facility_reservations", str(reservation_id),
            f"{number}: {happened}" + (f": {settled['deposit_kept_reason']}" if settled["deposit_kept_reason"] else ""), conn=conn,
        )
        return {**saved, "told": _tell(conn, saved, happened)}


def undo(reservation_id: int, actor: str) -> dict:
    """Take back what was recorded by mistake. The renter is not told: what to say depends on the mistake."""
    require_not_demo_mode("Recording deposits")
    with pool.connection() as conn, conn.transaction():
        row = _lock(conn, reservation_id)
        if row["deposit_returned_cents"] is None:
            raise Conflict("Nothing is recorded about this deposit")
        number = row["reservation_number"]
        ask_first(
            "undo_deposit", f"Undo what is recorded about the deposit of reservation {number}?", button="Undo",
            because=[f"It says: {_what_happened(row, row)}.", "No email is sent. If the renter was told something wrong, let them know."],
        )
        saved = queries.update_reservation(conn, reservation_id, {
            "deposit_returned_cents": None, "deposit_settled_on": None, "deposit_reference": "", "deposit_kept_reason": "", "updated_at": NOW,
        })
        record_audit(
            actor, "calendar.reservation_deposit_undo", "facility_reservations", str(reservation_id),
            f"{number}: no longer recorded that {_what_happened(row, row)}", conn=conn,
        )
        return reservation_dict(require_row(saved))
