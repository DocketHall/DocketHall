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

"""Tables and first-start setup for accounts."""
import logging
import secrets

from ..env import is_managed_hosting, read_env_or_file, settings as env_settings
from ..rows import Conn
from ..tenant_state import get_current_tenant_slug
from .config import is_demo_mode
from .passwords import hash_password

TABLES = """
CREATE TABLE users (
    id                  BIGSERIAL PRIMARY KEY,
    username            TEXT NOT NULL UNIQUE,
    email               TEXT NOT NULL DEFAULT '',
    first_name          TEXT NOT NULL DEFAULT '',
    last_name           TEXT NOT NULL DEFAULT '',
    title               TEXT NOT NULL DEFAULT '',
    password_hash       TEXT NOT NULL,
    role                TEXT NOT NULL DEFAULT 'read_only'
        CONSTRAINT users_role_allowed CHECK (role IN (
            'admin', 'admin_staff', 'non_admin_staff', 'council_member', 'applicant', 'read_only'
        )),
    permissions         JSONB NOT NULL DEFAULT '[]'::jsonb,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    is_default_password BOOLEAN NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_login_at       TIMESTAMPTZ,
    sso_subject         TEXT NOT NULL DEFAULT '',
    email_verified      BOOLEAN NOT NULL DEFAULT FALSE,
    totp_secret         TEXT NOT NULL DEFAULT '',
    totp_enabled        BOOLEAN NOT NULL DEFAULT FALSE,
    totp_last_step      BIGINT NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX users_lower_email_uniq ON users (LOWER(email)) WHERE email <> '';
CREATE UNIQUE INDEX users_lower_username_uniq ON users (LOWER(username));

CREATE TABLE sessions (
    -- SHA-256 of the cookie value; the token itself is never stored.
    token_hash         TEXT PRIMARY KEY,
    user_id            BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at         TIMESTAMPTZ NOT NULL,
    reauthenticated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX sessions_user_id_idx ON sessions (user_id);

CREATE TABLE password_reset_tokens (
    token_hash TEXT PRIMARY KEY,
    user_id    BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    email      TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    used_at    TIMESTAMPTZ
);
CREATE INDEX password_reset_tokens_uid_idx ON password_reset_tokens (user_id);

CREATE TABLE email_verification_tokens (
    token_hash TEXT PRIMARY KEY,
    user_id    BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    email      TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL,
    used_at    TIMESTAMPTZ
);
CREATE INDEX email_verification_tokens_uid_idx ON email_verification_tokens (user_id);

CREATE TABLE oidc_states (
    state      TEXT PRIMARY KEY,
    nonce      TEXT NOT NULL,
    verifier   TEXT NOT NULL,
    next_url   TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


def add_defaults(conn: Conn) -> None:
    """Add the first administrator."""
    if get_current_tenant_slug() != "default":
        # The server's first password opens the first city only. This one stays unknown until issue_first_password().
        _add_admin(conn, secrets.token_urlsafe(24), must_change=True)
        return
    initial_pw = read_env_or_file("ADMIN_INITIAL_PASSWORD")
    if not initial_pw:
        if is_managed_hosting() and not is_demo_mode() and env_settings.civicdesk_test_pg.strip() != "1":
            initial_pw = secrets.token_urlsafe(24)
            logging.getLogger(__name__).warning(
                "ADMIN_INITIAL_PASSWORD unset in managed hosting; generated random non-default admin password."
            )
        elif (
            is_demo_mode()
            or env_settings.civicdesk_test_pg.strip() == "1"
            or env_settings.allow_default_admin_password
        ):
            initial_pw = "admin"
        else:
            raise RuntimeError(
                "ADMIN_INITIAL_PASSWORD or ADMIN_INITIAL_PASSWORD_FILE must be configured before first startup "
                "(or set ALLOW_DEFAULT_ADMIN_PASSWORD=true for local development)"
            )
    _add_admin(conn, initial_pw, must_change=initial_pw == "admin")
    if initial_pw == "admin":
        logging.getLogger(__name__).warning(
            "Default 'admin' password seeded; set ADMIN_INITIAL_PASSWORD or change it immediately."
        )


def _add_admin(conn: Conn, password: str, *, must_change: bool) -> None:
    conn.execute(
        "INSERT INTO users (username, password_hash, role, is_default_password, email_verified) "
        "VALUES ('admin', %s, 'admin', %s, TRUE)",
        (hash_password(password), must_change),
    )


def issue_first_password(conn: Conn) -> str:
    """Give the current city's new `admin` account a password of its own, to be changed at the first sign-in."""
    password = secrets.token_urlsafe(18)
    conn.execute(
        "UPDATE users SET password_hash = %s, is_default_password = TRUE WHERE username = 'admin'",
        (hash_password(password),),
    )
    return password


def delete_expired_sessions(conn: Conn) -> None:
    conn.execute("DELETE FROM sessions WHERE expires_at < now()")
