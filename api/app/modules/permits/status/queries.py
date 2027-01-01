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

"""The SQL behind revoking and reinstating a permit. The rules are in revocation_routes."""
from __future__ import annotations

from ....db.rows import Conn, Row
from ..schema import DECIDED_PERMIT_STATUSES, FAILED_RENEWAL_STATUSES


def lock_waiting_renewals(conn: Conn, permit_id: int) -> list[Row]:
    """The renewals of this license that nobody has decided on yet."""
    return conn.execute(
        "SELECT id, permit_number FROM permits WHERE renewed_from_id = %s AND status <> ALL(%s) ORDER BY id FOR UPDATE",
        (permit_id, list(DECIDED_PERMIT_STATUSES)),
    ).fetchall()


def standing_renewal(conn: Conn, renewed_from_id: int | None) -> str | None:
    """The number of a renewal of this permit that did not fail and is not revoked."""
    row = conn.execute(
        "SELECT permit_number FROM permits WHERE renewed_from_id = %s AND status <> ALL(%s) LIMIT 1",
        (renewed_from_id, [*FAILED_RENEWAL_STATUSES, "revoked"]),
    ).fetchone()
    return row["permit_number"] if row else None


def set_review(conn: Conn, permit_id: int, notes: str, username: str) -> None:
    conn.execute("UPDATE permits SET review_notes = %s, reviewed_by = %s WHERE id = %s", (notes, username, permit_id))


def record_revocation(conn: Conn, permit_id: int, reason: str, from_status: str, username: str) -> None:
    conn.execute(
        "UPDATE permits SET revocation_reason = %s, revoked_from_status = %s, reviewed_by = %s WHERE id = %s",
        (reason, from_status, username, permit_id),
    )


def forget_revocation(conn: Conn, permit_id: int, username: str) -> None:
    conn.execute(
        "UPDATE permits SET revocation_reason = '', revoked_from_status = '', reviewed_by = %s WHERE id = %s",
        (username, permit_id),
    )
