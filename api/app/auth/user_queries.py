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

"""Account changes shared by the Users screen and the assistant."""
from __future__ import annotations

from psycopg.types.json import Jsonb

from ..saving.writes import update_row
from ..db.rows import Conn, Row, returned_row

# What the Users screen shows of an account.
LISTED_COLS = (
    "id, username, role, is_active, created_at, last_login_at, permissions, email, title, "
    "COALESCE(email_verified, FALSE) AS email_verified, COALESCE(first_name, '') AS first_name, "
    "COALESCE(last_name, '') AS last_name"
)


def list_users(conn: Conn, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        f"SELECT {LISTED_COLS}, COALESCE(totp_enabled, FALSE) AS totp_enabled FROM users ORDER BY id LIMIT %s OFFSET %s",
        (limit, offset),
    ).fetchall()


def insert_user(
    conn: Conn, *, username: str, email: str, first_name: str, last_name: str, title: str, password_hash: str, role: str,
    permissions: list[str],
) -> Row:
    """Add an account whose password somebody else chose, and whose email address nobody has confirmed."""
    return returned_row(conn.execute(
        "INSERT INTO users (username, email, first_name, last_name, title, password_hash, role, permissions, email_verified, "
        f"is_default_password) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, FALSE, TRUE) RETURNING {LISTED_COLS}",
        (username, email, first_name, last_name, title, password_hash, role, Jsonb(permissions)),
    ))


def lock_user(conn: Conn, user_id: int) -> Row | None:
    return conn.execute(
        "SELECT id, username, role, email, is_active, COALESCE(email_verified, FALSE) AS email_verified FROM users WHERE id = %s FOR UPDATE",
        (user_id,),
    ).fetchone()


def lock_active_admins(conn: Conn) -> list[int]:
    """The ids of the administrators who can sign in, each locked."""
    rows = conn.execute("SELECT id FROM users WHERE role = 'admin' AND is_active = TRUE ORDER BY id FOR UPDATE").fetchall()
    return [row["id"] for row in rows]


def set_temporary_password(conn: Conn, user_id: int, password_hash: str) -> None:
    """Save a password that an administrator chose for somebody."""
    conn.execute("UPDATE users SET password_hash = %s, is_default_password = TRUE WHERE id = %s", (password_hash, user_id))


def delete_user(conn: Conn, user_id: int) -> None:
    conn.execute("DELETE FROM users WHERE id = %s", (user_id,))


def update_user(conn: Conn, user_id: int, changes: dict, returning: str) -> Row | None:
    return update_row(conn, "users", changes, {"id": user_id}, returning)


def end_sessions(conn: Conn, user_id: int) -> None:
    conn.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))
    conn.execute(
        "UPDATE personal_access_tokens SET revoked_at = COALESCE(revoked_at, now()) "
        "WHERE user_id = %s AND revoked_at IS NULL",
        (user_id,),
    )


def drop_reset_tokens(conn: Conn, user_id: int) -> None:
    conn.execute("DELETE FROM password_reset_tokens WHERE user_id = %s AND used_at IS NULL", (user_id,))


def has_temporary_password(conn: Conn, user_id: int) -> bool:
    """Whether an administrator chose the password. The built-in `admin` account's first password is its own."""
    return bool(conn.execute(
        "SELECT 1 FROM users WHERE id = %s AND is_default_password AND username <> 'admin'", (user_id,)
    ).fetchone())


def retire_password(conn: Conn, user_id: int, unused_hash: str) -> None:
    """Replace a password with one that nobody knows."""
    conn.execute("UPDATE users SET password_hash = %s, is_default_password = FALSE WHERE id = %s", (unused_hash, user_id))
