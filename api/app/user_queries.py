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

"""Account changes shared by the Users screen and the assistant."""
from __future__ import annotations

from .writes import update_row
from .rows import Conn, Row


def update_user(conn: Conn, user_id: int, changes: dict, returning: str) -> Row | None:
    return update_row(conn, "users", changes, {"id": user_id}, returning)


def end_sessions(conn: Conn, user_id: int) -> None:
    conn.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))


def drop_reset_tokens(conn: Conn, user_id: int) -> None:
    conn.execute("DELETE FROM password_reset_tokens WHERE user_id = %s AND used_at IS NULL", (user_id,))
