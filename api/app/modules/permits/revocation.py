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

"""What follows when a permit is taken back or refused."""
from __future__ import annotations

from ...audit import record_audit
from ...rows import Conn


def cancel_scheduled_inspections(conn: Conn, permit_id: int, *, actor: str, permit_status: str) -> None:
    """Take the visits that are still to come out of the inspection queue. Each stays on the permit as cancelled."""
    rows = conn.execute(
        "UPDATE permit_inspections SET result = 'cancelled' WHERE permit_id = %s AND result = 'scheduled' "
        "RETURNING inspection_type",
        (permit_id,),
    ).fetchall()
    for row in rows:
        note = f"{row['inspection_type']} -> cancelled (permit {permit_status})"
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Inspection Updated', %s, %s)",
            (permit_id, actor, note),
        )
        record_audit(actor, "permits.inspection_updated", "permits", str(permit_id), note, conn=conn)


def follow_permit_status(conn: Conn, permit_id: int, status: str, *, actor: str) -> None:
    """What else changes when staff move a permit to this status."""
    # Nothing is authorized on a denied permit. A closed or expired one may still need its final visit.
    if status == "denied":
        cancel_scheduled_inspections(conn, permit_id, actor=actor, permit_status=status)
