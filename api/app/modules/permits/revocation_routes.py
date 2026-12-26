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

"""Staff revoke a permit that is in force, and reinstate one that was revoked in error."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from ...audit import record_audit
from ...auth.sessions import require_permission
from ...db import pool
from ...field_errors import field_error
from ...rows import Conn
from .loading import get_permit_or_404
from .notices import notify_permit_staff
from .revocation import follow_permit_status, reopen_license_bills
from .schema import (
    DECIDED_PERMIT_STATUSES,
    FAILED_RENEWAL_STATUSES,
    REVOCABLE_PERMIT_STATUSES,
    REVOCATION_REASON_LIMIT,
)
from .status_changes import _describe_status_change, apply_permit_status_change, notify_permit_status_change

router = APIRouter()


class RevocationIn(BaseModel):
    reason: str = Field(default="", max_length=REVOCATION_REASON_LIMIT)


def _required_reason(body: RevocationIn, what: str) -> str:
    reason = body.reason.strip()
    if not reason:
        raise field_error(f"Enter a reason for {what} the permit.", "reason")
    return reason


def _locked_permit(conn: Conn, permit_id: int) -> dict:
    # Holds the row until the change is saved. An unknown id is refused by the read that follows.
    # harmless: holding more rows than this one would change no answer
    conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,))
    return get_permit_or_404(conn, permit_id)


def _record(conn: Conn, permit: dict, status: str, action: str, reason: str, username: str) -> None:
    """The activity log, which only staff see, and the audit log."""
    conn.execute(
        "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) VALUES (%s, %s, %s, %s)",
        (permit["id"], action, username, reason),
    )
    record_audit(
        username, "permit.status_changed", "permits", permit["permit_number"],
        f"{permit['permit_number']}: {permit['status']} -> {status}. Reason: {reason}", conn=conn,
    )


def _announce(
    conn: Conn, permit: dict, status: str, action: str, reason: str, username: str, request: Request
) -> None:
    """Tell the holder and the webhooks, and the staff who follow permits. Sent once the change is saved."""
    change = _describe_status_change(conn, permit, status, notes=reason if status == "revoked" else None)
    notify_permit_status_change(change, request=request, conn=conn)
    notify_permit_staff(
        "permits_activity", permit, f"Permit {action}", f"Reason: {reason}", username, request=request, conn=conn
    )


def _deny_waiting_renewals(conn: Conn, permit: dict, user: dict, request: Request) -> None:
    """Deny each renewal of a revoked license that still waits for a decision, and tell its holder.

    One already approved or issued is a permit of its own, which staff revoke separately. A denied one stays
    denied if the license is reinstated: the license is then due again, and can be renewed afresh.
    """
    waiting = conn.execute(
        "SELECT id FROM permits WHERE renewed_from_id = %s AND status <> ALL(%s) ORDER BY id",
        (permit["id"], list(DECIDED_PERMIT_STATUSES)),
    ).fetchall()
    note = f"The license that this application renews, {permit['permit_number']}, was revoked."
    for row in waiting:
        change = apply_permit_status_change(conn, row["id"], "denied", user, review_notes=note)
        notify_permit_status_change(change, request=request, conn=conn)


@router.post("/{permit_id}/revoke")
def revoke_permit(
    permit_id: int,
    body: RevocationIn,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    # audit-exempt: _record() calls record_audit()
    reason = _required_reason(body, "revoking")
    with pool.connection() as conn, conn.transaction():
        permit = _locked_permit(conn, permit_id)
        if permit["status"] not in REVOCABLE_PERMIT_STATUSES:
            raise HTTPException(status_code=409, detail="Only an approved or issued permit can be revoked.")
        if permit["purchased"]:
            raise HTTPException(
                status_code=409, detail="This permit came with a purchase. Cancel the purchase to revoke the permit."
            )
        conn.execute(
            "UPDATE permits SET status = 'revoked', revocation_reason = %s, revoked_from_status = %s, "
            "reviewed_by = %s, updated_at = now() WHERE id = %s",
            (reason, permit["status"], user["username"], permit_id),
        )
        follow_permit_status(conn, permit_id, "revoked", actor=user["username"])
        _record(conn, permit, "revoked", "Revoked", reason, user["username"])
        _announce(conn, permit, "revoked", "Revoked", reason, user["username"], request)
        _deny_waiting_renewals(conn, permit, user, request)
        return get_permit_or_404(conn, permit_id)


def _refuse_second_renewal(conn: Conn, permit: dict) -> None:
    """Staff may have started another renewal since this one was revoked. Only one may stand."""
    # The permit being reinstated is still revoked here, so it is not found.
    other = conn.execute(
        "SELECT permit_number FROM permits WHERE renewed_from_id = %s AND status <> ALL(%s) LIMIT 1",
        (permit["renewed_from_id"], [*FAILED_RENEWAL_STATUSES, "revoked"]),
    ).fetchone()
    if other:
        raise HTTPException(
            status_code=409,
            detail=f"Another renewal ({other['permit_number']}) of the same permit stands, so this one cannot be reinstated.",
        )


@router.post("/{permit_id}/reinstate")
def reinstate_permit(
    permit_id: int,
    body: RevocationIn,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    # audit-exempt: _record() calls record_audit()
    reason = _required_reason(body, "reinstating")
    with pool.connection() as conn, conn.transaction():
        permit = _locked_permit(conn, permit_id)
        if permit["status"] != "revoked":
            raise HTTPException(status_code=409, detail="Only a revoked permit can be reinstated.")
        previous = permit["revoked_from_status"]
        if not previous:
            raise HTTPException(
                status_code=409,
                detail="Only a permit that staff revoked here can be reinstated, not one that followed a cancelled "
                "purchase or came from past records.",
            )
        _refuse_second_renewal(conn, permit)
        conn.execute(
            "UPDATE permits SET status = %s, revocation_reason = '', revoked_from_status = '', "
            "reviewed_by = %s, updated_at = now() WHERE id = %s",
            (previous, user["username"], permit_id),
        )
        reopen_license_bills(conn, permit_id, actor=user["username"])
        _record(conn, permit, previous, "Reinstated", reason, user["username"])
        _announce(conn, permit, previous, "Reinstated", reason, user["username"], request)
        return get_permit_or_404(conn, permit_id)
