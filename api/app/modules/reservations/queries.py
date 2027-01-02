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

"""Facility and reservation queries, shared by the screens and the assistant.

Callers check permission and input, and write their own audit entry.
"""
from __future__ import annotations

from datetime import date
import secrets

from psycopg import sql

from ...registry.notification_items import Bell
from ...text.search_words import each_word
from ...values.civic_time import CITY_TODAY_SQL
from ...db.rows import Conn, Row, require_row, returned_row
from ...saving.writes import NOW, insert_row, update_row

FACILITY_COLS = "id, name, description, daily_fee, hourly_fee, hour_rounding, deposit_amount, capacity, rules, agreement, is_active, sort_order"
RESERVATION_COLS = (
    "id, reservation_number, facility_id, facility_name, event_date, "
    "rental_mode, start_time, end_time, event_title, "
    "requester_name, requester_email, requester_phone, notes, fee_cents, deposit_cents, fee_note, "
    "payment_status, status, staff_notes, reviewed_by, created_at, updated_at, contact_verified, approved_before_end, "
    "deposit_returned_cents, deposit_settled_on, deposit_reference, deposit_kept_reason, agreed_at"
)
_FACILITIES = f"SELECT {FACILITY_COLS} FROM reservable_facilities "
_RESERVATIONS = f"SELECT {RESERVATION_COLS} FROM facility_reservations "
# A deposit that was paid, and nobody said yet what became of it.
_DEPOSIT_HELD = "payment_status = 'paid' AND deposit_cents > 0 AND deposit_returned_cents IS NULL"
# The request an emailed link was sent for, while the link still works.
_LINK_WORKS = "confirm_token_hash = %s AND status = 'unconfirmed' AND confirm_expires_at > now()"


# ------------------------------------------------------------------ facilities


def active_facilities(conn: Conn) -> list[Row]:
    return conn.execute(_FACILITIES + "WHERE is_active = TRUE ORDER BY sort_order ASC, name ASC").fetchall()


def all_facilities(conn: Conn) -> list[Row]:
    return conn.execute(_FACILITIES + "ORDER BY sort_order ASC, name ASC").fetchall()


def active_facility(conn: Conn, facility_id: int) -> Row | None:
    return conn.execute(_FACILITIES + "WHERE id = %s AND is_active", (facility_id,)).fetchone()


def lock_facility(conn: Conn, facility_id: int) -> Row | None:
    return conn.execute(_FACILITIES + "WHERE id = %s FOR UPDATE", (facility_id,)).fetchone()


def insert_facility(conn: Conn, values: dict, returning: str = "id") -> Row:
    return insert_row(conn, "reservable_facilities", values, returning)


def update_facility(conn: Conn, facility_id: int, changes: dict) -> Row | None:
    return update_row(conn, "reservable_facilities", changes, {"id": facility_id}, FACILITY_COLS)


def delete_facility(conn: Conn, facility_id: int) -> None:
    conn.execute("DELETE FROM reservable_facilities WHERE id = %s", (facility_id,))


def has_paid_reservation(conn: Conn, facility_id: int) -> bool:
    return conn.execute(
        "SELECT 1 FROM facility_reservations WHERE facility_id = %s AND LOWER(payment_status) = 'paid' LIMIT 1", (facility_id,)
    ).fetchone() is not None


def reservations_of(conn: Conn, facility_id: int) -> list[Row]:
    """Those staff can see."""
    shown, params = _with_status("")
    return conn.execute(_RESERVATIONS + "WHERE facility_id = %s AND " + shown + " ORDER BY id", (facility_id, *params)).fetchall()


# ------------------------------------------------------------------ reading reservations


def holding_reservations(conn: Conn, start: date, end: date | None = None) -> list[Row]:
    """What holds a place from ``start`` until the day before ``end``, or with no end: the same ones as `reservations_on`."""
    return conn.execute(
        "SELECT id, facility_id, facility_name, event_date, rental_mode, start_time, end_time, status FROM facility_reservations "
        "WHERE (status = 'approved' OR (status = 'pending' AND contact_verified)) AND event_date >= %s AND (%s::date IS NULL OR event_date < %s) "
        "ORDER BY event_date ASC, start_time ASC, id ASC",
        (start, end, end),
    ).fetchall()


def reservations_on(conn: Conn, facility_id: int, day: date, statuses: list[str], exclude_id: int | None = None) -> list[Row]:
    """Those that hold a place that day: approved ones, and requests from someone we know."""
    query = (
        "SELECT id, reservation_number, rental_mode, start_time, end_time FROM facility_reservations "
        "WHERE facility_id = %s AND event_date = %s AND status = ANY(%s) "
        "AND (status = 'approved' OR contact_verified)"
    )
    params: list = [facility_id, day, statuses]
    if exclude_id is not None:
        query += " AND id <> %s"
        params.append(exclude_id)
    return conn.execute(query, tuple(params)).fetchall()


def pending_on(conn: Conn, facility_id: int, day: date, exclude_id: int) -> list[Row]:
    """The other requests that wait for staff that day, first sent first, whether or not we know who sent them."""
    return conn.execute(
        "SELECT id, reservation_number, rental_mode, start_time, end_time FROM facility_reservations "
        "WHERE facility_id = %s AND event_date = %s AND status = 'pending' AND id <> %s ORDER BY id",
        (facility_id, day, exclude_id),
    ).fetchall()


def reservation_by_number(conn: Conn, number: str) -> Row | None:
    """``number`` in capitals."""
    return conn.execute(_RESERVATIONS + "WHERE UPPER(reservation_number) = %s", (number,)).fetchone()


def _with_status(status: str) -> tuple[str, tuple]:
    """The condition for one status, or for all when it is empty, and its parameters.

    "deposit_to_return" is not a status: it lists the rentals that are over, with a deposit that the city still has.
    Requests still waiting for their emailed link are listed only while the link works.
    """
    shown = "(status <> 'unconfirmed' OR confirm_expires_at > now())"
    if status == "deposit_to_return":
        return f"{_DEPOSIT_HELD} AND (event_date < {CITY_TODAY_SQL} OR status IN ('declined', 'cancelled'))", ()
    return (f"status = %s AND {shown}", (status,)) if status else (shown, ())


def list_reservations(conn: Conn, status: str, limit: int, offset: int) -> list[Row]:
    shown, params = _with_status(status)
    return conn.execute(
        _RESERVATIONS + "WHERE " + shown + " ORDER BY event_date ASC, id DESC LIMIT %s OFFSET %s", (*params, limit, offset)
    ).fetchall()


def search_reservations(conn: Conn, text: str, status: str, limit: int = 20) -> list[Row]:
    """Those with these words in the number, facility, title or requester's name, latest date first."""
    shown, params = _with_status(status)
    return conn.execute(
        _RESERVATIONS + "WHERE concat_ws(' ', reservation_number, facility_name, event_title, requester_name) ILIKE ALL(%s) AND " + shown + " ORDER BY event_date DESC, id DESC LIMIT %s",
        (each_word(text), *params, limit),
    ).fetchall()


def newest_requests(bell: Bell) -> list[Row]:
    """Requests waiting for approval, newest first."""
    return bell.rows_waiting(
        "SELECT id, reservation_number, facility_name, event_date, requester_name, event_title, created_at "
        "FROM facility_reservations WHERE status = 'pending' ORDER BY id DESC"
    )


def count_pending_for_facility(conn: Conn, facility_id: int) -> int:
    return returned_row(conn.execute(
        "SELECT COUNT(*) FROM facility_reservations WHERE facility_id = %s AND status = 'pending' AND contact_verified",
        (facility_id,),
    ))[0]


def count_pending_from(conn: Conn, email: str, phone: str) -> int:
    """By mailbox, or by phone number when no email is given. pat+1@example.com and pat@example.com are one mailbox.

    Only requests whose sender we know count, so nobody can use up the limit of somebody else's address or number.
    """
    who = (
        "regexp_replace(LOWER(requester_email), '[+][^@]*@', '@') = regexp_replace(LOWER(%s), '[+][^@]*@', '@')"
        if email else "requester_phone = %s"
    )
    return returned_row(conn.execute(
        sql.SQL("SELECT COUNT(*) FROM facility_reservations WHERE status = 'pending' AND contact_verified AND {}").format(sql.SQL(who)),
        (email or phone,),
    ))[0]


def count_pending_from_client(conn: Conn, facility_id: int, client_key: str) -> Row:
    """Requests that wait for staff or for their emailed link, for this facility (`here`) and for all (`anywhere`)."""
    return returned_row(conn.execute(
        "SELECT COUNT(*) FILTER (WHERE facility_id = %s) AS here, COUNT(*) AS anywhere "
        "FROM facility_reservations WHERE client_key = %s "
        "AND (status = 'pending' OR (status = 'unconfirmed' AND confirm_expires_at > now()))",
        (facility_id, client_key),
    ))


# ------------------------------------------------------------------ changing reservations


def facility_of_reservation(conn: Conn, reservation_id: int) -> int | None:
    row = conn.execute("SELECT facility_id FROM facility_reservations WHERE id = %s", (reservation_id,)).fetchone()
    return row["facility_id"] if row else None


def lock_reservation(conn: Conn, reservation_id: int) -> Row | None:
    return conn.execute(_RESERVATIONS + "WHERE id = %s FOR UPDATE", (reservation_id,)).fetchone()


def accepted_agreement(conn: Conn, reservation_id: int) -> Row | None:
    """The words that a renter accepted. They are long, so no list reads them."""
    return conn.execute(
        "SELECT reservation_number, requester_name, agreement, agreed_at FROM facility_reservations WHERE id = %s AND agreed_at IS NOT NULL",
        (reservation_id,),
    ).fetchone()


def insert_reservation(conn: Conn, values: dict, returning: str = "id") -> Row:
    """Insert under a temporary number; `number_reservation` then gives the permanent one."""
    return insert_row(conn, "facility_reservations", values, returning)


def number_reservation(conn: Conn, reservation_id: int, year: int, returning: str = "reservation_number") -> Row:
    number = f"RES-{year}-{reservation_id:04d}-{secrets.token_hex(4).upper()}"
    return require_row(update_row(conn, "facility_reservations", {"reservation_number": number}, {"id": reservation_id}, returning))


def update_reservation(conn: Conn, reservation_id: int, changes: dict) -> Row | None:
    return update_row(conn, "facility_reservations", changes, {"id": reservation_id}, RESERVATION_COLS)


def delete_reservation(conn: Conn, reservation_id: int) -> None:
    conn.execute("DELETE FROM facility_reservations WHERE id = %s", (reservation_id,))


# ------------------------------------------------------------------ requests waiting for their emailed link


def delete_expired_requests(conn: Conn) -> None:
    conn.execute("DELETE FROM facility_reservations WHERE status = 'unconfirmed' AND confirm_expires_at < now()")


def stop_waiting_for_link(conn: Conn, reservation_id: int) -> Row | None:
    """Hand the request to staff without a confirmed address."""
    return update_row(
        conn, "facility_reservations", {"status": "pending", "confirm_token_hash": "", "confirm_expires_at": None},
        {"id": reservation_id, "status": "unconfirmed"}, RESERVATION_COLS,
    )


def unconfirmed_request(conn: Conn, token_hash: str) -> Row | None:
    return conn.execute(_RESERVATIONS + "WHERE " + _LINK_WORKS, (token_hash,)).fetchone()


def lock_facility_of_request(conn: Conn, token_hash: str) -> Row | None:
    return conn.execute(
        _FACILITIES + "WHERE id = (SELECT facility_id FROM facility_reservations WHERE " + _LINK_WORKS + ") FOR UPDATE",
        (token_hash,),
    ).fetchone()


def lock_unconfirmed_request(conn: Conn, token_hash: str) -> Row | None:
    return conn.execute(_RESERVATIONS + "WHERE " + _LINK_WORKS + " FOR UPDATE", (token_hash,)).fetchone()


def confirm_request(conn: Conn, reservation_id: int) -> Row | None:
    return update_row(
        conn, "facility_reservations",
        {"status": "pending", "contact_verified": True, "confirm_token_hash": "", "confirm_expires_at": None, "updated_at": NOW},
        {"id": reservation_id}, RESERVATION_COLS,
    )


def facility_name(conn: Conn, facility_id: int) -> str:
    row = conn.execute("SELECT name FROM reservable_facilities WHERE id = %s", (facility_id,)).fetchone()
    return row["name"] if row else ""


def approved_rentals_on(conn: Conn, day: date) -> list[Row]:
    return conn.execute(
        "SELECT r.reservation_number, r.rental_mode, r.start_time, r.end_time, f.name AS facility_name "
        "FROM facility_reservations r JOIN reservable_facilities f ON f.id = r.facility_id "
        "WHERE r.event_date = %s AND r.status = 'approved' ORDER BY r.id",
        (day,),
    ).fetchall()


# ------------------------------------------------------------------ paying


# Asked again when a payment is credited: staff may have decided since it was started.
_UNPAID = "id = %s AND payment_status = 'unpaid' AND status NOT IN ('cancelled', 'declined')"


def lock_unpaid(conn: Conn, reservation_id: int) -> int | None:
    """The cents to pay for a reservation, now locked. None when it takes no payment."""
    row = conn.execute(
        "SELECT fee_cents::bigint + deposit_cents AS cents FROM facility_reservations WHERE " + _UNPAID + " FOR UPDATE", (reservation_id,)
    ).fetchone()
    return row["cents"] if row else None


def mark_paid(conn: Conn, reservation_id: int) -> None:
    update_row(conn, "facility_reservations", {"payment_status": "paid", "updated_at": NOW}, {"id": reservation_id})


def reservation_to_pay(conn: Conn, reservation_id: int) -> Row | None:
    return conn.execute(
        "SELECT id, reservation_number AS reference_number, facility_name, event_date, payment_status, "
        "fee_cents::bigint + deposit_cents AS cents, requester_email AS payer_email, status "
        "FROM facility_reservations WHERE id = %s",
        (reservation_id,),
    ).fetchone()
