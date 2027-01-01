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

"""Files that could not be deleted, kept to be tried again. ``backup/storage_admin.py`` does the trying.

The functions that take ``conn`` work on the active city's rows.
"""
import logging

from ..db import separate_connection
from ..db.rows import Conn, Row
from ..tenancy import tenant_object_key
from .tenant import TenantStorage

logger = logging.getLogger(__name__)


def queue(key: str, error: Exception) -> None:
    """Note that this file is still stored. It is saved at once, whatever becomes of the caller's work."""
    try:
        TenantStorage._scope_key(key)  # one that this city may not delete would fail for ever
        with separate_connection() as conn:
            conn.execute(
                "INSERT INTO storage_removals (object_key, last_error) VALUES (%s, %s) "
                "ON CONFLICT (object_key) DO UPDATE SET last_error = EXCLUDED.last_error",
                (tenant_object_key(key), describe(error)),
            )
    except Exception:
        logger.error("A file that could not be deleted could not be queued either: %s", key, exc_info=True)


def describe(error: Exception) -> str:
    return f"{type(error).__name__}: {error}"[:500]


def due(conn: Conn, limit: int) -> list[str]:
    rows = conn.execute(
        "SELECT object_key FROM storage_removals WHERE next_attempt_at <= now() ORDER BY next_attempt_at, object_key LIMIT %s",
        (limit,),
    ).fetchall()
    return [row["object_key"] for row in rows]


def waiting(conn: Conn, limit: int) -> list[Row]:
    return conn.execute(
        "SELECT object_key, queued_at, attempts, last_error FROM storage_removals ORDER BY queued_at, object_key LIMIT %s",
        (limit,),
    ).fetchall()


def forget(conn: Conn, keys: list[str]) -> None:
    if keys:
        conn.execute("DELETE FROM storage_removals WHERE object_key = ANY(%s)", (keys,))


def put_off(conn: Conn, key: str, error: str) -> None:
    """Wait twice as long after each failure, up to a day. A file is never given up on."""
    conn.execute(
        "UPDATE storage_removals SET attempts = attempts + 1, last_error = %s, "
        "next_attempt_at = now() + LEAST(interval '1 minute' * power(2, LEAST(attempts, 11)), interval '1 day') "
        "WHERE object_key = %s",
        (error, key),
    )
