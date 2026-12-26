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

"""Public comments on agendas."""
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from ...audit import record_audit
from ...auth.sessions import current_user, db_user_id
from ...auth.config import require_not_demo_mode
from ...db import pool
from ...mail import send_notification_email
from ...public_limits import client_key
from ...public_names import comment_display_name
from ...rate_limit import get_client_ip
from ...registry import require_public_card_enabled
from ...tenancy import get_current_tenant_slug
from ...rows import Conn, returned_row
from .helpers import (
    is_council_finalized,
    get_staff_user,
)
from .participation import COMMENTS_CLOSED, comments_open, meeting_of
from .answers import SubmittedCommentOut

router = APIRouter()


class PublicCommentIn(BaseModel):
    agenda_item_id: int | None = None
    author_name: str = Field(default="", max_length=200)
    author_address: str = Field(default="", max_length=300)
    body: str = Field(..., max_length=5000)


class CommentStatusPatch(BaseModel):
    status: Literal["approved", "hidden"]


_MAX_PUBLIC_COMMENTS_PER_AGENDA = 200


_MAX_PUBLIC_COMMENTS_PER_USER_PER_AGENDA = 10


# Several accounts can share one address, as at city hall or a library.
_MAX_PUBLIC_COMMENTS_PER_CLIENT_PER_AGENDA = 50


_COMMENT_NOTIFY_COOLDOWN_SECONDS = 300.0


_COMMENT_NOTIFY_LAST: dict[tuple[str, int], float] = {}


_COMMENT_NOTIFY_LOCK = __import__("threading").Lock()


def _should_send_comment_notification(agenda_id: int) -> bool:
    now = __import__("time").monotonic()
    key = (get_current_tenant_slug() or "default", agenda_id)
    with _COMMENT_NOTIFY_LOCK:
        last = _COMMENT_NOTIFY_LAST.get(key)
        if last is not None and now - last < _COMMENT_NOTIFY_COOLDOWN_SECONDS:
            return False
        _COMMENT_NOTIFY_LAST[key] = now
        return True


def _require_room(conn: Conn, agenda_id: int, user_id: int, client: str) -> None:
    """Refuse one more comment when the agenda, the account or the connection has sent its share."""
    sent = returned_row(conn.execute(
        "SELECT COUNT(*) FILTER (WHERE status != 'hidden') AS in_all, "
        "       COUNT(*) FILTER (WHERE author_user_id = %s) AS from_user, "
        "       COUNT(*) FILTER (WHERE client_key = %s AND status != 'hidden') AS from_client "
        "FROM agenda_public_comments WHERE agenda_id = %s",
        (user_id, client, agenda_id),
    ))
    if sent["in_all"] >= _MAX_PUBLIC_COMMENTS_PER_AGENDA:
        raise HTTPException(status_code=429, detail="Public comment limit reached for this agenda")
    if sent["from_user"] >= _MAX_PUBLIC_COMMENTS_PER_USER_PER_AGENDA:
        raise HTTPException(status_code=429, detail="You have reached the public comment limit for this agenda")
    if sent["from_client"] >= _MAX_PUBLIC_COMMENTS_PER_CLIENT_PER_AGENDA:
        raise HTTPException(
            status_code=429,
            detail="Too many comments have come from this connection. Please send your comment to the clerk.",
        )


@router.post(
    "/public/{agenda_id}/comments", status_code=201, dependencies=[Depends(require_public_card_enabled("agendas"))],
    response_model=SubmittedCommentOut,
    response_model_exclude_unset=True,
)
def submit_public_comment(
    agenda_id: int,
    body: PublicCommentIn,
    request: Request,
):
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Please sign in to submit an online public comment")
    comment_text = body.body.strip()
    if len(comment_text) < 3:
        raise HTTPException(status_code=400, detail="Please enter a comment of at least 3 characters")
    with pool.connection() as conn, conn.transaction():
        if not is_council_finalized(conn, agenda_id):
            raise HTTPException(status_code=404, detail="Published agenda not found")
        if not comments_open(conn, *meeting_of(conn, agenda_id)):
            raise HTTPException(status_code=409, detail=COMMENTS_CLOSED)
        # The comment is always tied to the signed-in account; the typed name only sets what the public sees.
        try:
            author_name = comment_display_name(conn, user, body.author_name)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        conn.execute("SELECT id FROM agendas WHERE id = %s FOR UPDATE", (agenda_id,))
        client = client_key(get_client_ip(request), f"agenda-comment:{agenda_id}")
        _require_room(conn, agenda_id, user["id"], client)
        item_title = ""
        if body.agenda_item_id is not None:
            ok = conn.execute(
                "SELECT title FROM agenda_items WHERE id = %s AND agenda_id = %s",
                (body.agenda_item_id, agenda_id),
            ).fetchone()
            if not ok:
                raise HTTPException(status_code=400, detail="Invalid agenda item selected")
            item_title = ok["title"] or ""
        row = returned_row(conn.execute(
            "INSERT INTO agenda_public_comments "
            "(agenda_id, agenda_item_id, author_user_id, author_name, author_email, author_address, body, client_key) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
            "RETURNING id, created_at",
            (
                agenda_id,
                body.agenda_item_id,
                db_user_id(user),
                author_name,
                user.get("email", ""),
                body.author_address.strip(),
                comment_text,
                client,
            ),
        ))
        if _should_send_comment_notification(agenda_id):
            send_notification_email(
                "agendas_public_comment",
                f"[DocketHall] New Public Comment on Agenda #{agenda_id}",
                f"Author: {author_name}\nAccount: {user['username']}\nItem: {item_title or 'General Comment'}\nComment: {comment_text}",
                link_path=f"/app#agendas/{agenda_id}",
                request=request,
                conn=conn,
                not_to=user.get("email", ""),
            )
    record_audit(user["username"], "agenda.public_comment_submitted", "agendas", agenda_id, f"Submitted public comment #{row['id']}")
    return {
        "id": row["id"],
        "agenda_item_id": body.agenda_item_id,
        "item_title": item_title,
        "author_name": author_name,
        "body": comment_text,
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "status": "approved",
    }


@router.get("/{agenda_id}/comments")
def list_agenda_comments_staff(agenda_id: int, _: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT c.id, c.agenda_item_id, i.position, i.title, c.author_name, c.author_email, "
            "c.author_address, c.body, c.status, c.created_at, u.username "
            "FROM agenda_public_comments c "
            "LEFT JOIN agenda_items i ON i.id = c.agenda_item_id "
            "LEFT JOIN users u ON u.id = c.author_user_id "
            "WHERE c.agenda_id = %s ORDER BY c.id DESC",
            (agenda_id,),
        ).fetchall()
    return [
        {
            "id": r["id"],
            "agenda_item_id": r["agenda_item_id"],
            "item_position": r["position"],
            "item_title": r["title"] or "",
            "author_name": r["author_name"],
            "author_email": r["author_email"],
            "author_address": r["author_address"],
            "body": r["body"],
            "status": r["status"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "author_username": r["username"] or "",
        }
        for r in rows
    ]


@router.patch("/{agenda_id}/comments/{comment_id}")
def update_agenda_comment_status(
    agenda_id: int,
    comment_id: int,
    body: CommentStatusPatch,
    user: dict = Depends(get_staff_user),
):
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE agenda_public_comments SET status = %s WHERE id = %s AND agenda_id = %s RETURNING id",
            (body.status, comment_id, agenda_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Comment not found")
    record_audit(user["username"], "agenda.comment_moderated", "agendas", agenda_id, f"Comment #{comment_id} -> {body.status}")
    return {"id": comment_id, "status": body.status}


@router.delete("/{agenda_id}/comments/{comment_id}")
def delete_agenda_comment(
    agenda_id: int,
    comment_id: int,
    user: dict = Depends(get_staff_user),
):
    require_not_demo_mode("Deleting agenda public comments")
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM agenda_public_comments WHERE id = %s AND agenda_id = %s RETURNING id",
            (comment_id, agenda_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Comment not found")
    record_audit(user["username"], "agenda.comment_deleted", "agendas", agenda_id, f"Deleted comment #{comment_id}")
    return {"deleted": True}
