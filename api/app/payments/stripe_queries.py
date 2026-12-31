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

"""The SQL for card payments: those credited, those kept for staff, and those that Stripe says were reversed."""
from __future__ import annotations

from ..db.rows import Conn, Row


def stripe_settings(conn: Conn) -> Row | None:
    return conn.execute(
        "SELECT enabled, api_key, project_id, config, validated_at, last_status "
        "FROM core_integrations WHERE provider = 'stripe'"
    ).fetchone()


# ------------------------------------------------------------------ credited


def claim_session(conn: Conn, session_id: str, item_type: str, item_id: int) -> bool:
    """Note that a checkout session was used. False if it was used before."""
    return conn.execute(
        "INSERT INTO stripe_processed_sessions (session_id, item_type, item_id) "
        "VALUES (%s, %s, %s) ON CONFLICT (session_id) DO NOTHING RETURNING session_id",
        (session_id, item_type, item_id),
    ).fetchone() is not None


def credited_item(conn: Conn, session_id: str) -> Row | None:
    """The `item_type` and `item_id` that a session was claimed for."""
    return conn.execute(
        "SELECT item_type, item_id FROM stripe_processed_sessions WHERE session_id = %s", (session_id,)
    ).fetchone()


# ------------------------------------------------------------------ kept for staff


def hold_payment(
    conn: Conn, *, session_id: str, item_type: str, item_id: int, bill_type: str, reference: str, cents: int, currency: str, reason: str
) -> None:
    conn.execute(
        "INSERT INTO unapplied_payments "
        "(session_id, item_type, item_id, bill_type, reference_number, amount_cents, currency, reason) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (session_id, item_type, item_id, bill_type, reference, cents, currency, reason),
    )


def is_held(conn: Conn, session_id: str) -> bool:
    """Whether this payment was kept aside and has not been put on a bill since."""
    return conn.execute(
        "SELECT 1 FROM unapplied_payments WHERE session_id = %s AND resolution <> 'apply_to_bill'", (session_id,)
    ).fetchone() is not None


def open_held_payments(conn: Conn) -> list[Row]:
    return conn.execute(
        "SELECT id, session_id, item_type, item_id, bill_type, reference_number, amount_cents, currency, reason, created_at "
        "FROM unapplied_payments WHERE status = 'open' ORDER BY id ASC"
    ).fetchall()


def lock_held_payment(conn: Conn, payment_id: int) -> Row | None:
    return conn.execute(
        "SELECT status, item_type, bill_type, amount_cents, session_id, currency FROM unapplied_payments WHERE id = %s FOR UPDATE",
        (payment_id,),
    ).fetchone()


def lock_held_session(conn: Conn, session_id: str) -> Row | None:
    return conn.execute(
        "SELECT id, status, resolution FROM unapplied_payments WHERE session_id = %s FOR UPDATE", (session_id,)
    ).fetchone()


def add_to_reason(conn: Conn, payment_id: int, note: str) -> None:
    """Add a note to an open payment, once."""
    conn.execute(
        "UPDATE unapplied_payments SET reason = reason || %s WHERE id = %s AND status = 'open' AND position(%s IN reason) = 0",
        (note, payment_id, note),
    )


def settle_held_payment(conn: Conn, payment_id: int, resolution: str, note: str, username: str) -> None:
    conn.execute(
        "UPDATE unapplied_payments SET status = 'resolved', resolution = %s, resolution_note = %s, "
        "resolved_by = %s, resolved_at = now() WHERE id = %s",
        (resolution, note, username, payment_id),
    )


# ------------------------------------------------------------------ reversed


def add_reversal(
    conn: Conn, *, stripe_id: str, kind: str, session_id: str, item_type: str, item_id: int, bill_type: str, reference: str,
    cents: int, currency: str, reason: str,
) -> bool:
    """List a reversal, once however often Stripe reports it. False if it was listed before.

    A refund listed earlier that has since failed is listed again as failed.
    """
    return conn.execute(
        "INSERT INTO payment_reversals "
        "(stripe_id, kind, session_id, item_type, item_id, bill_type, reference_number, amount_cents, currency, reason) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (stripe_id) DO UPDATE "
        "SET kind = EXCLUDED.kind, reason = EXCLUDED.reason, status = 'open', created_at = now() "
        "WHERE EXCLUDED.kind = 'refund_failed' AND payment_reversals.kind <> 'refund_failed' RETURNING id",
        (stripe_id, kind, session_id, item_type, item_id, bill_type, reference, cents, currency, reason),
    ).fetchone() is not None


def open_reversals(conn: Conn) -> list[Row]:
    return conn.execute(
        "SELECT id, stripe_id, kind, item_type, item_id, bill_type, reference_number, amount_cents, currency, reason, created_at "
        "FROM payment_reversals WHERE status = 'open' ORDER BY id"
    ).fetchall()


def lock_reversal(conn: Conn, reversal_id: int) -> Row | None:
    return conn.execute(
        "SELECT status, item_type, bill_type, stripe_id, amount_cents FROM payment_reversals WHERE id = %s FOR UPDATE", (reversal_id,)
    ).fetchone()


def settle_reversal(conn: Conn, reversal_id: int, note: str, username: str) -> None:
    conn.execute(
        "UPDATE payment_reversals SET status = 'resolved', resolution_note = %s, resolved_by = %s, resolved_at = now() "
        "WHERE id = %s",
        (note, username, reversal_id),
    )
