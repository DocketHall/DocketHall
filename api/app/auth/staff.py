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

"""Which staff may be told about a piece of work, or be given it."""

from ..db.rows import Conn, Row
from .roles import effective_permissions, has_permission


def staff_who_may(conn: Conn, *permissions: str) -> list[Row]:
    """The active staff with any of these permissions, by username. Anybody else could not open what they were sent."""
    rows = conn.execute(
        "SELECT id, username, role, title, trim(email) AS email, permissions FROM users "
        "WHERE is_active = TRUE AND role NOT IN ('applicant', 'read_only') ORDER BY username"
    ).fetchall()
    return [
        r for r in rows
        if any(has_permission({"permissions": effective_permissions(r["role"], r["permissions"])}, p) for p in permissions)
    ]
