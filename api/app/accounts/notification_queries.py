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

"""The SQL that remembers which action items each person has resolved."""
from __future__ import annotations

from ..db.rows import Conn


def resolved_keys(conn: Conn, user_id: int, most: int) -> set[str]:
    rows = conn.execute(
        "SELECT item_key FROM user_notification_resolutions "
        "WHERE user_id = %s AND resolved_at >= now() - interval '90 days' "
        "ORDER BY resolved_at DESC, item_key DESC LIMIT %s",
        (user_id, most),
    ).fetchall()
    return {row["item_key"] for row in rows}


def resolve(conn: Conn, user_id: int, item_key: str) -> None:
    conn.execute(
        """
        INSERT INTO user_notification_resolutions (user_id, item_key)
        VALUES (%s, %s)
        ON CONFLICT (user_id, item_key) DO UPDATE SET resolved_at = now()
        """,
        (user_id, item_key),
    )


def forget_old_resolutions(conn: Conn, user_id: int, most: int) -> None:
    """Drop those that are too old to count, and all but the newest `most`."""
    conn.execute(
        "DELETE FROM user_notification_resolutions "
        "WHERE user_id = %s AND ("
        "  resolved_at < now() - interval '90 days' "
        "  OR item_key NOT IN ("
        "    SELECT item_key FROM user_notification_resolutions "
        "    WHERE user_id = %s ORDER BY resolved_at DESC, item_key DESC LIMIT %s"
        "  )"
        ")",
        (user_id, user_id, most),
    )
