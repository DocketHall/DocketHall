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

from ....saving.ask_first import ask_first
from ....auth.sessions import require_permission
from ....db import pool
from ....db.rows import Conn, Row
from ....messages.told import who_is_told
from ..loading import get_permit_or_404
from ..notices import notify_permit_staff
from .revocation import reopen_license_bills
from ..schema import (
    DECIDED_PERMIT_STATUSES,
    FAILED_RENEWAL_STATUSES,
    REVOCABLE_PERMIT_STATUSES,
)
from .changes import move_permit, notify_permit_status_change
from ..inspections.visit_rules import visits_cancelled
from ..applications.whose_permit import resolve_applicant_email
from ....text.words import words_for
from ..staff_answers import PermitDetailOut

router = APIRouter()


def _locked_permit(conn: Conn, permit_id: int) -> dict:
    # Holds the row until the change is saved. An unknown id is refused by the read that follows.
    # harmless: holding more rows than this one would change no answer
    conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,))
    return get_permit_or_404(conn, permit_id)


def _move(conn: Conn, permit: dict, status: str, action: str, reason: str, username: str, request: Request) -> str:
    """Change the status, keep the reason in both logs, and tell the holder, the webhooks and the staff who follow permits.

    Answers in words whether the holder was emailed.
    """
    change = move_permit(
        conn, permit, status, username,
        log=(action, reason), why=f". Reason: {reason}", notes=reason if status == "revoked" else "",
    )
    told = notify_permit_status_change(change, conn=conn)
    notify_permit_staff(
        "permits_activity", permit, f"Permit {action}", f"Reason: {reason}", username, request=request, conn=conn
    )
    return told


def _waiting_renewals(conn: Conn, permit_id: int) -> list[Row]:
    """The renewals of this license that nobody has decided on yet."""
    return conn.execute(
        "SELECT id, permit_number FROM permits WHERE renewed_from_id = %s AND status <> ALL(%s) ORDER BY id FOR UPDATE",
        (permit_id, list(DECIDED_PERMIT_STATUSES)),
    ).fetchall()


def _deny_renewals(conn: Conn, waiting: list[Row], permit: dict, user: dict) -> None:
    """Deny the renewals of a revoked license that still wait for a decision, and tell their holders.

    One already approved or issued is a permit of its own, which staff revoke separately. A denied one stays
    denied if the license is reinstated: the license is then due again, and can be renewed afresh.
    """
    note = f"The license that this application renews, {permit['permit_number']}, was revoked."
    for row in waiting:
        # Staff were told of this before they revoked the license, so they are not asked again.
        renewal = get_permit_or_404(conn, row["id"])
        conn.execute("UPDATE permits SET review_notes = %s, reviewed_by = %s WHERE id = %s", (note, user["username"], row["id"]))
        notify_permit_status_change(move_permit(conn, renewal, "denied", user["username"], notes=note), conn=conn)


def _ask_before_revoking(conn: Conn, permit: dict, waiting: list[Row]) -> str:
    """Answers the reason, which the applicant reads."""
    return ask_first(
        "permits.revoke", f"Revoke permit {permit['permit_number']}?",
        because=[
            "The permit stops being valid.",
            who_is_told(conn, [resolve_applicant_email(conn, permit)], "your reason"),
            visits_cancelled(permit),
            f"{', '.join(renewal['permit_number'] for renewal in waiting)} would renew it and will be denied." if waiting else "",
            "An open bill to renew it is waived. Money already received stays recorded and can be refunded.",
        ],
        button="Revoke Permit", danger=True, reason="Reason (the applicant can read it, the public cannot)",
    )


def _ask_before_reinstating(conn: Conn, permit: dict) -> str:
    return ask_first(
        "permits.reinstate", f"Reinstate permit {permit['permit_number']}?",
        because=[
            f"The permit goes back to {words_for('permit_status', permit['revoked_from_status'])}. Bills that the revocation waived are opened again.",
            who_is_told(conn, [resolve_applicant_email(conn, permit)], "that the revocation is withdrawn"),
            "Cancelled inspections stay cancelled, so schedule them again.",
        ],
        button="Reinstate Permit", reason="Reason (staff can read it, the applicant cannot)",
    )


@router.post("/{permit_id}/revoke", response_model=PermitDetailOut, response_model_exclude_unset=True)
def revoke_permit(
    permit_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    # audit-exempt: move_permit() calls record_audit()
    with pool.connection() as conn, conn.transaction():
        permit = _locked_permit(conn, permit_id)
        if permit["status"] not in REVOCABLE_PERMIT_STATUSES:
            raise HTTPException(status_code=409, detail="Only an approved or issued permit can be revoked.")
        if permit["purchased"]:
            raise HTTPException(
                status_code=409, detail="This permit came with a purchase. Cancel the purchase to revoke the permit."
            )
        waiting = _waiting_renewals(conn, permit_id)
        reason = _ask_before_revoking(conn, permit, waiting)
        conn.execute(
            "UPDATE permits SET revocation_reason = %s, revoked_from_status = %s, reviewed_by = %s WHERE id = %s",
            (reason, permit["status"], user["username"], permit_id),
        )
        told = _move(conn, permit, "revoked", "Revoked", reason, user["username"], request)
        _deny_renewals(conn, waiting, permit, user)
        return {**get_permit_or_404(conn, permit_id), "told": told}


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


@router.post("/{permit_id}/reinstate", response_model=PermitDetailOut, response_model_exclude_unset=True)
def reinstate_permit(
    permit_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    # audit-exempt: move_permit() calls record_audit()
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
        reason = _ask_before_reinstating(conn, permit)
        conn.execute(
            "UPDATE permits SET revocation_reason = '', revoked_from_status = '', reviewed_by = %s WHERE id = %s",
            (user["username"], permit_id),
        )
        told = _move(conn, permit, previous, "Reinstated", reason, user["username"], request)
        reopen_license_bills(conn, permit_id, actor=user["username"])
        return {**get_permit_or_404(conn, permit_id), "told": told}
