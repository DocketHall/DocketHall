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

"""Module switches, saved by the Modules screen and the assistant."""
from __future__ import annotations

from psycopg.types.json import Jsonb
from ..db.request_memory import forget
from ..db.rows import Conn, returned_row


def save_module(conn: Conn, module_id: str, enabled: bool | None, features: dict) -> bool:
    """Save a module's switch and the given feature switches; return whether it is now on.

    Merged in the database: two toggles saved at the same moment must both survive.
    """
    forget("modules")
    return returned_row(conn.execute(
        "INSERT INTO core_modules (module_id, enabled, features, updated_at) "
        "VALUES (%s, COALESCE(%s, TRUE), %s, now()) "
        "ON CONFLICT (module_id) DO UPDATE SET enabled = COALESCE(%s, core_modules.enabled), "
        "features = COALESCE(core_modules.features, '{}'::jsonb) || EXCLUDED.features, updated_at = now() "
        "RETURNING enabled",
        (module_id, enabled, Jsonb(features), enabled),
    ))[0]


def save_preset(conn: Conn, module_id: str, enabled: bool, features: dict) -> None:
    """Set a module's switch and all its feature switches to what a preset says."""
    forget("modules")
    conn.execute(
        "INSERT INTO core_modules (module_id, enabled, features, updated_at) "
        "VALUES (%s, %s, %s, now()) "
        "ON CONFLICT (module_id) DO UPDATE SET enabled = EXCLUDED.enabled, features = EXCLUDED.features, updated_at = now()",
        (module_id, enabled, Jsonb(features)),
    )


def fold_module(conn: Conn, old: str, *, into: str, features: tuple[str, ...]) -> None:
    """For a migration: a module becomes these features of another. What the city had switched off stays off."""
    forget("modules")
    conn.execute(
        "UPDATE core_modules kept SET features = COALESCE(kept.features, '{}'::jsonb) || ("
        "SELECT jsonb_object_agg(key, old.enabled AND COALESCE((old.features->>key)::boolean, TRUE)) FROM unnest(%s::text[]) AS key"
        ") FROM core_modules old WHERE kept.module_id = %s AND old.module_id = %s",
        (list(features), into, old),
    )
    conn.execute("DELETE FROM core_modules WHERE module_id = %s", (old,))
