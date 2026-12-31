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

"""The history shown on a permit."""
from ...db.rows import Conn


def log_activity(conn: Conn, permit_id: int, action: str, username: str, note: str) -> None:
    conn.execute(
        "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) VALUES (%s, %s, %s, %s)",
        (permit_id, action, username, note),
    )
