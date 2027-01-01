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
from ..db.rows import Conn
from ..db.tenant_state import get_current_tenant_slug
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
    totp_last_step      BIGINT NOT NULL DEFAULT 0,
    phone               TEXT NOT NULL DEFAULT '',
    preferred_contact   TEXT NOT NULL DEFAULT ''
        CONSTRAINT users_preferred_contact_allowed CHECK (preferred_contact IN ('', 'email', 'phone', 'text'))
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

CREATE TABLE personal_access_tokens (
    id           BIGSERIAL PRIMARY KEY,
    user_id      BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name         TEXT NOT NULL,
    token_prefix TEXT NOT NULL,
    token_hash   TEXT NOT NULL UNIQUE,
    scopes       JSONB NOT NULL DEFAULT '[]'::jsonb,
    access_mode  TEXT NOT NULL DEFAULT 'read'
        CONSTRAINT personal_access_tokens_access_mode_allowed CHECK (access_mode IN ('read', 'read_write')),
    expires_at   TIMESTAMPTZ NOT NULL,
    last_used_at TIMESTAMPTZ,
    last_used_ip TEXT NOT NULL DEFAULT '',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    revoked_at   TIMESTAMPTZ
);
CREATE INDEX personal_access_tokens_user_id_idx ON personal_access_tokens (user_id);

CREATE TABLE oidc_states (
    state      TEXT PRIMARY KEY,
    nonce      TEXT NOT NULL,
    verifier   TEXT NOT NULL,
    next_url   TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE user_addresses (
    id         BIGSERIAL PRIMARY KEY,
    user_id    BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    label      TEXT NOT NULL,
    line1      TEXT NOT NULL,
    line2      TEXT NOT NULL DEFAULT '',
    city       TEXT NOT NULL,
    state      TEXT NOT NULL,
    zip_code   TEXT NOT NULL,
    connection TEXT NOT NULL
        CONSTRAINT user_addresses_connection_allowed
        CHECK (connection IN ('owner', 'renter', 'manager', 'business', 'other')),
    is_mailing BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX user_addresses_user_id_idx ON user_addresses (user_id);
CREATE UNIQUE INDEX user_addresses_one_mailing_uniq ON user_addresses (user_id) WHERE is_mailing;

CREATE TABLE residency_settings (
    id              INTEGER PRIMARY KEY DEFAULT 1
        CONSTRAINT residency_settings_id_single_row CHECK (id = 1),
    enabled         BOOLEAN NOT NULL DEFAULT FALSE,
    connections     TEXT[] NOT NULL DEFAULT '{owner,renter}',
    must_live_there BOOLEAN NOT NULL DEFAULT TRUE,
    owner_years     INTEGER NOT NULL DEFAULT 3
        CONSTRAINT residency_settings_owner_years_allowed CHECK (owner_years BETWEEN 1 AND 10),
    renter_years    INTEGER NOT NULL DEFAULT 1
        CONSTRAINT residency_settings_renter_years_allowed CHECK (renter_years BETWEEN 1 AND 10),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE address_verifications (
    id              BIGSERIAL PRIMARY KEY,
    user_id         BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    address_id      BIGINT REFERENCES user_addresses(id) ON DELETE SET NULL,
    address_text    TEXT NOT NULL,
    household_key   TEXT NOT NULL,
    connection      TEXT NOT NULL,
    lives_there     BOOLEAN NOT NULL DEFAULT FALSE,
    status          TEXT NOT NULL DEFAULT 'waiting'
        CONSTRAINT address_verifications_status_allowed
        CHECK (status IN ('waiting', 'approved', 'declined', 'ended', 'cancelled')),
    proof_kind      TEXT NOT NULL
        CONSTRAINT address_verifications_proof_kind_allowed
        CHECK (proof_kind IN ('utility_bill', 'lease', 'tax_statement', 'photo_id', 'other')),
    proof_file_key  TEXT NOT NULL DEFAULT '',
    proof_file_name TEXT NOT NULL DEFAULT '',
    reason          TEXT NOT NULL DEFAULT '',
    requested_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    decided_by      TEXT NOT NULL DEFAULT '',
    decided_at      TIMESTAMPTZ,
    expires_on      DATE
);
CREATE INDEX address_verifications_user_idx ON address_verifications (user_id);
CREATE INDEX address_verifications_household_idx ON address_verifications (household_key) WHERE status = 'approved';
CREATE UNIQUE INDEX address_verifications_one_waiting_uniq ON address_verifications (address_id) WHERE status = 'waiting';
CREATE UNIQUE INDEX address_verifications_one_approved_uniq ON address_verifications (address_id) WHERE status = 'approved';
"""


def add_defaults(conn: Conn) -> None:
    """Add the first administrator."""
    if get_current_tenant_slug() != "default":
        # The server's first password opens the first city only. This one stays unknown until issue_first_password().
        _add_admin(conn, secrets.token_urlsafe(24), must_change=True)
        return
    initial_pw = read_env_or_file("ADMIN_INITIAL_PASSWORD")
    if not initial_pw:
        if is_managed_hosting() and not is_demo_mode() and env_settings.dockethall_test_pg.strip() != "1":
            initial_pw = secrets.token_urlsafe(24)
            logging.getLogger(__name__).warning(
                "ADMIN_INITIAL_PASSWORD unset in managed hosting; generated random non-default admin password."
            )
        elif (
            is_demo_mode()
            or env_settings.dockethall_test_pg.strip() == "1"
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
