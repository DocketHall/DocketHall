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

from ..db import pool, raw_connection
from ..env import is_managed_hosting, read_env_or_file, settings as env_settings
from ..locks import AdvisoryLock
from .config import is_demo_mode
from .passwords import hash_password, verify_password
from .platform_support import PLATFORM_REVOCATION_SCHEMA
from .. import migrations

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id             BIGSERIAL PRIMARY KEY,
    username       TEXT NOT NULL UNIQUE,
    email          TEXT NOT NULL DEFAULT '',
    first_name     TEXT NOT NULL DEFAULT '',
    last_name      TEXT NOT NULL DEFAULT '',
    title          TEXT NOT NULL DEFAULT '',
    password_hash  TEXT NOT NULL,
    role           TEXT NOT NULL DEFAULT 'read_only',
    permissions         JSONB NOT NULL DEFAULT '[]'::jsonb,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    is_default_password BOOLEAN NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_login_at       TIMESTAMPTZ
);
ALTER TABLE users ADD COLUMN IF NOT EXISTS role TEXT NOT NULL DEFAULT 'read_only';
ALTER TABLE users ADD COLUMN IF NOT EXISTS permissions JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE users ADD COLUMN IF NOT EXISTS email TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS first_name TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS last_name TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS title TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS is_default_password BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS sso_subject TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verified BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS totp_secret TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS totp_enabled BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE users ADD COLUMN IF NOT EXISTS totp_last_step BIGINT NOT NULL DEFAULT 0;
CREATE UNIQUE INDEX IF NOT EXISTS users_lower_email_uniq ON users (LOWER(email)) WHERE email <> '';
CREATE UNIQUE INDEX IF NOT EXISTS users_lower_username_uniq ON users (LOWER(username));
CREATE TABLE IF NOT EXISTS sessions (
    token_hash         TEXT PRIMARY KEY,          -- sha256 of the cookie value; raw token never stored
    user_id            BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at         TIMESTAMPTZ NOT NULL,
    reauthenticated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE sessions ADD COLUMN IF NOT EXISTS reauthenticated_at TIMESTAMPTZ NOT NULL DEFAULT now();
CREATE INDEX IF NOT EXISTS sessions_user_id_idx ON sessions(user_id);
CREATE TABLE IF NOT EXISTS password_reset_tokens (
    token_hash  TEXT PRIMARY KEY,
    user_id     BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    email       TEXT NOT NULL DEFAULT '',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at  TIMESTAMPTZ NOT NULL,
    used_at     TIMESTAMPTZ
);
ALTER TABLE password_reset_tokens ADD COLUMN IF NOT EXISTS email TEXT NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS password_reset_tokens_uid_idx ON password_reset_tokens(user_id);
CREATE TABLE IF NOT EXISTS email_verification_tokens (
    token_hash  TEXT PRIMARY KEY,
    user_id     BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    email       TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at  TIMESTAMPTZ NOT NULL,
    used_at     TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS email_verification_tokens_uid_idx ON email_verification_tokens(user_id);
CREATE TABLE IF NOT EXISTS oidc_states (
    state       TEXT PRIMARY KEY,
    nonce       TEXT NOT NULL,
    verifier    TEXT NOT NULL,
    next_url    TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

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
            'admin', 'admin_staff', 'non_admin_staff', 'council_member', 'applicant', 'read_only', 'staff_member'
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


def bootstrap() -> None:
    """Create auth tables and seed the default admin user if it doesn't exist."""
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.AUTH_SCHEMA,))  # safe with >1 replica
        migrations.run_baseline(conn, SCHEMA)
        existing_admin = conn.execute(
            "SELECT role, password_hash FROM users WHERE username = 'admin'"
        ).fetchone()
        if not existing_admin:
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
            conn.execute(
                "INSERT INTO users (username, password_hash, role, is_default_password, email_verified) "
                "VALUES (%s, %s, 'admin', %s, TRUE)",
                ("admin", hash_password(initial_pw), initial_pw == "admin"),
            )
            if initial_pw == "admin":
                logging.getLogger(__name__).warning(
                    "Default 'admin' password seeded; set ADMIN_INITIAL_PASSWORD or change it immediately."
                )
        else:
            is_def = verify_password("admin", existing_admin["password_hash"])
            conn.execute(
                "UPDATE users SET is_default_password = %s WHERE username = 'admin'",
                (is_def,),
            )
        conn.execute("UPDATE users SET role = 'admin_staff' WHERE role = 'staff_member'")
        conn.execute("DELETE FROM sessions WHERE expires_at < now()")
    with raw_connection() as rconn:
        rconn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.AUTH_BOOTSTRAP,))
        rconn.execute(PLATFORM_REVOCATION_SCHEMA)
        rconn.execute("DELETE FROM public.revoked_platform_tokens WHERE expires_at < now()")
