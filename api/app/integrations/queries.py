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

"""Saved settings of outside services, one row per provider, for the features that use one."""
from __future__ import annotations

from psycopg.types.json import Jsonb

from ..credentials.crypto import decrypt_secret
from ..db.rows import Conn, Row
from ..saving.writes import NOW, upsert_row


def saved_providers(conn: Conn, *providers: str) -> dict[str, Row]:
    """The settings of those that have any, by name. Keys are still encrypted."""
    rows = conn.execute(
        "SELECT provider, enabled, api_key, config FROM core_integrations WHERE provider = ANY(%s)", (list(providers),)
    ).fetchall()
    return {row["provider"]: row for row in rows}


def every_provider(conn: Conn) -> list[Row]:
    """Keys are still encrypted."""
    return conn.execute("SELECT provider, api_key, config FROM core_integrations ORDER BY provider").fetchall()


def saved_key(conn: Conn, provider: str) -> str:
    """Its key or password, decrypted, or "" when there is none."""
    row = saved_providers(conn, provider).get(provider)
    return decrypt_secret(row["api_key"]) if row else ""


def lock_providers(conn: Conn, *providers: str) -> None:
    conn.execute("SELECT 1 FROM core_integrations WHERE provider = ANY(%s) FOR UPDATE", (list(providers),))


def save_provider(conn: Conn, provider: str, values: dict, *, only_when_new: tuple[str, ...] = ()) -> None:
    """Write the named columns; the others stay. `only_when_new` columns are set only on the first save."""
    upsert_row(
        conn, "core_integrations", "provider", {"provider": provider, **values, "updated_at": NOW},
        only_when_new=only_when_new,
    )


def merge_provider_config(conn: Conn, provider: str, config: dict) -> None:
    """Add these keys to a provider's settings. A provider with no row yet gets one, switched off."""
    conn.execute(
        "INSERT INTO core_integrations (provider, enabled, config, updated_at) VALUES (%s, FALSE, %s, now()) "
        "ON CONFLICT (provider) DO UPDATE SET config = core_integrations.config || EXCLUDED.config",
        (provider, Jsonb(config)),
    )


def forget_provider_key(conn: Conn, provider: str) -> None:
    """Remove the saved key and keep the other settings."""
    conn.execute("UPDATE core_integrations SET api_key = '' WHERE provider = %s", (provider,))


def delete_provider(conn: Conn, provider: str) -> None:
    conn.execute("DELETE FROM core_integrations WHERE provider = %s", (provider,))
