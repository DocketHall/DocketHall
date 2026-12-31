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

"""The SQL behind the screens for Google Cloud, outgoing email, print and mail, and who is told about what.

What other features also use is in ``queries.py``. Keys are encrypted before they come here, and still are when they leave.
"""
from __future__ import annotations

from datetime import datetime

from psycopg.types.json import Jsonb

from ..db.rows import Conn, Row

# ------------------------------------------------------------------ Google Cloud


def google_cloud_state(conn: Conn) -> Row | None:
    return conn.execute(
        "SELECT enabled, api_key, project_id, validated_at, last_status, updated_by, updated_at "
        "FROM core_integrations WHERE provider = 'google_cloud'"
    ).fetchone()


def google_cloud_settings(conn: Conn) -> Row | None:
    return conn.execute(
        "SELECT enabled, api_key, project_id, validated_at, last_status "
        "FROM core_integrations WHERE provider = 'google_cloud'"
    ).fetchone()


def google_cloud_key(conn: Conn) -> Row | None:
    return conn.execute(
        "SELECT api_key FROM core_integrations WHERE provider = 'google_cloud'"
    ).fetchone()


def save_checked_google_cloud(conn: Conn, *, enabled: bool, api_key: str, project_id: str, status: str, username: str) -> None:
    """Save the settings with a key that Google has just accepted."""
    conn.execute(
        """
        INSERT INTO core_integrations
            (provider, enabled, api_key, project_id, validated_at, last_status, updated_by, updated_at)
        VALUES ('google_cloud', %s, %s, %s, now(), %s, %s, now())
        ON CONFLICT (provider) DO UPDATE SET
            enabled = EXCLUDED.enabled,
            api_key = EXCLUDED.api_key,
            project_id = EXCLUDED.project_id,
            validated_at = now(),
            last_status = EXCLUDED.last_status,
            updated_by = EXCLUDED.updated_by,
            updated_at = now()
        """,
        (enabled, api_key, project_id, status, username),
    )


def save_google_cloud(
    conn: Conn, *, enabled: bool, api_key: str, project_id: str, validated_at: datetime | None, status: str, username: str,
) -> None:
    conn.execute(
        """
        INSERT INTO core_integrations
            (provider, enabled, api_key, project_id, validated_at, last_status, updated_by, updated_at)
        VALUES ('google_cloud', %s, %s, %s, %s, %s, %s, now())
        ON CONFLICT (provider) DO UPDATE SET
            enabled = EXCLUDED.enabled,
            api_key = EXCLUDED.api_key,
            project_id = EXCLUDED.project_id,
            validated_at = EXCLUDED.validated_at,
            last_status = EXCLUDED.last_status,
            updated_by = EXCLUDED.updated_by,
            updated_at = now()
        """,
        (enabled, api_key, project_id, validated_at, status, username),
    )


def note_google_key_check(conn: Conn, *, valid: bool, status: str, username: str) -> None:
    conn.execute(
        "UPDATE core_integrations SET "
        "validated_at = CASE WHEN %s THEN now() ELSE validated_at END, "
        "last_status = %s, updated_by = %s, updated_at = now() "
        "WHERE provider = 'google_cloud'",
        (valid, status, username),
    )


# ------------------------------------------------------------------ outgoing email


def seed_mail_settings(conn: Conn, *, password: str, sender: str, config: dict, replace: bool) -> None:
    """Save the server's settings. The city's own are kept unless `replace`."""
    conflict_clause = (
        "ON CONFLICT (provider) DO UPDATE SET enabled = TRUE, api_key = EXCLUDED.api_key, "
        "project_id = EXCLUDED.project_id, config = EXCLUDED.config, "
        "last_status = 'Managed by environment', updated_by = 'system', updated_at = now()"
        if replace
        else "ON CONFLICT (provider) DO NOTHING"
    )
    conn.execute(
        "INSERT INTO core_integrations "
        "(provider, enabled, api_key, project_id, config, last_status, updated_by, updated_at) "
        "VALUES ('gmail_smtp', TRUE, %s, %s, %s, 'Seeded from environment', 'system', now()) "
        + conflict_clause,
        (password, sender, Jsonb(config)),
    )


def mail_state(conn: Conn) -> Row | None:
    return conn.execute(
        "SELECT enabled, api_key, project_id, config, validated_at, last_status, updated_by, updated_at "
        "FROM core_integrations WHERE provider = 'gmail_smtp'"
    ).fetchone()


def mail_settings(conn: Conn) -> Row | None:
    return conn.execute(
        "SELECT enabled, api_key, project_id, config FROM core_integrations WHERE provider = 'gmail_smtp'"
    ).fetchone()


def mail_settings_to_test(conn: Conn) -> Row | None:
    return conn.execute(
        "SELECT api_key, project_id, config FROM core_integrations WHERE provider = 'gmail_smtp'"
    ).fetchone()


def save_mail_settings(conn: Conn, *, enabled: bool, password: str, sender: str, config: dict, username: str) -> None:
    conn.execute(
        """
        INSERT INTO core_integrations
            (provider, enabled, api_key, project_id, config, last_status, updated_by, updated_at)
        VALUES ('gmail_smtp', %s, %s, %s, %s, 'Saved', %s, now())
        ON CONFLICT (provider) DO UPDATE SET
            enabled = EXCLUDED.enabled,
            api_key = EXCLUDED.api_key,
            project_id = EXCLUDED.project_id,
            config = EXCLUDED.config,
            last_status = 'Saved',
            updated_by = EXCLUDED.updated_by,
            updated_at = now()
        """,
        (enabled, password, sender, Jsonb(config), username),
    )


def note_test_email_sent(conn: Conn, status: str, username: str) -> None:
    conn.execute(
        "UPDATE core_integrations SET validated_at = now(), last_status = %s, updated_by = %s, updated_at = now() "
        "WHERE provider = 'gmail_smtp'",
        (status, username),
    )


def note_test_email_failed(conn: Conn, status: str, username: str) -> None:
    conn.execute(
        "UPDATE core_integrations SET last_status = %s, updated_by = %s, updated_at = now() "
        "WHERE provider = 'gmail_smtp'",
        (status, username),
    )


# ------------------------------------------------------------------ print and mail


def print_mail_state(conn: Conn) -> Row | None:
    return conn.execute(
        "SELECT enabled, api_key, config, last_status, updated_by, updated_at "
        "FROM core_integrations WHERE provider = 'print_mail'"
    ).fetchone()


def print_mail_settings(conn: Conn) -> Row | None:
    return conn.execute(
        "SELECT enabled, api_key, config FROM core_integrations WHERE provider = 'print_mail'"
    ).fetchone()


def save_print_mail(conn: Conn, *, enabled: bool, api_key: str, config: dict, username: str) -> None:
    conn.execute(
        """
        INSERT INTO core_integrations
            (provider, enabled, api_key, config, last_status, updated_by, updated_at)
        VALUES ('print_mail', %s, %s, %s, 'Saved', %s, now())
        ON CONFLICT (provider) DO UPDATE SET
            enabled = EXCLUDED.enabled,
            api_key = EXCLUDED.api_key,
            config = EXCLUDED.config,
            last_status = 'Saved',
            updated_by = EXCLUDED.updated_by,
            updated_at = now()
        """,
        (enabled, api_key, Jsonb(config), username),
    )


# ------------------------------------------------------------------ who is told about what


def add_alert_choices(conn: Conn, username: str) -> None:
    """Make sure there is a row to lock."""
    conn.execute(
        "INSERT INTO core_integrations (provider, enabled, config, updated_by, updated_at) "
        "VALUES ('email_routing', TRUE, '{}'::jsonb, %s, now()) "
        "ON CONFLICT (provider) DO NOTHING",
        (username,),
    )


def lock_alert_choices(conn: Conn) -> Row | None:
    return conn.execute(
        "SELECT config FROM core_integrations WHERE provider = 'email_routing' FOR UPDATE"
    ).fetchone()


def save_alert_choices(conn: Conn, rules: dict, username: str) -> None:
    conn.execute(
        """
        UPDATE core_integrations
        SET config = %s, updated_by = %s, updated_at = now()
        WHERE provider = 'email_routing'
        """,
        (Jsonb(rules), username),
    )
