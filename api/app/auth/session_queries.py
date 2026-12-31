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

"""Sessions, one-time links and single sign-on states, for the sign-in screens."""
from __future__ import annotations

import secrets
from datetime import timedelta

from ..db.rows import Conn, Row
from .config import SESSION_MAX_LIFETIME, SESSION_TTL, session_token_hash


def start_session(conn: Conn, user_id: int, *, signed_in_ago: int = 0) -> str:
    """Open a session and return its token. `signed_in_ago` is how many seconds old the proof of identity is."""
    token = secrets.token_urlsafe(32)
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, expires_at, reauthenticated_at) "
        "VALUES (%s, %s, now() + %s, now() - make_interval(secs => %s))",
        (session_token_hash(token), user_id, SESSION_TTL, signed_in_ago),
    )
    # Every way of signing in ends here, registering included, so the Users list is never wrong about it.
    conn.execute("UPDATE users SET last_login_at = now() WHERE id = %s", (user_id,))
    return token


def end_session(conn: Conn, token: str) -> None:
    conn.execute("DELETE FROM sessions WHERE token_hash = %s", (session_token_hash(token),))


def end_other_sessions(conn: Conn, user_id: int, token: str) -> None:
    conn.execute(
        "DELETE FROM sessions WHERE user_id = %s AND token_hash <> %s", (user_id, session_token_hash(token))
    )


def mark_reauthenticated(conn: Conn, token: str) -> None:
    conn.execute("UPDATE sessions SET reauthenticated_at = now() WHERE token_hash = %s", (session_token_hash(token),))


def extend_session(conn: Conn, token: str) -> Row | None:
    """Move the end of an open session, up to its longest life. None when it has ended."""
    return conn.execute(
        "UPDATE sessions SET expires_at = GREATEST(expires_at, LEAST(now() + %s, created_at + %s)) "
        "WHERE token_hash = %s AND expires_at > now() RETURNING expires_at",
        (SESSION_TTL, SESSION_MAX_LIFETIME, session_token_hash(token)),
    ).fetchone()


def new_reset_token(conn: Conn, user_id: int, email: str, ttl: timedelta) -> str:
    """Replace the account's unused password reset links with a new one."""
    token = secrets.token_urlsafe(32)
    conn.execute("DELETE FROM password_reset_tokens WHERE user_id = %s AND used_at IS NULL", (user_id,))
    conn.execute(
        "INSERT INTO password_reset_tokens (token_hash, user_id, email, expires_at) VALUES (%s, %s, %s, now() + %s)",
        (session_token_hash(token), user_id, email, ttl),
    )
    return token


def lock_reset_token(conn: Conn, token_hash: str) -> Row | None:
    """A password reset link that still works, with its account. Only the link is locked."""
    return conn.execute(
        "SELECT t.user_id, u.username, u.role, COALESCE(t.email, '') AS token_email, COALESCE(u.email, '') AS email "
        "FROM password_reset_tokens t "
        "JOIN users u ON u.id = t.user_id "
        "WHERE t.token_hash = %s AND t.used_at IS NULL AND t.expires_at > now() AND u.is_active = TRUE "
        "FOR UPDATE OF t",
        (token_hash,),
    ).fetchone()


def reset_token_state(conn: Conn, token_hash: str) -> Row | None:
    """Whether a password reset link was used and whether it still works, with the role of its account."""
    return conn.execute(
        "SELECT u.role, t.used_at IS NOT NULL AS used, t.expires_at > now() AND u.is_active "
        "AND (t.email = '' OR LOWER(BTRIM(t.email)) = LOWER(BTRIM(u.email))) AS works "
        "FROM password_reset_tokens t JOIN users u ON u.id = t.user_id WHERE t.token_hash = %s",
        (token_hash,),
    ).fetchone()


def claim_reset_token(conn: Conn, token_hash: str) -> bool:
    """Use up a password reset link. False if it was used or has expired."""
    return conn.execute(
        "UPDATE password_reset_tokens SET used_at = now() "
        "WHERE token_hash = %s AND used_at IS NULL AND expires_at > now() RETURNING user_id",
        (token_hash,),
    ).fetchone() is not None


def lock_verification_token(conn: Conn, token_hash: str) -> Row | None:
    """An email verification link that still works, with its account. Only the link is locked."""
    return conn.execute(
        "SELECT t.user_id, t.email AS token_email, u.username, u.email "
        "FROM email_verification_tokens t "
        "JOIN users u ON u.id = t.user_id "
        "WHERE t.token_hash = %s AND t.used_at IS NULL AND t.expires_at > now() AND u.is_active = TRUE "
        "FOR UPDATE OF t",
        (token_hash,),
    ).fetchone()


def claim_verification_token(conn: Conn, token_hash: str) -> bool:
    """Use up an email verification link. False if it was used or has expired."""
    return conn.execute(
        "UPDATE email_verification_tokens SET used_at = now() "
        "WHERE token_hash = %s AND used_at IS NULL AND expires_at > now() RETURNING user_id",
        (token_hash,),
    ).fetchone() is not None


def verification_waiting(conn: Conn, user_id: int, email: str) -> bool:
    """Whether a link that still works was made for this address."""
    # harmless: an address belongs to one account, so asking for the account as well only narrows what the address finds
    return conn.execute(
        "SELECT 1 FROM email_verification_tokens "
        "WHERE user_id = %s AND LOWER(email) = LOWER(%s) AND used_at IS NULL AND expires_at > now()",
        (user_id, email),
    ).fetchone() is not None


def drop_verification_tokens(conn: Conn, user_id: int) -> None:
    conn.execute("DELETE FROM email_verification_tokens WHERE user_id = %s AND used_at IS NULL", (user_id,))


def save_oidc_state(conn: Conn, state: str, nonce: str, verifier: str, next_url: str, ttl_seconds: int) -> None:
    """Remember a sign-in sent to the identity provider, and forget those that never came back."""
    conn.execute("DELETE FROM oidc_states WHERE created_at < now() - make_interval(secs => %s)", (ttl_seconds,))
    conn.execute(
        "INSERT INTO oidc_states (state, nonce, verifier, next_url) VALUES (%s, %s, %s, %s)",
        (state, nonce, verifier, next_url),
    )


def take_oidc_state(conn: Conn, state: str, ttl_seconds: int) -> Row | None:
    """The saved sign-in for a state, which works once. None if it is unknown or too old."""
    return conn.execute(
        "DELETE FROM oidc_states WHERE state = %s AND created_at >= now() - make_interval(secs => %s) "
        "RETURNING nonce, verifier, next_url",
        (state, ttl_seconds),
    ).fetchone()


def has_two_factor(conn: Conn, user_id: int) -> bool:
    row = conn.execute("SELECT totp_enabled FROM users WHERE id = %s", (user_id,)).fetchone()
    return bool(row and row["totp_enabled"])
