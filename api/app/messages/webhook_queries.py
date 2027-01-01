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

"""The SQL behind the webhooks a city sets up. Their secrets are encrypted."""
from __future__ import annotations

from psycopg.types.json import Jsonb

from ..db.rows import Conn, Row, returned_row

_COLUMNS = "id, name, target_url, secret, events, enabled, created_by, created_at, updated_at"


def enabled_webhooks(conn: Conn) -> list[Row]:
    return conn.execute("SELECT id, name, events FROM outbound_webhooks WHERE enabled = TRUE").fetchall()


def enabled_webhook_address(conn: Conn, webhook_id: int) -> Row | None:
    return conn.execute(
        "SELECT target_url, secret FROM outbound_webhooks WHERE id = %s AND enabled = TRUE", (webhook_id,)
    ).fetchone()


def count_webhooks(conn: Conn) -> int:
    return returned_row(conn.execute("SELECT COUNT(*) FROM outbound_webhooks"))[0]


def all_webhooks(conn: Conn) -> list[Row]:
    return conn.execute(f"SELECT {_COLUMNS} FROM outbound_webhooks ORDER BY id DESC").fetchall()


def recent_deliveries(conn: Conn) -> list[Row]:
    return conn.execute(
        "SELECT d.id, d.webhook_id, d.event_type, d.payload, d.status_code, d.response_body, "
        "d.success, d.error_message, d.delivered_at, w.name AS webhook_name "
        "FROM outbound_webhook_deliveries d "
        "JOIN outbound_webhooks w ON w.id = d.webhook_id "
        "ORDER BY d.id DESC LIMIT 30"
    ).fetchall()


def insert_webhook(
    conn: Conn, *, name: str, target_url: str, secret: str, events: list[str], enabled: bool, username: str,
) -> Row:
    return returned_row(conn.execute(
        "INSERT INTO outbound_webhooks (name, target_url, secret, events, enabled, created_by) "
        f"VALUES (%s, %s, %s, %s, %s, %s) RETURNING {_COLUMNS}",
        (name, target_url, secret, Jsonb(events), enabled, username),
    ))


def lock_webhook(conn: Conn, webhook_id: int) -> Row | None:
    return conn.execute("SELECT name, secret FROM outbound_webhooks WHERE id = %s FOR UPDATE", (webhook_id,)).fetchone()


def update_webhook(
    conn: Conn, webhook_id: int, *, name: str | None, target_url: str | None, secret: str, events: list[str] | None,
    enabled: bool | None,
) -> Row:
    """Save the secret, and what else is not None."""
    return returned_row(conn.execute(
        "UPDATE outbound_webhooks SET "
        "name = COALESCE(%s, name), "
        "target_url = COALESCE(%s, target_url), "
        "secret = %s, "
        "events = COALESCE(%s, events), "
        "enabled = COALESCE(%s, enabled), "
        "updated_at = now() "
        f"WHERE id = %s RETURNING {_COLUMNS}",
        (name, target_url, secret, None if events is None else Jsonb(events), enabled, webhook_id),
    ))


def delete_webhook(conn: Conn, webhook_id: int) -> Row | None:
    """Returns its name, or None if there was no such webhook."""
    return conn.execute(
        "DELETE FROM outbound_webhooks WHERE id = %s RETURNING id, name",
        (webhook_id,),
    ).fetchone()


def webhook_to_test(conn: Conn, webhook_id: int) -> Row | None:
    return conn.execute(
        "SELECT id, name, target_url, secret FROM outbound_webhooks WHERE id = %s",
        (webhook_id,),
    ).fetchone()


def saved_secrets(conn: Conn) -> list[Row]:
    return conn.execute("SELECT name, secret FROM outbound_webhooks WHERE secret <> '' ORDER BY name").fetchall()
