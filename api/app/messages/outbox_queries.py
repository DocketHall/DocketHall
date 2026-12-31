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

"""The SQL behind the messages waiting to be sent. ``outbox.py`` has the table and the rules."""
from __future__ import annotations

from datetime import timedelta

from ..db.rows import Conn, Row, returned_row


def add_message(
    conn: Conn, *, kind: str, label: str, module_id: str, recipient: str, subject: str, payload: str, lifetime: timedelta,
) -> None:
    conn.execute(
        "INSERT INTO core_outbox (kind, label, module_id, recipient, subject, payload, expires_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, now() + %s)",
        (kind, label, module_id, recipient, subject, payload, lifetime),
    )


def is_subscribed(conn: Conn, token: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM public_subscriptions WHERE token = %s AND is_active = TRUE", (token,)
    ).fetchone() is not None


def fail_expired(conn: Conn) -> None:
    """Give up on messages that are too old to send, and clear their text."""
    conn.execute(
        "UPDATE core_outbox SET status = 'failed', payload = '', "
        "last_error = CASE WHEN last_error = '' THEN 'Expired before it could be sent' ELSE last_error END "
        "WHERE id IN (SELECT id FROM core_outbox WHERE payload <> '' AND expires_at <= now() FOR UPDATE SKIP LOCKED)"
    )


def delete_old_failures(conn: Conn, kept_for: timedelta) -> None:
    conn.execute("DELETE FROM core_outbox WHERE status = 'failed' AND created_at < now() - %s", (kept_for,))


def claim_next(conn: Conn, lease: timedelta) -> Row | None:
    """Take the next message that is due, so that nobody else does during the lease."""
    return conn.execute(
        "UPDATE core_outbox SET attempts = attempts + 1, next_attempt_at = now() + %s "
        "WHERE id = (SELECT id FROM core_outbox WHERE status = 'pending' AND next_attempt_at <= now() "
        "AND expires_at > now() ORDER BY next_attempt_at, id LIMIT 1 FOR UPDATE SKIP LOCKED) "
        "RETURNING id, kind, module_id, payload, attempts",
        (lease,),
    ).fetchone()


# In the next two, `attempts` guards against changing a row another dispatcher has since taken over.


def delete_sent(conn: Conn, message_id: int, attempts: int) -> None:
    conn.execute("DELETE FROM core_outbox WHERE id = %s AND attempts = %s", (message_id, attempts))


def record_failure(conn: Conn, message_id: int, attempts: int, *, status: str, error: str, wait: timedelta) -> None:
    conn.execute(
        "UPDATE core_outbox SET status = %s, last_error = %s, next_attempt_at = now() + %s "
        "WHERE id = %s AND attempts = %s",
        (status, error, wait, message_id, attempts),
    )


def delete_all(conn: Conn) -> None:
    conn.execute("DELETE FROM core_outbox")


def failed_emails(conn: Conn) -> Row | None:
    """How many emails were given up on, and the latest of them. None when there are none."""
    return conn.execute(
        "SELECT id AS latest_id, last_error, created_at, count(*) OVER () AS count FROM core_outbox "
        "WHERE status = 'failed' AND kind = 'email' ORDER BY id DESC LIMIT 1"
    ).fetchone()


def count_waiting_and_failed(conn: Conn) -> tuple[int, int]:
    waiting = returned_row(conn.execute("SELECT count(*) FROM core_outbox WHERE status = 'pending'"))[0]
    failed = returned_row(conn.execute("SELECT count(*) FROM core_outbox WHERE status = 'failed'"))[0]
    return waiting, failed


def messages_with_problems(conn: Conn, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        "SELECT id, kind, recipient, subject, status, attempts, last_error, created_at, next_attempt_at, "
        "payload <> '' AND expires_at > now() AS sendable FROM core_outbox "
        "WHERE status = 'failed' OR (status = 'pending' AND last_error <> '') "
        "ORDER BY id DESC LIMIT %s OFFSET %s",
        (limit, offset),
    ).fetchall()


def send_again(conn: Conn, message_id: int) -> Row | None:
    """Returns its kind, or None if it can no longer be sent."""
    return conn.execute(
        "UPDATE core_outbox SET status = 'pending', attempts = 0, next_attempt_at = now() "
        "WHERE id = %s AND status = 'failed' AND payload <> '' AND expires_at > now() RETURNING kind",
        (message_id,),
    ).fetchone()
