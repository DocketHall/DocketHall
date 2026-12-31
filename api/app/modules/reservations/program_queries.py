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

"""The SQL behind recreation programs. The rules are in the other ``program_*`` files."""
from __future__ import annotations

from datetime import date

from psycopg import sql

from ...registry.notification_items import Bell
from ...db.rows import Conn, Row, require_row, returned_row
from ...saving.writes import NOW, insert_row, update_row

_PROGRAM_WITH_COUNTS = (
    "SELECT p.id, p.title, p.category, p.description, p.instructor, p.location, "
    "p.age_group, p.schedule_summary, p.start_date, p.end_date, p.registration_deadline, "
    "p.capacity, p.fee_amount, p.fee_note, p.is_public, p.status, p.created_at, p.updated_at, "
    "COALESCE(SUM(CASE WHEN r.status = 'confirmed' THEN 1 ELSE 0 END), 0) AS enrolled_count, "
    "COALESCE(SUM(CASE WHEN r.status = 'waitlisted' THEN 1 ELSE 0 END), 0) AS waitlist_count "
    "FROM recreation_programs p "
    "LEFT JOIN program_registrations r ON r.program_id = p.id "
)
_REGISTRATION_COLS = (
    "id, registration_number, program_id, participant_name, participant_age, guardian_name, "
    "contact_email, contact_phone, emergency_contact, notes, status, fee_cents, fee_note, payment_status, "
    "staff_notes, created_at, updated_at, hold_expires_at"
)
# Registrations that take a place or wait for one, made with the same email, or phone when no email was given.
_ACTIVE_FOR_CONTACT = (
    "FROM program_registrations "
    "WHERE program_id = %(program_id)s AND status IN ('confirmed', 'waitlisted') "
    "AND ((%(email)s <> '' AND LOWER(contact_email) = LOWER(%(email)s)) OR (%(email)s = '' AND contact_phone = %(phone)s))"
)


# A place that was neither paid nor confirmed in time, or a place or a turn on the waitlist whose emailed link nobody opened.
_TIME_RAN_OUT = (
    "r.confirmed_at IS NULL AND LOWER(r.payment_status) <> 'paid' "
    "AND ((r.status = 'confirmed' AND r.hold_expires_at < now()) "
    "     OR (r.status IN ('confirmed', 'waitlisted') AND r.confirm_expires_at < now()))"
)


def _days_from_now(days: int | None) -> sql.Composable | None:
    return None if days is None else sql.SQL("now() + make_interval(days => {})").format(sql.Literal(days))


# ------------------------------------------------------------------ programs


def public_programs(conn: Conn, category: str) -> list[Row]:
    """Programs shown to the public, in one category or, when it is empty, in all."""
    return conn.execute(
        _PROGRAM_WITH_COUNTS
        + "WHERE p.is_public = TRUE AND p.status != 'cancelled' AND (%s = '' OR p.category = %s) "
        "GROUP BY p.id ORDER BY p.start_date ASC, p.id ASC",
        (category, category),
    ).fetchall()


def all_programs(conn: Conn, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        _PROGRAM_WITH_COUNTS + "GROUP BY p.id ORDER BY p.start_date DESC, p.id DESC LIMIT %s OFFSET %s", (limit, offset)
    ).fetchall()


def program_with_counts(conn: Conn, program_id: int) -> Row:
    return returned_row(conn.execute(_PROGRAM_WITH_COUNTS + "WHERE p.id = %s GROUP BY p.id", (program_id,)))


def count_all_registrations(conn: Conn, program_id: int) -> int:
    return returned_row(conn.execute("SELECT COUNT(*) AS n FROM program_registrations WHERE program_id = %s", (program_id,)))["n"]


def program_title(conn: Conn, program_id: int) -> str | None:
    row = conn.execute("SELECT title FROM recreation_programs WHERE id = %s", (program_id,)).fetchone()
    return row["title"] if row else None


def lock_program(conn: Conn, program_id: int, *, skip_locked: bool = False) -> Row | None:
    """The program, locked until the transaction ends. With `skip_locked`, None when another request has it locked."""
    return conn.execute(
        "SELECT id, title, status, is_public, registration_deadline, capacity, fee_amount, fee_note, schedule_summary, start_date, end_date "
        "FROM recreation_programs WHERE id = %s FOR UPDATE" + (" SKIP LOCKED" if skip_locked else ""),
        (program_id,),
    ).fetchone()


def insert_program(conn: Conn, values: dict) -> int:
    return insert_row(conn, "recreation_programs", values)["id"]


def update_program(conn: Conn, program_id: int, changes: dict) -> Row | None:
    return update_row(
        conn, "recreation_programs", {**changes, "updated_at": NOW}, {"id": program_id}, "id, capacity, status, title, start_date, end_date"
    )


def delete_program(conn: Conn, program_id: int) -> None:
    conn.execute("DELETE FROM recreation_programs WHERE id = %s", (program_id,))


# ------------------------------------------------------------------ places, holds and the waitlist


def count_registrations(conn: Conn, program_id: int, status: str) -> int:
    return returned_row(conn.execute(
        "SELECT COUNT(*) AS n FROM program_registrations WHERE program_id = %s AND status = %s", (program_id, status)
    ))["n"]


def programs_with_expired_holds(conn: Conn, today: date) -> list[int]:
    """Programs still to come that have a place, or a turn on the waitlist, whose time ran out."""
    rows = conn.execute(
        "SELECT DISTINCT r.program_id FROM program_registrations r "
        "JOIN recreation_programs p ON p.id = r.program_id "
        "WHERE " + _TIME_RAN_OUT + " AND p.status <> 'cancelled' AND p.start_date >= %s",
        (today,),
    ).fetchall()
    return [r["program_id"] for r in rows]


def renew_holds(conn: Conn, program_id: int, hold_days: int) -> None:
    """Give those whose place is held the whole time again. Who never opened the emailed link has no more time for that."""
    conn.execute(
        "UPDATE program_registrations SET hold_expires_at = now() + make_interval(days => %s) "
        "WHERE program_id = %s AND hold_expires_at IS NOT NULL",
        (hold_days, program_id),
    )


def cancel_expired_holds(conn: Conn, program_id: int) -> list[Row]:
    return conn.execute(
        "UPDATE program_registrations r SET status = 'cancelled', updated_at = now() "
        "WHERE r.program_id = %s AND " + _TIME_RAN_OUT + " RETURNING r.id, r.registration_number, r.status, r.contact_email, r.contact_verified, r.payment_status, r.fee_cents, r.fee_note",
        (program_id,),
    ).fetchall()


def lock_waitlist(conn: Conn, program_id: int, limit: int | None, passing_over: int | None) -> list[Row]:
    """The participants who have waited longest, locked, without `passing_over`. No `limit` means all of them."""
    return conn.execute(
        "SELECT id, registration_number, participant_name, contact_email, fee_cents, fee_note, payment_status, confirmed_at, "
        "confirm_expires_at, contact_verified "
        "FROM program_registrations "
        "WHERE program_id = %s AND status = 'waitlisted' AND id IS DISTINCT FROM %s "
        "ORDER BY created_at ASC, id ASC LIMIT %s FOR UPDATE",
        (program_id, passing_over, limit),
    ).fetchall()


def give_place(conn: Conn, registration_id: int, *, token_hash: str, hold_days: int | None, confirm_days: int | None) -> None:
    """Move a registration up from the waitlist. No `hold_days` means the place does not expire."""
    update_row(conn, "program_registrations", {
        "status": "confirmed", "confirm_token_hash": token_hash, "hold_expires_at": _days_from_now(hold_days),
        "confirm_expires_at": _days_from_now(confirm_days), "updated_at": NOW,
    }, {"id": registration_id})


# ------------------------------------------------------------------ registering


def is_registered(conn: Conn, program_id: int, participant: str, email: str, phone: str) -> bool:
    return conn.execute(
        "SELECT 1 " + _ACTIVE_FOR_CONTACT + " AND LOWER(participant_name) = LOWER(%(participant)s)",
        {"program_id": program_id, "participant": participant, "email": email, "phone": phone},
    ).fetchone() is not None


def count_for_contact(conn: Conn, program_id: int, email: str, phone: str) -> int:
    """By mailbox, or by phone among those without an email. kim+1@example.com and kim@example.com are one mailbox."""
    return returned_row(conn.execute(
        "SELECT COUNT(*) AS n FROM program_registrations "
        "WHERE program_id = %(program_id)s AND status IN ('confirmed', 'waitlisted') AND ((%(email)s <> '' "
        "AND regexp_replace(LOWER(contact_email), '[+][^@]*@', '@') = regexp_replace(LOWER(%(email)s), '[+][^@]*@', '@')) "
        "OR (%(email)s = '' AND contact_email = '' AND contact_phone = %(phone)s))",
        {"program_id": program_id, "email": email, "phone": phone},
    ))["n"]


def count_unconfirmed_from_client(conn: Conn, program_id: int, client_key: str) -> int:
    return returned_row(conn.execute(
        "SELECT COUNT(*) AS n FROM program_registrations WHERE program_id = %s AND client_key = %s "
        "AND status IN ('confirmed', 'waitlisted') AND NOT contact_verified AND confirmed_at IS NULL AND LOWER(payment_status) <> 'paid'",
        (program_id, client_key),
    ))["n"]


def count_from_client(conn: Conn, program_id: int, client_key: str) -> int:
    """Places and turns on the waitlist, confirmed or not."""
    return returned_row(conn.execute(
        "SELECT COUNT(*) AS n FROM program_registrations WHERE program_id = %s AND client_key = %s "
        "AND status IN ('confirmed', 'waitlisted')",
        (program_id, client_key),
    ))["n"]


def count_with_phone_only(conn: Conn, program_id: int) -> int:
    """Those the public made without an email address, which neither staff nor a payment has confirmed."""
    return returned_row(conn.execute(
        "SELECT COUNT(*) AS n FROM program_registrations WHERE program_id = %s AND contact_email = '' AND client_key <> '' "
        "AND status IN ('confirmed', 'waitlisted') AND confirmed_at IS NULL AND LOWER(payment_status) <> 'paid'",
        (program_id,),
    ))["n"]


def insert_registration(conn: Conn, values: dict) -> int:
    """Insert under a temporary number; `number_registration` then gives the permanent one."""
    return insert_row(conn, "program_registrations", values)["id"]


def number_registration(
    conn: Conn, registration_id: int, number: str, *, token_hash: str, confirmed: bool, hold_days: int | None,
    confirm_days: int | None,
) -> Row:
    return require_row(update_row(conn, "program_registrations", {
        "registration_number": number, "confirm_token_hash": token_hash, "confirmed_at": NOW if confirmed else None,
        "hold_expires_at": _days_from_now(hold_days), "confirm_expires_at": _days_from_now(confirm_days),
    }, {"id": registration_id}, _REGISTRATION_COLS))


def stop_waiting_for_link(conn: Conn, registration_id: int, *, hold_days: int | None) -> Row:
    """Leave the registration to staff, because no link could be sent."""
    return require_row(update_row(
        conn, "program_registrations", {"hold_expires_at": _days_from_now(hold_days), "confirm_expires_at": None},
        {"id": registration_id}, _REGISTRATION_COLS,
    ))


def has_kept_another_place(conn: Conn, program_id: int, token_hash: str) -> bool:
    """Whether the participant an emailed link was sent for already keeps another place, or another turn on the waitlist."""
    return conn.execute(
        "SELECT 1 FROM program_registrations r JOIN program_registrations o ON o.program_id = r.program_id AND o.id <> r.id "
        "AND LOWER(o.participant_name) = LOWER(r.participant_name) AND LOWER(o.contact_email) = LOWER(r.contact_email) "
        "WHERE r.program_id = %s AND r.confirm_token_hash = %s AND r.confirmed_at IS NULL "
        "AND (o.status = 'confirmed' OR (o.status = 'waitlisted' AND r.status = 'waitlisted')) "
        "AND (o.confirmed_at IS NOT NULL OR o.payment_status = 'paid')",
        (program_id, token_hash),
    ).fetchone() is not None


def confirm_by_token(conn: Conn, program_id: int, token_hash: str, *, days_to_pay: int) -> Row | None:
    """Keep the place or the turn that an emailed link was sent for, if it is still there.

    With nothing to pay it no longer expires. With a fee, the first use of the link starts the time to pay.
    """
    return conn.execute(
        "UPDATE program_registrations r SET contact_verified = TRUE, confirm_expires_at = NULL, "
        "confirmed_at = CASE WHEN r.payment_status = 'unpaid' THEN r.confirmed_at ELSE COALESCE(r.confirmed_at, now()) END, "
        "hold_expires_at = CASE WHEN r.payment_status <> 'unpaid' OR r.status = 'waitlisted' THEN NULL "
        "  WHEN r.confirm_expires_at IS NULL THEN r.hold_expires_at ELSE now() + make_interval(days => %s) END, "
        "updated_at = now() FROM recreation_programs p "
        "WHERE p.id = r.program_id AND r.program_id = %s AND r.confirm_token_hash = %s AND r.confirm_token_hash <> '' "
        "AND r.status IN ('confirmed', 'waitlisted') "
        "RETURNING r.id, r.registration_number, r.status, r.fee_cents, r.fee_note, r.payment_status, r.hold_expires_at, p.title",
        (days_to_pay, program_id, token_hash),
    ).fetchone()


def registration_by_number(conn: Conn, number: str) -> Row | None:
    return conn.execute(
        "SELECT r.id, r.registration_number, r.program_id, r.status, r.fee_cents, r.fee_note, "
        "r.payment_status, r.created_at, r.updated_at, "
        "p.title, p.schedule_summary, p.start_date, p.status AS program_status, r.hold_expires_at "
        "FROM program_registrations r JOIN recreation_programs p ON p.id = r.program_id "
        "WHERE UPPER(r.registration_number) = UPPER(%s)",
        (number,),
    ).fetchone()


# ------------------------------------------------------------------ what staff see and change


def active_registrants(conn: Conn, program_id: int) -> list[Row]:
    """Those with a place or a turn on the waitlist."""
    return conn.execute(
        "SELECT registration_number, contact_email, payment_status, fee_cents, fee_note, status, hold_expires_at, confirm_expires_at FROM program_registrations "
        "WHERE program_id = %s AND status IN ('confirmed', 'waitlisted') ORDER BY id",
        (program_id,),
    ).fetchall()


def registrations_of_program(conn: Conn, program_id: int, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        "SELECT r.id, r.registration_number, r.program_id, r.participant_name, r.participant_age, "
        "r.guardian_name, r.contact_email, r.contact_phone, r.emergency_contact, r.notes, "
        "r.status, r.fee_cents, r.fee_note, r.payment_status, r.staff_notes, r.created_at, r.updated_at, "
        "p.title, p.schedule_summary, p.start_date, r.hold_expires_at "
        "FROM program_registrations r JOIN recreation_programs p ON p.id = r.program_id "
        "WHERE r.program_id = %s "
        "ORDER BY CASE r.status WHEN 'confirmed' THEN 0 WHEN 'waitlisted' THEN 1 ELSE 2 END, r.created_at ASC "
        "LIMIT %s OFFSET %s",
        (program_id, limit, offset),
    ).fetchall()


def roster(conn: Conn, program_id: int) -> list[Row]:
    return conn.execute(
        "SELECT registration_number, participant_name, participant_age, guardian_name, "
        "contact_email, contact_phone, emergency_contact, status, fee_cents, fee_note, payment_status, notes, created_at "
        "FROM program_registrations WHERE program_id = %s ORDER BY created_at ASC LIMIT 10000",
        (program_id,),
    ).fetchall()


def has_paid_registration(conn: Conn, program_id: int) -> bool:
    return conn.execute(
        "SELECT 1 FROM program_registrations WHERE program_id = %s AND LOWER(payment_status) = 'paid' LIMIT 1",
        (program_id,),
    ).fetchone() is not None


def program_of_registration(conn: Conn, registration_id: int) -> int | None:
    row = conn.execute("SELECT program_id FROM program_registrations WHERE id = %s", (registration_id,)).fetchone()
    return row["program_id"] if row else None


def lock_registration(conn: Conn, registration_id: int) -> Row | None:
    """The registration, with its row locked. Lock its program first, as every request does."""
    return conn.execute(
        "SELECT " + _REGISTRATION_COLS + " FROM program_registrations WHERE id = %s FOR UPDATE", (registration_id,)
    ).fetchone()


def update_registration(conn: Conn, registration_id: int, changes: dict, *, keep_place: bool) -> Row:
    """Save what staff changed. `keep_place` marks the place confirmed, so it no longer expires."""
    kept = {"confirmed_at": sql.SQL("COALESCE(confirmed_at, now())"), "hold_expires_at": None} if keep_place else {}
    if keep_place or "status" in changes:
        kept["confirm_expires_at"] = None  # staff have decided, so it no longer waits for the emailed link
    return require_row(update_row(
        conn, "program_registrations", {**changes, **kept, "updated_at": NOW}, {"id": registration_id}, _REGISTRATION_COLS
    ))


def recent_registrations(bell: Bell) -> list[Row]:
    return bell.rows_waiting(
        """
        SELECT r.id, r.program_id, r.registration_number, p.title, r.participant_name, r.status, r.created_at
        FROM program_registrations r
        JOIN recreation_programs p ON p.id = r.program_id
        WHERE r.created_at > now() - interval '14 days'
        ORDER BY r.id DESC
        """
    )


# ------------------------------------------------------------------ paying


def lock_unpaid(conn: Conn, registration_id: int) -> int | None:
    """The cents to pay for a registration, now locked. None when it takes no payment."""
    row = conn.execute(
        "SELECT r.fee_cents FROM program_registrations r "
        "WHERE r.id = %s AND r.payment_status = 'unpaid' AND r.status NOT IN ('cancelled', 'declined') "
        "AND NOT EXISTS (SELECT 1 FROM recreation_programs p WHERE p.id = r.program_id AND p.status = 'cancelled') "
        "FOR UPDATE",
        (registration_id,),
    ).fetchone()
    return row["fee_cents"] if row else None


def mark_paid(conn: Conn, registration_id: int) -> None:
    update_row(conn, "program_registrations", {"payment_status": "paid", "updated_at": NOW}, {"id": registration_id})


def registration_to_pay(conn: Conn, registration_id: int) -> Row | None:
    return conn.execute(
        "SELECT r.id, r.registration_number AS reference_number, p.title, p.start_date, r.fee_cents AS cents, r.payment_status, "
        "r.contact_email AS payer_email, r.status, p.status AS program_status "
        "FROM program_registrations r JOIN recreation_programs p ON p.id = r.program_id "
        "WHERE r.id = %s",
        (registration_id,),
    ).fetchone()
