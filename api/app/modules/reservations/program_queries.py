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

from datetime import date, datetime

from psycopg import sql

from ...rows import Conn, Cursor, Row, require_row, returned_row
from ...writes import NOW, insert_row, update_row

_PROGRAM_WITH_COUNTS = (
    "SELECT p.id, p.title, p.category, p.description, p.instructor, p.location, "
    "p.age_group, p.schedule_summary, p.start_date, p.end_date, p.registration_deadline, "
    "p.capacity, p.fee_amount, p.is_public, p.status, p.created_at, p.updated_at, "
    "COALESCE(SUM(CASE WHEN r.status = 'confirmed' THEN 1 ELSE 0 END), 0) AS enrolled_count, "
    "COALESCE(SUM(CASE WHEN r.status = 'waitlisted' THEN 1 ELSE 0 END), 0) AS waitlist_count "
    "FROM recreation_programs p "
    "LEFT JOIN program_registrations r ON r.program_id = p.id "
)
_REGISTRATION_COLS = (
    "id, registration_number, program_id, participant_name, participant_age, guardian_name, "
    "contact_email, contact_phone, emergency_contact, notes, status, fee_amount, payment_status, "
    "staff_notes, created_at, updated_at, hold_expires_at"
)
# Registrations that take a place or wait for one, made with the same email, or phone when no email was given.
_ACTIVE_FOR_CONTACT = (
    "FROM program_registrations "
    "WHERE program_id = %(program_id)s AND status IN ('confirmed', 'waitlisted') "
    "AND ((%(email)s <> '' AND LOWER(contact_email) = LOWER(%(email)s)) OR (%(email)s = '' AND contact_phone = %(phone)s))"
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


def program_title(conn: Conn, program_id: int) -> str | None:
    row = conn.execute("SELECT title FROM recreation_programs WHERE id = %s", (program_id,)).fetchone()
    return row["title"] if row else None


def lock_program(conn: Conn, program_id: int, *, skip_locked: bool = False) -> Row | None:
    """The program, locked until the transaction ends. With `skip_locked`, None when another request has it locked."""
    return conn.execute(
        "SELECT id, title, status, is_public, registration_deadline, capacity, fee_amount, schedule_summary, start_date "
        "FROM recreation_programs WHERE id = %s FOR UPDATE" + (" SKIP LOCKED" if skip_locked else ""),
        (program_id,),
    ).fetchone()


def insert_program(conn: Conn, values: dict) -> int:
    return insert_row(conn, "recreation_programs", values)["id"]


def update_program(conn: Conn, program_id: int, changes: dict) -> Row | None:
    return update_row(
        conn, "recreation_programs", {**changes, "updated_at": NOW}, {"id": program_id}, "id, capacity, status, title"
    )


def delete_program(conn: Conn, program_id: int) -> None:
    conn.execute("DELETE FROM recreation_programs WHERE id = %s", (program_id,))


# ------------------------------------------------------------------ places, holds and the waitlist


def count_registrations(conn: Conn, program_id: int, status: str) -> int:
    return returned_row(conn.execute(
        "SELECT COUNT(*) AS n FROM program_registrations WHERE program_id = %s AND status = %s", (program_id, status)
    ))["n"]


def programs_with_expired_holds(conn: Conn, today: date) -> list[int]:
    """Programs still to come that have a place whose hold ran out."""
    rows = conn.execute(
        "SELECT DISTINCT r.program_id FROM program_registrations r "
        "JOIN recreation_programs p ON p.id = r.program_id "
        "WHERE r.hold_expires_at < now() AND r.status = 'confirmed' AND r.confirmed_at IS NULL "
        "AND LOWER(r.payment_status) <> 'paid' AND p.status <> 'cancelled' AND p.start_date >= %s",
        (today,),
    ).fetchall()
    return [r["program_id"] for r in rows]


def cancel_expired_holds(conn: Conn, program_id: int) -> list[Row]:
    return conn.execute(
        "UPDATE program_registrations SET status = 'cancelled', updated_at = now() "
        "WHERE program_id = %s AND status = 'confirmed' AND hold_expires_at < now() "
        "AND confirmed_at IS NULL AND LOWER(payment_status) <> 'paid' RETURNING id, registration_number",
        (program_id,),
    ).fetchall()


def lock_waitlist(conn: Conn, program_id: int, limit: int | None, passing_over: int | None) -> list[Row]:
    """The participants who have waited longest, locked, without `passing_over`. No `limit` means all of them."""
    return conn.execute(
        "SELECT id, registration_number, participant_name, contact_email, fee_amount, payment_status, confirmed_at "
        "FROM program_registrations "
        "WHERE program_id = %s AND status = 'waitlisted' AND id IS DISTINCT FROM %s "
        "ORDER BY created_at ASC, id ASC LIMIT %s FOR UPDATE",
        (program_id, passing_over, limit),
    ).fetchall()


def give_place(conn: Conn, registration_id: int, *, token_hash: str, hold_days: int | None) -> None:
    """Move a registration up from the waitlist. No `hold_days` means the place does not expire."""
    update_row(conn, "program_registrations", {
        "status": "confirmed", "confirm_token_hash": token_hash, "hold_expires_at": _days_from_now(hold_days),
        "updated_at": NOW,
    }, {"id": registration_id})


# ------------------------------------------------------------------ registering


def is_registered(conn: Conn, program_id: int, participant: str, email: str, phone: str) -> bool:
    return conn.execute(
        "SELECT 1 " + _ACTIVE_FOR_CONTACT + " AND LOWER(participant_name) = LOWER(%(participant)s)",
        {"program_id": program_id, "participant": participant, "email": email, "phone": phone},
    ).fetchone() is not None


def count_for_contact(conn: Conn, program_id: int, email: str, phone: str) -> int:
    return returned_row(conn.execute(
        "SELECT COUNT(*) AS n " + _ACTIVE_FOR_CONTACT, {"program_id": program_id, "email": email, "phone": phone}
    ))["n"]


def insert_registration(conn: Conn, values: dict) -> int:
    """Insert under a temporary number; `number_registration` then gives the permanent one."""
    return insert_row(conn, "program_registrations", values)["id"]


def number_registration(
    conn: Conn, registration_id: int, number: str, *, token_hash: str, confirmed: bool, hold_days: int | None
) -> Row:
    return require_row(update_row(conn, "program_registrations", {
        "registration_number": number, "confirm_token_hash": token_hash, "confirmed_at": NOW if confirmed else None,
        "hold_expires_at": _days_from_now(hold_days),
    }, {"id": registration_id}, _REGISTRATION_COLS))


def set_hold(conn: Conn, registration_id: int, until: datetime) -> Row:
    return require_row(update_row(
        conn, "program_registrations", {"hold_expires_at": until}, {"id": registration_id}, _REGISTRATION_COLS
    ))


def has_kept_another_place(conn: Conn, program_id: int, token_hash: str) -> bool:
    """Whether the participant an emailed link was sent for already keeps another place in the program."""
    return conn.execute(
        "SELECT 1 FROM program_registrations r JOIN program_registrations o ON o.program_id = r.program_id AND o.id <> r.id "
        "AND LOWER(o.participant_name) = LOWER(r.participant_name) AND LOWER(o.contact_email) = LOWER(r.contact_email) "
        "WHERE r.program_id = %s AND r.confirm_token_hash = %s AND r.confirmed_at IS NULL "
        "AND o.status = 'confirmed' AND (o.confirmed_at IS NOT NULL OR o.payment_status = 'paid')",
        (program_id, token_hash),
    ).fetchone() is not None


def confirm_by_token(conn: Conn, program_id: int, token_hash: str) -> Row | None:
    """Keep the place that an emailed link was sent for, if it is still held."""
    return conn.execute(
        "UPDATE program_registrations r SET confirmed_at = COALESCE(r.confirmed_at, now()), hold_expires_at = NULL, "
        "updated_at = now() FROM recreation_programs p "
        "WHERE p.id = r.program_id AND r.program_id = %s AND r.confirm_token_hash = %s AND r.status = 'confirmed' "
        "RETURNING r.id, r.registration_number, r.status, p.title",
        (program_id, token_hash),
    ).fetchone()


def registration_by_number(conn: Conn, number: str) -> Row | None:
    return conn.execute(
        "SELECT r.id, r.registration_number, r.program_id, r.status, r.fee_amount, "
        "r.payment_status, r.created_at, r.updated_at, "
        "p.title, p.schedule_summary, p.start_date, r.hold_expires_at "
        "FROM program_registrations r JOIN recreation_programs p ON p.id = r.program_id "
        "WHERE UPPER(r.registration_number) = UPPER(%s)",
        (number,),
    ).fetchone()


# ------------------------------------------------------------------ what staff see and change


def registrations_of_program(conn: Conn, program_id: int, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        "SELECT r.id, r.registration_number, r.program_id, r.participant_name, r.participant_age, "
        "r.guardian_name, r.contact_email, r.contact_phone, r.emergency_contact, r.notes, "
        "r.status, r.fee_amount, r.payment_status, r.staff_notes, r.created_at, r.updated_at, "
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
        "contact_email, contact_phone, emergency_contact, status, fee_amount, payment_status, notes, created_at "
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


def lock_registration_status(conn: Conn, registration_id: int) -> str | None:
    """The registration's status, with its row locked. Lock its program first, as every request does."""
    row = conn.execute("SELECT status FROM program_registrations WHERE id = %s FOR UPDATE", (registration_id,)).fetchone()
    return row["status"] if row else None


def update_registration(conn: Conn, registration_id: int, changes: dict, *, keep_place: bool) -> Row:
    """Save what staff changed. `keep_place` marks the place confirmed, so it no longer expires."""
    kept = {"confirmed_at": sql.SQL("COALESCE(confirmed_at, now())"), "hold_expires_at": None} if keep_place else {}
    return require_row(update_row(
        conn, "program_registrations", {**changes, **kept, "updated_at": NOW}, {"id": registration_id}, _REGISTRATION_COLS
    ))


def recent_registrations(cur: Cursor) -> list[Row]:
    return cur.execute(
        """
        SELECT r.id, r.registration_number, p.title, r.participant_name, r.status, r.created_at
        FROM program_registrations r
        JOIN recreation_programs p ON p.id = r.program_id
        WHERE r.created_at > now() - interval '14 days'
        ORDER BY r.id DESC
        LIMIT 20
        """
    ).fetchall()
