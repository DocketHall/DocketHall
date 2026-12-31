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

"""The SQL on accounts, for the Users screen, the assistant, a person's own account and signing in."""
from __future__ import annotations

from psycopg.types.json import Jsonb

from ..saving.writes import update_row
from ..db.rows import Conn, Row, require_row, returned_row
from .usernames import NAMED_ACCOUNT

# What the Users screen shows of an account.
LISTED_COLS = (
    "id, username, role, is_active, created_at, last_login_at, permissions, email, title, "
    "COALESCE(email_verified, FALSE) AS email_verified, COALESCE(first_name, '') AS first_name, "
    "COALESCE(last_name, '') AS last_name"
)


def admin_addresses(conn: Conn) -> list[str]:
    """Where to write to the people who run the site."""
    rows = conn.execute("SELECT DISTINCT lower(email) AS email FROM users WHERE role = 'admin' AND is_active AND email <> ''").fetchall()
    return sorted(row["email"] for row in rows)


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


# ------------------------------------------------------------------ a person's own account


def lock_profile(conn: Conn, user_id: int) -> Row:
    return require_row(conn.execute(
        "SELECT username, email, email_verified FROM users WHERE id = %s FOR UPDATE", (user_id,)
    ).fetchone())


def save_profile(
    conn: Conn, user_id: int, *, email: str | None, email_changed: bool, first_name: str | None, last_name: str | None,
    phone: str | None,
) -> Row:
    """Save what is given; None keeps what is there. A changed address has to be verified again."""
    return returned_row(conn.execute(
        "UPDATE users SET "
        "email = COALESCE(%s, email), "
        "email_verified = CASE WHEN %s THEN FALSE ELSE email_verified END, "
        "first_name = COALESCE(%s, first_name), "
        "last_name = COALESCE(%s, last_name), "
        "phone = COALESCE(%s, phone) "
        "WHERE id = %s RETURNING email, email_verified, first_name, last_name, phone",
        (email, email_changed, first_name, last_name, phone, user_id),
    ))


def address_of_active_user(conn: Conn, user_id: int) -> Row | None:
    return conn.execute(
        "SELECT email, COALESCE(email_verified, FALSE) AS email_verified FROM users WHERE id = %s AND is_active = TRUE",
        (user_id,),
    ).fetchone()


def job_title(conn: Conn, user_id: int) -> str:
    row = conn.execute("SELECT title FROM users WHERE id = %s", (user_id,)).fetchone()
    return (row["title"] if row else "") or ""


# ------------------------------------------------------------------ everyone who can be written to

# One row for each address, whatever its capitals, from the newest account that has it.
_ACTIVE_ADDRESSES = "FROM users WHERE is_active = TRUE AND BTRIM(email) <> '' ORDER BY LOWER(BTRIM(email)), id DESC"


def active_user_emails(conn: Conn) -> list[str]:
    rows = conn.execute(f"SELECT DISTINCT ON (LOWER(BTRIM(email))) BTRIM(email) AS email {_ACTIVE_ADDRESSES}").fetchall()
    return [row["email"] for row in rows]


def active_users_as_readers(conn: Conn) -> list[Row]:
    """The same addresses in the form of a list of subscribers, with no token as there is nothing to unsubscribe from."""
    return conn.execute(
        f"SELECT DISTINCT ON (LOWER(BTRIM(email))) BTRIM(email) AS email, '' AS token {_ACTIVE_ADDRESSES}"
    ).fetchall()


def count_active_user_emails(conn: Conn) -> int:
    return returned_row(conn.execute(
        "SELECT COUNT(DISTINCT LOWER(BTRIM(email))) FROM users WHERE is_active = TRUE AND BTRIM(email) <> ''"
    ))[0]


# ------------------------------------------------------------------ registering and signing in


def username_taken(conn: Conn, username: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM users WHERE LOWER(username) = LOWER(%s) LIMIT 1", (username,)
    ).fetchone() is not None


def user_id_of(conn: Conn, username: str) -> int | None:
    row = conn.execute("SELECT id FROM users WHERE username = %s", (username,)).fetchone()
    return row["id"] if row else None


def account_to_sign_in(conn: Conn, name: str) -> Row | None:
    """The active account with this username or email address. A username comes before an address."""
    return conn.execute(
        "SELECT id, username, password_hash FROM users WHERE is_active "
        f"AND {NAMED_ACCOUNT} "
        "ORDER BY CASE WHEN LOWER(username) = LOWER(%s) THEN 0 ELSE 1 END LIMIT 1",
        (name, name, name),
    ).fetchone()


def accounts_to_reset(conn: Conn, name: str) -> list[Row]:
    """The active accounts with this username or email address that a password reset link can be sent to."""
    return conn.execute(
        "SELECT id, first_name, email FROM users "
        "WHERE is_active = TRUE AND email <> '' "
        f"  AND {NAMED_ACCOUNT} "
        "ORDER BY id ASC LIMIT 5",
        (name, name),
    ).fetchall()


# Each of these takes the password hash that was checked, and finds nothing if the password has changed since.


def lock_account_to_sign_in(conn: Conn, user_id: int, password_hash: str) -> Row | None:
    return conn.execute(
        "SELECT id, username, totp_enabled, totp_secret, COALESCE(totp_last_step, 0) AS totp_last_step "
        "FROM users WHERE id = %s AND is_active AND password_hash = %s FOR UPDATE",
        (user_id, password_hash),
    ).fetchone()


def lock_account_to_confirm(conn: Conn, user_id: int, password_hash: str) -> Row | None:
    return conn.execute(
        "SELECT totp_enabled, totp_secret, COALESCE(totp_last_step, 0) AS totp_last_step FROM users "
        "WHERE id = %s AND is_active AND password_hash = %s FOR UPDATE",
        (user_id, password_hash),
    ).fetchone()


def lock_totp_to_turn_on(conn: Conn, user_id: int, password_hash: str) -> Row | None:
    return conn.execute(
        "SELECT totp_secret FROM users WHERE id = %s AND password_hash = %s FOR UPDATE",
        (user_id, password_hash),
    ).fetchone()


def lock_totp_to_turn_off(conn: Conn, user_id: int, password_hash: str) -> Row | None:
    return conn.execute(
        "SELECT totp_enabled, totp_secret, COALESCE(totp_last_step, 0) AS totp_last_step FROM users "
        "WHERE id = %s AND password_hash = %s FOR UPDATE",
        (user_id, password_hash),
    ).fetchone()


def lock_totp_state(conn: Conn, user_id: int) -> bool:
    """Lock the account, and say whether its two-factor sign-in is on."""
    row = conn.execute("SELECT COALESCE(totp_enabled, FALSE) FROM users WHERE id = %s FOR UPDATE", (user_id,)).fetchone()
    return bool(row and row[0])


def has_working_totp(conn: Conn, user_id: int) -> bool:
    """Whether two-factor sign-in is on and has a secret to check codes with."""
    row = conn.execute("SELECT totp_enabled, totp_secret FROM users WHERE id = %s", (user_id,)).fetchone()
    return bool(row and row["totp_enabled"] and row["totp_secret"])


# ------------------------------------------------------------------ signing in with an outside service


def user_of_sso_subject(conn: Conn, subject: str) -> Row | None:
    return conn.execute(
        "SELECT id, username, is_active FROM users WHERE sso_subject = %s AND sso_subject <> ''",
        (subject,),
    ).fetchone()


def lock_unlinked_user(conn: Conn, email: str) -> Row | None:
    """The active account that has verified this address and is not tied to an outside sign-in."""
    return conn.execute(
        "SELECT id, username, is_active FROM users "
        "WHERE LOWER(email) = %s AND email_verified = TRUE "
        "AND is_active = TRUE "
        "AND (sso_subject = '' OR sso_subject IS NULL) "
        "ORDER BY id ASC LIMIT 1 FOR UPDATE",
        (email,),
    ).fetchone()


def link_sso_subject(conn: Conn, user_id: int, subject: str) -> None:
    conn.execute(
        "UPDATE users SET sso_subject = %s "
        "WHERE id = %s AND is_active = TRUE AND (sso_subject = '' OR sso_subject IS NULL)",
        (subject, user_id),
    )


def replace_applicant_password(conn: Conn, user_id: int, password_hash: str) -> bool:
    """False, with nothing changed, when the account is not an applicant's."""
    return conn.execute(
        "UPDATE users SET password_hash = %s WHERE id = %s AND role = 'applicant' RETURNING id",
        (password_hash, user_id),
    ).fetchone() is not None


def lock_holder_of_email(conn: Conn, email: str) -> Row | None:
    return conn.execute(
        "SELECT id, username, role, email_verified, COALESCE(sso_subject, '') AS sso_subject FROM users "
        "WHERE LOWER(email) = %s LIMIT 1 FOR UPDATE",
        (email,),
    ).fetchone()


def release_email(conn: Conn, user_id: int, username: str) -> None:
    """Leave the account without an address, under this username."""
    conn.execute("UPDATE users SET email = '', username = %s WHERE id = %s", (username, user_id))


def insert_sso_user(
    conn: Conn, *, username: str, email: str, password_hash: str, role: str, subject: str, email_verified: bool,
) -> Row:
    return returned_row(conn.execute(
        "INSERT INTO users (username, email, password_hash, role, sso_subject, email_verified, is_active) "
        "VALUES (%s, %s, %s, %s, %s, %s, TRUE) RETURNING id, username, is_active",
        (username, email, password_hash, role, subject, email_verified),
    ))


def saved_second_factors(conn: Conn) -> list[Row]:
    return conn.execute("SELECT username, totp_secret FROM users WHERE totp_enabled AND totp_secret <> '' ORDER BY username").fetchall()
