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

"""Messages on a permit."""
from fastapi import APIRouter, Depends, HTTPException, Request

from ...env import settings as env_settings
from ...auth.roles import has_permission
from ...auth.sessions import require_permission
from ...db import pool
from ...mail import send_direct_email
from .notices import (
    notify_permit_staff,
    resolve_applicant_email,
)
from .loading import check_permit_access, get_permit_or_404
from .schema import FINISHED_PERMIT_STATUSES
from .workflow import reopen_on_applicant_resubmission
from .models import (
    PermitMessageIn,
)

router = APIRouter()


_MAX_MESSAGES_PER_PERMIT = env_settings.max_messages_per_permit


# ------------------------------------------------------------------ messages
def add_permit_message(permit_id: int, body: PermitMessageIn, user: dict, *, request: Request | None = None) -> dict:
    """Add a message or an internal note to a permit, and tell the other side."""
    text = body.body.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Message text is required")
    is_mgr = has_permission(user, "permits.manage")
    internal = bool(body.is_internal and is_mgr)
    with pool.connection() as conn, conn.transaction():
        conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,))
        permit = get_permit_or_404(conn, permit_id)
        check_permit_access(permit, user)
        if not is_mgr and permit["status"] in FINISHED_PERMIT_STATUSES:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot post messages on a {permit['status']} permit",
            )
        if not is_mgr:
            msg_row = conn.execute(
                "SELECT COUNT(*) FROM permit_messages WHERE permit_id = %s",
                (permit_id,),
            ).fetchone()
            msg_count = msg_row[0] if msg_row else 0
            if isinstance(msg_count, int) and msg_count >= _MAX_MESSAGES_PER_PERMIT:
                raise HTTPException(
                    status_code=429,
                    detail=f"Maximum number of messages per permit reached ({_MAX_MESSAGES_PER_PERMIT})",
                )
        applicant_email = resolve_applicant_email(conn, permit)
        conn.execute(
            "INSERT INTO permit_messages (permit_id, sender_username, sender_role, is_internal, body) "
            "VALUES (%s, %s, %s, %s, %s)",
            (permit_id, user["username"], user["role"], internal, text),
        )
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, %s, %s, %s)",
            (permit_id, "Internal Note Added" if internal else "Message Sent", user["username"], text[:120]),
        )
        # audit-exempt: two-way permit messaging logged in permit_activity_log
        if not is_mgr:
            reopen_on_applicant_resubmission(conn, permit_id, user["username"])
        updated = get_permit_or_404(conn, permit_id, include_internal=is_mgr)
        notify_permit_staff(
            "permits_activity",
            updated,
            "Internal Note Added" if internal else "New Permit Message",
            text[:300],
            user["username"],
            request=request,
            conn=conn,
        )
        if is_mgr and not internal and applicant_email and user["id"] != permit.get("applicant_user_id"):
            send_direct_email(
                [applicant_email],
                f"[DocketHall] New Message on Permit {permit['permit_number']}",
                f"{user['username']} sent a message regarding permit {permit['permit_number']} ({permit['property_address']}):\n\n{text}",
                link_path="/app#my-permits",
                request=request,
                conn=conn,
            )
    return updated


@router.post("/{permit_id}/messages", status_code=201)
def post_permit_message(
    permit_id: int,
    body: PermitMessageIn,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    return add_permit_message(permit_id, body, user, request=request)
