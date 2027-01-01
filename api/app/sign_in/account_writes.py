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

"""What the sign-in screens change on an account."""
from psycopg.types.json import Jsonb

from ..messages import mail
from ..auth.usernames import sign_in_name
from ..db.rows import Conn, Row, returned_row


def record_sign_in(conn: Conn, user_id: int, totp_step: int | None) -> None:
    conn.execute(
        "UPDATE users SET last_login_at = now(), totp_last_step = COALESCE(%s, totp_last_step) WHERE id = %s",
        (totp_step, user_id),
    )


def reuse_demo_account(conn: Conn, user_id: int, role: str, permissions: list[str]) -> None:
    conn.execute(
        "UPDATE users SET is_active = TRUE, role = %s, permissions = %s, last_login_at = now() WHERE id = %s",
        (role, Jsonb(permissions), user_id),
    )


def create_demo_account(conn: Conn, username: str, password_hash: str, role: str, permissions: list[str], email: str) -> int:
    return returned_row(conn.execute(
        "INSERT INTO users (username, password_hash, role, permissions, email, is_active, is_default_password, last_login_at) "
        "VALUES (%s, %s, %s, %s, %s, TRUE, FALSE, now()) RETURNING id",
        (username, password_hash, role, Jsonb(permissions), email),
    ))[0]


def create_applicant(conn: Conn, username: str, email: str, first_name: str, last_name: str, password_hash: str) -> int:
    return returned_row(conn.execute(
        "INSERT INTO users (username, email, first_name, last_name, password_hash, role, email_verified) "
        "VALUES (%s, %s, %s, %s, %s, 'applicant', FALSE) RETURNING id",
        (username, email, first_name, last_name, password_hash),
    ))[0]


def mark_email_verified(conn: Conn, user_id: int, email: str) -> None:
    conn.execute(
        "UPDATE users SET email_verified = TRUE WHERE id = %s AND LOWER(email) = LOWER(%s)",
        (user_id, email),
    )


def save_totp_secret(conn: Conn, user_id: int, encrypted_secret: str) -> None:
    """A secret that is waiting for its first code."""
    conn.execute(
        "UPDATE users SET totp_secret = %s, totp_enabled = FALSE WHERE id = %s",
        (encrypted_secret, user_id),
    )


def turn_on_totp(conn: Conn, user_id: int, step: int) -> None:
    conn.execute(
        "UPDATE users SET totp_enabled = TRUE, totp_last_step = %s WHERE id = %s",
        (step, user_id),
    )


def turn_off_totp(conn: Conn, user_id: int) -> None:
    conn.execute(
        "UPDATE users SET totp_enabled = FALSE, totp_secret = '', totp_last_step = 0 WHERE id = %s",
        (user_id,),
    )


def remember_totp_step(conn: Conn, user_id: int, step: int) -> None:
    conn.execute("UPDATE users SET totp_last_step = %s WHERE id = %s", (step, user_id))


def tell_password_changed(conn: Conn, user_id: int, *, by_staff: bool = False) -> None:
    """Warn the account's owner, at the address on file, that the password is not what it was."""
    row = conn.execute("SELECT email, first_name FROM users WHERE id = %s", (user_id,)).fetchone()
    if not row or not row["email"]:
        return
    mail.send_direct_email(
        [row["email"]],
        "Your password was changed",
        f"Hello{' ' + row['first_name'] if row['first_name'] else ''},\n\n"
        f"The password of your DocketHall account was just changed{' by city staff' if by_staff else ''}.\n\n"
        "If you did not expect this, use “Forgot password?” on the sign-in page now, and tell City Hall.",
        conn=conn,
    )


def tell_email_changed(conn: Conn, before: Row, new_email: str) -> None:
    """Warn the address that an account had until now, in case somebody else changed it.

    One that nobody confirmed may belong to a stranger.
    """
    if not (before["email"] and before["email_verified"]):
        return
    signs_in = "This address does not sign in any more."
    if sign_in_name(before["username"], new_email).lower() == before["email"].lower():  # it has no address now
        signs_in = "The name that signs in stays the same."
    mail.send_direct_email(
        [before["email"]],
        "Your account's email address was changed",
        f"The email address of the DocketHall account {before['username']} was just changed. Its messages no longer come here. "
        f"{signs_in}\n\nIf you did not expect this, tell City Hall.",
        conn=conn,
    )


def change_password_hash(conn: Conn, user_id: int, old_hash: str, new_hash: str, new_password: str) -> bool:
    """False when the account was disabled or got another password since ``old_hash`` was read."""
    changed = conn.execute(
        "UPDATE users SET password_hash = %s, is_default_password = %s "
        "WHERE id = %s AND is_active AND password_hash = %s RETURNING id",
        (new_hash, new_password == "admin", user_id, old_hash),
    ).fetchone()
    if changed:
        tell_password_changed(conn, user_id)
    return bool(changed)


def reset_password_hash(conn: Conn, user_id: int, new_hash: str, new_password: str, verified_email: bool) -> None:
    conn.execute(
        "UPDATE users SET password_hash = %s, is_default_password = %s, "
        "email_verified = CASE WHEN %s THEN TRUE ELSE email_verified END "
        "WHERE id = %s",
        (new_hash, new_password == "admin", verified_email, user_id),
    )
    tell_password_changed(conn, user_id)
