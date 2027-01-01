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

from ..activity import log_activity
from ....values.money import format_cents
from ....audit import record_audit
from ....payments.bill_queries import restore_revocation_waivers, waive_for_revocation
from ....db.rows import Conn, Row
from ..renewals.bills import contractor_bill_start, license_bill_start
from ....text.words import in_sentence


def cancel_scheduled_inspections(conn: Conn, permit_id: int, *, actor: str, permit_status: str) -> None:
    """Take the visits that are still to come out of the inspection queue. Each stays on the permit as cancelled."""
    rows = conn.execute(
        "UPDATE permit_inspections SET result = 'cancelled' WHERE permit_id = %s AND result = 'scheduled' "
        "RETURNING inspection_type",
        (permit_id,),
    ).fetchall()
    for row in rows:
        note = f"{row['inspection_type']} -> cancelled (permit {in_sentence('permit_status', permit_status)})"
        log_activity(conn, permit_id, "Inspection Updated", actor, note)
        record_audit(actor, "permits.inspection_updated", "permits", str(permit_id), note, conn=conn)


def follow_permit_status(conn: Conn, permit_id: int, status: str, *, actor: str) -> None:
    """What else changes when staff move a permit to this status."""
    # Nothing is authorized on a denied, withdrawn or revoked permit. A closed or expired one may still need its
    # final visit.
    if status in ("denied", "withdrawn", "revoked"):
        cancel_scheduled_inspections(conn, permit_id, actor=actor, permit_status=status)
    if status == "revoked":
        _waive_license_bills(conn, permit_id, actor=actor)


def _audit_waived(conn: Conn, bills: list[Row], *, actor: str, why: str) -> None:
    for bill in bills:
        kept = f"; {format_cents(bill['paid_cents'])} already paid stays recorded" if bill["paid_cents"] else ""
        record_audit(
            actor, "bill.waived", "municipal_bills", str(bill["id"]), f"{bill['reference_number']}: {why}{kept}", conn=conn
        )


def follow_contractor_status(conn: Conn, contractor_id: int, status: str, *, actor: str) -> None:
    """A revoked contractor owes nothing more on registration renewals. Reinstated, they owe it again.

    Call it after each save of the status, whether or not it changed: doing it twice changes nothing.
    """
    renewal_bills = contractor_bill_start(contractor_id)
    if status == "revoked":
        waived = waive_for_revocation(conn, renewal_bills)
        _audit_waived(conn, waived, actor=actor, why="waived, the contractor's registration is revoked")
        return
    for bill in restore_revocation_waivers(conn, renewal_bills):
        record_audit(
            actor, "bill.reopened", "municipal_bills", str(bill["id"]),
            f"{bill['reference_number']}: open again, the contractor is no longer revoked", conn=conn,
        )


def _renewed_license(conn: Conn, permit_id: int) -> int | None:
    row = conn.execute("SELECT renewed_from_id FROM permits WHERE id = %s", (permit_id,)).fetchone()
    return row["renewed_from_id"] if row else None


def _waive_license_bills(conn: Conn, permit_id: int, *, actor: str) -> None:
    """The city stops asking for the fee to renew a revoked license.

    A revoked renewal is final, so that is also the license it renewed.
    """
    own = waive_for_revocation(conn, license_bill_start(permit_id))
    _audit_waived(conn, own, actor=actor, why="waived, this license was revoked")
    # A permit that renewed none has None here, which no bill's reference holds.
    renewed = waive_for_revocation(conn, license_bill_start(_renewed_license(conn, permit_id)))
    _audit_waived(conn, renewed, actor=actor, why="waived, the renewal of this license was revoked")


def reopen_license_bills(conn: Conn, permit_id: int, *, actor: str) -> None:
    """Undo what revoking this permit waived. Call it after the permit has its old status back.

    A license's bill stays waived while the license, or any renewal of it, is still revoked.
    """
    for license_id in (permit_id, _renewed_license(conn, permit_id)):
        still_revoked = conn.execute(
            "SELECT 1 FROM permits WHERE (id = %s OR renewed_from_id = %s) AND status = 'revoked' LIMIT 1",
            (license_id, license_id),
        ).fetchone()
        if still_revoked:
            continue
        for bill in restore_revocation_waivers(conn, license_bill_start(license_id)):
            record_audit(
                actor, "bill.reopened", "municipal_bills", str(bill["id"]),
                f"{bill['reference_number']}: open again, the permit was reinstated", conn=conn,
            )
