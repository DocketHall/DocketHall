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

"""Facility reservations once they are made: looking one up, and what staff do with them."""
from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from fastapi import Request

from ...messages.told import was_told, who_is_told
from ...refusals import Conflict, NotFound, Refusal
from ...saving.ask_first import ask_first, ask_to_delete
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...values.civic_time import city_today, is_federal_holiday
from ...values.dates import day_text, in_words
from ...db import pool
from ...values.field_errors import field_error
from ...limits.lookup_guard import NumberGuard
from ...payments.payment_receipts import ask_to_settle, email_payment_receipt
from ...registry.notification_items import ActionItem, Bell
from ...db.rows import Conn, Row, require_row
from ...saving.writes import NOW
from . import queries
from .booking_fees import booked_fee
from .city_use import gathering_during, hours_overlap, unplaced_meetings, when_text
from .models import ReservationPatch
from .reservation_mail import tell_new_status
from .reservation_rules import find_reservation_conflict
from ...text.words import in_sentence

_NUMBERS = NumberGuard("reservations", r"RES-[0-9]{4}-[0-9]{4,}-[0-9A-F]{8}")


def reservation_dict(r: Row) -> dict:
    return {
        "id": r["id"],
        "reservation_number": r["reservation_number"],
        "facility_id": r["facility_id"],
        "facility_name": r["facility_name"],
        "event_date": r["event_date"].isoformat() if r["event_date"] else None,
        "rental_mode": r["rental_mode"] or "full_day",
        "start_time": r["start_time"] or "",
        "end_time": r["end_time"] or "",
        "event_title": r["event_title"],
        "requester_name": r["requester_name"],
        "requester_email": r["requester_email"],
        "requester_phone": r["requester_phone"],
        "notes": r["notes"],
        **booked_fee(r),
        "payment_status": r["payment_status"],
        "status": r["status"],
        "staff_notes": r["staff_notes"],
        "reviewed_by": r["reviewed_by"],
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        "contact_verified": bool(r["contact_verified"]),
        "approved_before_end": r["approved_before_end"],
        "deposit_returned_cents": r["deposit_returned_cents"],
        "deposit_settled_on": day_text(r["deposit_settled_on"]),
        "deposit_reference": r["deposit_reference"],
        "deposit_kept_reason": r["deposit_kept_reason"],
        "agreed_at": r["agreed_at"].isoformat() if r["agreed_at"] else None,
    }


def _read(number: str) -> Row | None:
    with pool.connection() as conn:
        return queries.reservation_by_number(conn, number)


def look_up(typed: str, request: Request) -> dict:
    """A reservation by its number, without names, contacts or notes."""
    if not typed.strip():
        raise Refusal("Reservation number is required")
    row = _NUMBERS.find(typed, request, _read)
    if not row:
        raise NotFound("Reservation not found")
    fee = booked_fee(row)
    return {
        "id": row["id"],
        "reservation_number": row["reservation_number"],
        "facility_name": row["facility_name"],
        "event_date": row["event_date"].isoformat() if row["event_date"] else "",
        "rental_mode": row["rental_mode"] or "full_day",
        "start_time": row["start_time"] or "",
        "end_time": row["end_time"] or "",
        "event_title": row["event_title"] or "",
        "fee_text": fee["fee_text"],
        "total_cents": fee["total_cents"],
        "payment_status": row["payment_status"] or "unpaid",
        "status": row["status"] or "pending",
    }


def list_reservations(status: str, limit: int, offset: int) -> list[dict]:
    with pool.connection() as conn:
        rows = queries.list_reservations(conn, "" if status == "all" else status, limit, offset)
        today = city_today(conn)
        return [{**reservation_dict(r), **_warnings(conn, r, today)} for r in rows]


def accepted_agreement(reservation_id: int) -> dict:
    """What the renter accepted, and when."""
    with pool.connection() as conn:
        row = queries.accepted_agreement(conn, reservation_id)
    if not row:
        raise NotFound("No accepted rental agreement is stored for this reservation")
    return {**row, "agreed_at": row["agreed_at"].isoformat()}


def _warnings(conn: Conn, row: Row, today: date) -> dict:
    """What staff should know before they approve."""
    return {
        "city_conflict": _city_overlap(conn, row, today),
        "holiday_note": _holiday_note(row, today),
        "other_requests": other_requests(conn, row, today),
    }


def other_requests(conn: Conn, row: Row, today: date) -> str:
    """For staff: who else waits for this time, so they choose between them. Nothing once this one is decided."""
    if row["status"] not in ("unconfirmed", "pending") or row["event_date"] < today:
        return ""
    names = [
        f"{other['reservation_number']} (sent {'earlier' if other['id'] < row['id'] else 'later'})"
        for other in queries.pending_on(conn, row["facility_id"], row["event_date"], row["id"])
        if hours_overlap(row, other)
    ]
    if not names:
        return ""
    if len(names) == 1:
        return f"{names[0]} also asks for this time."
    return f"{', '.join(names[:-1])} and {names[-1]} also ask for this time."


def is_open(row: Row | dict, today: date) -> bool:
    """Whether somebody still counts on it: it was neither declined nor cancelled, and its day has not passed."""
    return row["status"] in ("unconfirmed", "pending", "approved") and row["event_date"] >= today


def _holiday_note(row: Row, today: date) -> str:
    """Staff may still approve: a city may well rent on a holiday, though its offices are closed."""
    day = row["event_date"]
    if not is_open(row, today) or not is_federal_holiday(day):
        return ""
    return "That day is a federal holiday, when city offices may be closed."


def _city_overlap(conn: Conn, row: Row | dict, today: date) -> str:
    """For staff: the meeting or event that a request or booking still to come collides with, as when it was added later.

    A meeting with no place set may be in this facility, so it is named for every request that day.
    """
    if not is_open(row, today):
        return ""
    name = queries.facility_name(conn, row["facility_id"])
    gathering = gathering_during(conn, name, row["event_date"], row["rental_mode"], row["start_time"], row["end_time"])
    if gathering:
        return f"Overlaps “{gathering.title}”{when_text(gathering)}"
    meetings = unplaced_meetings(conn, row["event_date"], row["event_date"])
    if not meetings:
        return ""
    return (
        f"“{meetings[0].title}” meets that day{when_text(meetings[0])}, and no Meeting Location is set. "
        "Check where it meets, and set the Meeting Location in the agenda preferences."
    )


def _lock(conn: Conn, reservation_id: int, *, with_facility: bool) -> Row:
    """Lock the reservation, after its facility when that is needed too."""
    if with_facility:
        facility_id = queries.facility_of_reservation(conn, reservation_id)
        if facility_id is None:
            raise NotFound("Reservation not found")
        queries.lock_facility(conn, facility_id)
    row = queries.lock_reservation(conn, reservation_id)
    if not row:
        raise NotFound("Reservation not found")
    return row


# What staff may change each status to.
_NEXT_STATUSES = {
    "unconfirmed": ("approved", "declined", "cancelled"),
    "pending": ("approved", "declined", "cancelled"),
    "approved": ("cancelled",),
    "declined": ("restored",),
    "cancelled": ("restored",),
}


def _next_status(row: Row, chosen: str) -> str:
    """The status to store for what staff chose, or a refusal."""
    before = row["status"]
    if chosen != before and chosen not in _NEXT_STATUSES[before]:
        if before in ("declined", "cancelled"):
            raise Conflict(f"This reservation was {before}. Restore it before you change its status.")
        raise Conflict(f"This reservation is {before}, so it cannot be {chosen}.")
    if chosen == "restored":
        return "approved" if row["approved_before_end"] else "pending"
    return chosen


def _require_no_conflict(conn: Conn, row: Row, *, restoring: bool) -> None:
    """While this one was off the calendar, someone else may have asked for the time, and that request holds it."""
    conflict = find_reservation_conflict(
        conn, row["facility_id"], row["event_date"], row["rental_mode"], row["start_time"], row["end_time"],
        exclude_id=row["id"], include_pending=restoring,
    )
    if conflict:
        raise Conflict(f"Cannot {'restore' if restoring else 'approve'}: {row['facility_name']} {conflict[1]}")


def _status_changes(before: str, after: str) -> dict:
    # A decision by staff ends the emailed link.
    changes: dict = {"status": after, "confirm_token_hash": "", "client_key": ""}
    if after == "approved":
        changes["contact_verified"] = True
    if after != before:
        changes["approved_before_end"] = before == "approved"  # Read only once it is cancelled.
    return changes


def _read_changes(body: ReservationPatch, username: str) -> dict:
    changes = {
        name: value.strip() if name == "staff_notes" else value
        for name, value in body.model_dump(exclude_none=True, exclude={"message_to_renter", "status"}).items()
    }
    return {**changes, "reviewed_by": username, "updated_at": NOW}


def _fee_changes(before: Row, changes: dict) -> dict:
    """What else changes with the amounts staff typed. "Paid" means these were received, so no others may take their place."""
    changed = [name for name in ("fee_cents", "deposit_cents") if changes.get(name, before[name]) != before[name]]
    if not changed:
        return {}
    if before["payment_status"] == "paid":
        raise field_error("This fee is marked paid. Mark it unpaid before you change the amount.", changed[0], status_code=409)
    return {"fee_note": ""}  # It told how the other amount was worked out.


def _ask_before(conn: Conn, row: Row, status: str) -> str:
    """Ask before a reservation ends, or takes a time that something else needs. Returns the reason for the second."""
    number, today = row["reservation_number"], city_today(conn)
    about = f"{row['facility_name']} on {in_words(row['event_date'])}, for {row['requester_name']}."
    if status in ("declined", "cancelled") and status != row["status"]:
        verb = "Decline" if status == "declined" else "Cancel"
        paid = "The fee is marked paid, and this does not refund it." if row["payment_status"] == "paid" else ""
        ask_first(
            "end_reservation", f"{verb} reservation {number}?", button=f"{verb} Reservation", danger=True,
            because=[about, who_is_told(conn, [row["requester_email"]], f"that it is {status}"), paid],
        )
    if status == "approved" != row["status"]:
        as_approved = {**row, "status": "approved"}  # A cancelled one takes the time again too.
        clashes = [note for note in (_city_overlap(conn, as_approved, today), other_requests(conn, row, today)) if note]
        if clashes:
            return ask_first(
                "clash", f"Approve reservation {number} all the same?", because=[about, *clashes], button="Approve",
                reason="Why it is approved all the same",
            )
    return ""


def _tell_renter(conn: Conn, res: dict, message: str, *, moved: bool) -> str:
    """Email a new status with the message staff wrote, or refuse a message that no email would carry. Says who was told."""
    if message and not moved:
        raise field_error("A message to the renter goes out with a new status. Change the status too.", "message_to_renter")
    told = bool(moved and res["requester_email"]) and tell_new_status(res, message=message, conn=conn)
    if message and not told:
        raise field_error(
            "Your message cannot be emailed: there is no email address, or outgoing email is not set up. Contact the renter yourself.",
            "message_to_renter",
        )
    return was_told(res["requester_email"], told) if moved else ""


def edit_reservation(res_id: int, body: ReservationPatch, user: dict) -> dict:
    """Change a facility reservation, and tell the requester of a new status."""
    require_not_demo_mode("Updating reservations")
    approving = body.status == "approved"
    message = body.message_to_renter.strip()
    with pool.connection() as conn, conn.transaction():
        before = _lock(conn, res_id, with_facility=body.status in ("approved", "restored"))
        changes = _read_changes(body, user["username"])
        if body.status:
            changes |= _status_changes(before["status"], _next_status(before, body.status))
        if body.status in ("approved", "restored"):
            _require_no_conflict(conn, before, restoring=body.status == "restored")
        why = _ask_before(conn, before, changes.get("status", ""))
        changes |= _fee_changes(before, changes)
        if before["deposit_returned_cents"] is not None and changes.get("payment_status", "paid") != "paid":
            raise Conflict("It is recorded what became of the deposit. Undo that before you mark the fee as not paid.")
        saved = require_row(queries.update_reservation(conn, res_id, changes))
        updated = reservation_dict(saved)
        ask_to_settle(
            conn, f"reservation {updated['reservation_number']}", before["payment_status"], body.payment_status,
            updated["total_cents"], updated["requester_email"],
        )
        receipt_told = ""
        if body.payment_status == "paid" and before["payment_status"] != "paid":
            receipt_told = email_payment_receipt(
                conn, updated["requester_email"], f"reservation {updated['reservation_number']}",
                updated["total_cents"],
            )
        updated["told"] = _tell_renter(conn, updated, message, moved=updated["status"] != before["status"]) or receipt_told
        if approving:
            today = city_today(conn)
            # Read from before the approval: these are the requests that now lose the time.
            updated |= {**_warnings(conn, saved, today), "other_requests": other_requests(conn, before, today)}
        record_audit(
            user["username"],
            "calendar.reservation_update",
            "facility_reservations",
            str(res_id),
            f"Updated reservation {updated['reservation_number']} ({in_sentence('reservation_status', updated['status'])}, {in_sentence('payment_status', updated['payment_status'])})"
            + (f"; told the renter: {message}" if message else "")
            + (f"; approved over a clash: {why}" if why else ""),
            conn=conn,
        )
    return updated


def delete_reservation(reservation_id: int, actor: str) -> str:
    """Delete a reservation that is not paid, and tell whoever still counted on it. Returns its number."""
    with pool.connection() as conn, conn.transaction():
        row = _lock(conn, reservation_id, with_facility=False)
        if (row["payment_status"] or "").lower() == "paid":
            raise Conflict("Cannot delete a paid reservation")
        number = row["reservation_number"]
        open_still = is_open(row, city_today(conn))
        ask_to_delete(f"reservation {number}", because=[
            f"{row['facility_name']} on {in_words(row['event_date'])}, for {row['requester_name']}.",
            who_is_told(conn, [row["requester_email"]], "that it is cancelled") if open_still else "",
        ])
        if open_still:
            tell_cancelled(conn, [row])
        queries.delete_reservation(conn, reservation_id)
        record_audit(actor, "calendar.reservation_delete", "facility_reservations", reservation_id, f"Deleted reservation {number}", conn=conn)
    return number


def tell_cancelled(conn: Conn, rows: Sequence[Row]) -> None:
    """Tell the people whose reservations are deleted, before they are."""
    for row in rows:
        tell_new_status({**reservation_dict(row), "status": "cancelled"}, conn=conn)


def reservation_request_items(bell: Bell) -> list[ActionItem]:
    """Facility reservations waiting for approval, for the notification bell."""
    items: list[ActionItem] = []
    for r in queries.newest_requests(bell):
        items.append({
            "key": f"reservation-{r['id']}",
            "category": "calendar",
            "badge": "Reservation",
            "severity": "standard",
            "title": f"{r['reservation_number']} · {r['facility_name'] or 'Facility'} ({in_words(r['event_date'])})",
            "detail": f"Requested by {r['requester_name']}" + (f" for {r['event_title']}" if r["event_title"] else ""),
            "route": "#calendar-manage/reservations",
            "created_at": r["created_at"].isoformat() if r["created_at"] else "",
        })
    return items
