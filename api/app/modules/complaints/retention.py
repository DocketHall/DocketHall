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

"""Deleting closed complaints once the city's retention period is over."""
from __future__ import annotations

from ...db.rows import Conn, returned_row


def delete_old_complaints(conn: Conn, years: int) -> tuple[int, list[str]]:
    """Delete complaints closed longer than this. Returns how many, and the stored files to remove afterwards."""
    conn.execute(
        "SELECT id FROM complaints "
        "WHERE status IN ('resolved', 'dismissed') "
        "AND updated_at < now() - make_interval(years => %s) "
        "FOR UPDATE",
        (years,),
    ).fetchall()
    keys: list[str] = []
    if returned_row(conn.execute("SELECT to_regclass('complaint_documents')"))[0]:
        keys = [
            r[0]
            for r in conn.execute(
                "SELECT cd.object_key "
                "FROM complaint_documents cd "
                "JOIN complaints c ON c.id = cd.complaint_id "
                "WHERE c.status IN ('resolved', 'dismissed') "
                "AND c.updated_at < now() - make_interval(years => %s) "
                "AND cd.object_key <> '' "
                "FOR UPDATE OF cd",
                (years,),
            ).fetchall()
        ]
    deleted = conn.execute(
        "DELETE FROM complaints "
        "WHERE status IN ('resolved', 'dismissed') "
        "AND updated_at < now() - make_interval(years => %s)",
        (years,),
    )
    return deleted.rowcount or 0, keys
