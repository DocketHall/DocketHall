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
from ...payments.bill_queries import restore_revocation_waivers, waive_for_revocation
from ...rows import Conn, Row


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
    # Nothing is authorized on a denied or withdrawn permit. A closed or expired one may still need its final visit.
    if status in ("denied", "withdrawn"):
        cancel_scheduled_inspections(conn, permit_id, actor=actor, permit_status=status)


def _audit_waived(conn: Conn, bills: list[Row], *, actor: str, why: str) -> None:
    for bill in bills:
        kept = f"; ${bill['paid_cents'] / 100:.2f} already paid stays recorded" if bill["paid_cents"] else ""
        record_audit(
            actor, "bill.waived", "municipal_bills", str(bill["id"]), f"{bill['reference_number']}: {why}{kept}", conn=conn
        )


def follow_contractor_status(conn: Conn, contractor_id: int, status: str, *, actor: str) -> None:
    """A revoked contractor owes nothing more on registration renewals. Reinstated, they owe it again.

    Call it after each save of the status, whether or not it changed: doing it twice changes nothing.
    """
    renewal_bills = f"REN-CTR-{contractor_id}-"
    if status == "revoked":
        waived = waive_for_revocation(conn, renewal_bills)
        _audit_waived(conn, waived, actor=actor, why="waived, the contractor's registration is revoked")
        return
    for bill in restore_revocation_waivers(conn, renewal_bills):
        record_audit(
            actor, "bill.reopened", "municipal_bills", str(bill["id"]),
            f"{bill['reference_number']}: open again, the contractor is no longer revoked", conn=conn,
        )


def waive_bill_of_renewed_license(conn: Conn, permit_id: int, *, actor: str) -> None:
    """A revoked renewal is final, so the city no longer asks for the fee to renew the license it renewed."""
    row = conn.execute("SELECT renewed_from_id FROM permits WHERE id = %s", (permit_id,)).fetchone()
    # A permit that renewed none has None here, which no bill's reference holds.
    waived = waive_for_revocation(conn, f"REN-LIC-{row['renewed_from_id'] if row else None}-")
    _audit_waived(conn, waived, actor=actor, why="waived, the renewal of this license was revoked")
