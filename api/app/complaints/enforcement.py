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

"""Administrative Complaints module (City Code Section 618): intake, private complainant
data protection (MN Stat. 13.44), public complaint log book, investigation reports,
Notice of Violation (<=60-day deadline), Council referral, and final resolution.
"""
import logging
import hashlib
import hmac
import io
import os
import re
import secrets
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from psycopg import sql

from ..audit import record_audit
from ..auth.sessions import current_user, require_permission
from ..auth.roles import has_permission
from ..auth.config import require_not_demo_mode
from ..blog_utils import strip_image_metadata
from ..civic_time import city_now, city_today
from ..storage import (
    document_bucket,
    document_storage,
    remove_storage_objects,
    safe_inline_media_type,
    staged_object,
    validate_document_upload,
)
from ..db import pool
from ..rows import Conn, Row, returned_row
from ..tenancy import tenant_object_key
from ..mail import send_notification_email


from .models import FiledComplaintOut, PublicComplaintOut
from .helpers import (
    ComplaintDocumentPatch,
    ComplaintMessageIn,
    MESSAGE_ACTIVITY_NOTE,
    NoticeOfViolationIn,
    _SELECT_COLS,
    fetch_activity,
    fetch_docs,
    fetch_messages,
    hash_upload_token,
    load_staff_case,
    serialize_private,
    serialize_public,
)
from .schema import MAX_COMPLAINT_DOC_BYTES, VALID_DOC_CATEGORIES, _SAFE_FILENAME_RE, load_complaint_settings
from ..registry import is_public_card_enabled
from .. import mail, storage

logger = logging.getLogger(__name__)

router = APIRouter()

VIOLATION_TIME_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(T[0-9]{2}:[0-9]{2})?")

@router.post("/{complaint_id}/nov")
def issue_notice_of_violation(
    complaint_id: int,
    body: NoticeOfViolationIn,
    request: Request,
    user: dict = Depends(require_permission("complaints.manage")),
):
    """Issue a Section 618.040 Notice of Violation (compliance deadline <= 60 days)."""
    official = body.issuing_official.strip()
    action = body.required_action.strip()
    deadline_str = body.compliance_deadline.strip()
    if not official or not action or not deadline_str:
        raise HTTPException(status_code=400, detail="Issuing official, required action, and deadline are required")
    try:
        dl = date.fromisoformat(deadline_str)
    except ValueError:
        raise HTTPException(status_code=400, detail="Deadline must be YYYY-MM-DD") from None
    happened = body.violation_datetime.strip()
    if not VIOLATION_TIME_RE.fullmatch(happened):
        raise HTTPException(status_code=400, detail="Enter the date of the violation, and the time if it is known")
    try:
        happened_at = datetime.fromisoformat(happened)
    except ValueError:
        raise HTTPException(status_code=400, detail="The violation date or time is not a real one") from None

    with pool.connection() as conn:
        today = city_today(conn)
        if happened_at > city_now(conn).replace(tzinfo=None):
            raise HTTPException(status_code=400, detail="The violation cannot be in the future")
        if dl < today:
            raise HTTPException(status_code=400, detail="Compliance deadline cannot be in the past")
        settings = load_complaint_settings(conn)
        max_days = settings["max_compliance_days"]
        if max_days > 0 and dl > today + timedelta(days=max_days):
            raise HTTPException(
                status_code=400,
                detail=f"Compliance deadline cannot exceed {max_days} days from the Notice date",
            )
        with conn.transaction():
            row = conn.execute(
                sql.SQL(
                    """
                    UPDATE complaints
                    SET status = 'notice_of_violation',
                        enforcement_stage = 'formal_nov',
                        nov_issued_at = now(),
                        nov_issuing_official = %s,
                        nov_violation_datetime = %s,
                        nov_required_action = %s,
                        nov_compliance_deadline = %s,
                        updated_at = now()
                    WHERE id = %s
                    RETURNING {}
                    """
                ).format(sql.SQL(_SELECT_COLS)),
                (official, happened, action, deadline_str, complaint_id),
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Complaint not found")
            conn.execute(
                """
                INSERT INTO complaint_activity_log (complaint_id, action, actor_username, is_internal, note)
                VALUES (%s, 'notice_of_violation', %s, FALSE, %s)
                """,
                (
                    complaint_id,
                    user["username"],
                    f"Notice of Violation issued by {official}; compliance deadline {deadline_str} (10-day public hearing request window).",
                ),
            )
            record_audit(
                user["username"],
                "complaint.nov_issued",
                "complaints",
                str(complaint_id),
                f"Issued Notice of Violation by {official} (deadline {deadline_str})",
                conn=conn,
            )
            res = load_staff_case(conn, complaint_id, has_permission(user, "complaints.view_private"), row=row)
            send_notification_email(
                "complaints_escalated",
                f"[DocketHall] Notice of Violation Issued: {res['complaint_number']}",
                f"A Notice of Violation was issued for complaint {res['complaint_number']} by {official}. Compliance deadline: {deadline_str}.",
                link_path=f"/app#complaints-manage/{complaint_id}",
                request=request,
                conn=conn,
            )
    return res


MAX_PUBLIC_COMPLAINT_DOCS = 10


def _preflight_complaint_upload(
    complaint_id: int,
    user: dict | None,
    upload_token: str,
) -> tuple[bool, bool, bool, bool]:
    """Returns (is_staff, is_owner, is_filer, pending_review); a filer holds the token issued on filing."""
    with pool.connection() as conn:
        exists = conn.execute(
            "SELECT id, complainant_user_id, (created_at > now() - interval '10 minutes') AS is_recent, complaint_number, upload_token_hash "
            "FROM complaints WHERE id = %s",
            (complaint_id,),
        ).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Complaint not found")
        doc_cnt = returned_row(conn.execute(
            "SELECT COUNT(*) FROM complaint_documents WHERE complaint_id = %s",
            (complaint_id,),
        ))[0]

    is_staff = bool(user and has_permission(user, "complaints.manage"))
    is_owner = bool(user and exists["complainant_user_id"] is not None and user["id"] == exists["complainant_user_id"])
    stored_token_hash = (exists["upload_token_hash"] or "").strip()
    provided_token = upload_token.strip()
    has_valid_token = bool(
        stored_token_hash
        and provided_token
        and hmac.compare_digest(hash_upload_token(provided_token), stored_token_hash)
    )
    is_recent_public = bool(exists["complainant_user_id"] is None and exists["is_recent"] and has_valid_token)
    if not (is_staff or is_owner or is_recent_public):
        raise HTTPException(status_code=403, detail="Not authorized to upload documents to this complaint")
    if not is_staff and doc_cnt >= MAX_PUBLIC_COMPLAINT_DOCS:
        raise HTTPException(
            status_code=429,
            detail=f"Maximum of {MAX_PUBLIC_COMPLAINT_DOCS} public attachments per complaint reached",
        )
    # What residents attach stays off the public log until staff review it.
    pending_review = not is_staff or is_owner or has_valid_token
    return is_staff, is_owner, has_valid_token, pending_review


def _as_others_see_it(row: Row, docs: list[dict], activity: list[dict], is_owner: bool) -> dict:
    """The case for someone who is not staff. Staff get the whole case from the upload route too, so it
    has no response model and what others get is filtered here."""
    model: type[PublicComplaintOut] = PublicComplaintOut
    out = serialize_public(row, docs=docs, activity=activity)
    if is_owner:
        model = FiledComplaintOut
        out = serialize_private(row, docs=docs, activity=activity, include_internal=False, include_complainant_private=True)
    return model.model_validate(out).model_dump(exclude_unset=True)


@router.post("/{complaint_id}/documents")
async def upload_complaint_document(  # noqa: C901
    complaint_id: int,
    request: Request,
    file: UploadFile = File(...),
    doc_category: str = Form("evidence", max_length=64),
    title: str = Form("", max_length=240),
    is_confidential: bool = Form(False),
    upload_token: str = Form("", max_length=256),
):
    require_not_demo_mode("Uploading complaint documents")
    user = current_user(request)
    cat = doc_category.strip().lower()
    if cat not in VALID_DOC_CATEGORIES:
        cat = "other"

    is_staff, is_owner, is_filer, pending_review = await run_in_threadpool(
        _preflight_complaint_upload, complaint_id, user, upload_token
    )

    raw = await file.read(MAX_COMPLAINT_DOC_BYTES + 1)
    if len(raw) > MAX_COMPLAINT_DOC_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds 25 MB limit")
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    def _store(raw: bytes) -> dict:
        if user and (is_staff or is_owner):  # noqa: SIM108
            uploader = user["username"]
        else:
            # Someone who filed signed out and has since signed in still filed anonymously.
            uploader = "resident" if user else "public"
        safe_name = _SAFE_FILENAME_RE.sub("_", os.path.basename(file.filename or "attachment")).strip("._") or "attachment"
        ctype = validate_document_upload(safe_name, raw)
        ext = os.path.splitext(safe_name)[1].lower()
        if ext in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
            try:
                raw = strip_image_metadata(raw, ext, strict=True)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        sha = hashlib.sha256(raw).hexdigest()
        object_key = tenant_object_key(f"complaints/{complaint_id}/{secrets.token_hex(8)}_{safe_name}")

        with staged_object(  # noqa: SIM117
            document_storage(),
            document_bucket(),
            object_key,
            io.BytesIO(raw),
            length=len(raw),
            content_type=ctype,
        ):
            with pool.connection() as conn:
                with conn.transaction():
                    locked = conn.execute(
                        "SELECT id FROM complaints WHERE id = %s FOR UPDATE",
                        (complaint_id,),
                    ).fetchone()
                    if not locked:
                        raise HTTPException(status_code=404, detail="Complaint not found")
                    if not is_staff:
                        cur_cnt = returned_row(conn.execute(
                            "SELECT COUNT(*) FROM complaint_documents WHERE complaint_id = %s",
                            (complaint_id,),
                        ))[0]
                        if cur_cnt >= MAX_PUBLIC_COMPLAINT_DOCS:
                            raise HTTPException(
                                status_code=429,
                                detail=f"Maximum of {MAX_PUBLIC_COMPLAINT_DOCS} public attachments per complaint reached",
                            )
                    if is_filer and returned_row(conn.execute(
                        "SELECT is_anonymous FROM complaints WHERE id = %s", (complaint_id,)
                    ))["is_anonymous"]:
                        uploader = "anonymous"
                    conn.execute(
                        """
                        INSERT INTO complaint_documents
                            (complaint_id, doc_category, is_confidential, pending_review, title, filename,
                             content_type, size_bytes, sha256, object_key, uploaded_by)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            complaint_id,
                            cat,
                            is_confidential,
                            pending_review,
                            title.strip() or safe_name,
                            safe_name,
                            ctype,
                            len(raw),
                            sha,
                            object_key,
                            uploader,
                        ),
                    )
                    conn.execute("UPDATE complaints SET updated_at = now() WHERE id = %s", (complaint_id,))
                    conn.execute(
                        """
                        INSERT INTO complaint_activity_log (complaint_id, action, actor_username, is_internal, note)
                        VALUES (%s, 'document_uploaded', %s, %s, %s)
                        """,
                        (complaint_id, uploader, is_confidential or pending_review, f"Uploaded {cat}: {safe_name}"),
                    )
                    record_audit(
                        uploader,
                        "complaint.document_uploaded",
                        "complaints",
                        str(complaint_id),
                        f"Uploaded {cat} document '{safe_name}' (confidential={is_confidential})",
                        conn=conn,
                    )
                    if is_staff:
                        return load_staff_case(conn, complaint_id, bool(user and has_permission(user, "complaints.view_private")))
                    row = returned_row(conn.execute(
                        sql.SQL("SELECT {} FROM complaints WHERE id = %s").format(sql.SQL(_SELECT_COLS)),
                        (complaint_id,),
                    ))
                    can_view_private = bool(user and has_permission(user, "complaints.view_private"))
                    docs = fetch_docs(
                        conn, complaint_id, include_confidential=can_view_private,
                        include_pending=can_view_private or is_owner,
                        own_uploader=user["username"] if user and is_owner else "",
                    )
                    act = fetch_activity(
                        conn,
                        complaint_id,
                        include_internal=False,
                        include_complainant_private=(can_view_private or is_owner),
                        complainant_username=row["complainant_username"] or "",
                    )

        return _as_others_see_it(row, docs, act, is_owner)

    return await run_in_threadpool(_store, raw)


@router.get("/documents/{doc_id}/download")
def download_complaint_document(doc_id: int, request: Request, complaint_number: str = Query("", max_length=64)):
    user = current_user(request)
    with pool.connection() as conn:
        row = conn.execute(
            """
            SELECT d.object_key, d.filename, d.content_type, d.is_confidential, c.complainant_user_id, c.complaint_number,
                   d.pending_review, d.uploaded_by
            FROM complaint_documents d
            JOIN complaints c ON c.id = d.complaint_id
            WHERE d.id = %s
            """,
            (doc_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")

    object_key = row["object_key"]
    filename = row["filename"]
    ctype = row["content_type"]
    is_conf = row["is_confidential"]
    owner_uid = row["complainant_user_id"]
    c_number = row["complaint_number"]
    pending_review = row["pending_review"]
    is_staff = bool(user and (has_permission(user, "complaints.manage") or has_permission(user, "complaints.view_private")))
    is_owner = bool(user and owner_uid and user["id"] == owner_uid)
    if not (is_staff or is_owner):
        if not is_public_card_enabled("complaints"):
            raise HTTPException(status_code=404, detail='Public feature "complaints" is disabled')
        if not complaint_number.strip() or not hmac.compare_digest(
            complaint_number.strip().upper(), (c_number or "").upper()
        ):
            raise HTTPException(status_code=403, detail="Complaint number or authorization required")
        if pending_review:
            raise HTTPException(status_code=404, detail="Document not found")
    if is_conf:
        can_view_private = bool(user and has_permission(user, "complaints.view_private"))
        if not (can_view_private or (is_owner and user and row["uploaded_by"] == user["username"])):
            raise HTTPException(status_code=403, detail="Confidential document requires complaints.view_private")

    obj = storage.get_object_or_404(document_bucket(), object_key, detail="Document file not found in storage")
    try:
        data = obj.read(MAX_COMPLAINT_DOC_BYTES + 1)
    finally:
        obj.close()
        obj.release_conn()
    if len(data) > MAX_COMPLAINT_DOC_BYTES:
        raise HTTPException(status_code=413, detail="Stored document exceeds size limit")
    safe_fn = _SAFE_FILENAME_RE.sub("_", filename or "attachment").strip("._") or "attachment"
    media_type, disp = safe_inline_media_type(data, ctype)
    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Content-Disposition": f'{disp}; filename="{safe_fn}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


def _lock_document(conn: Conn, complaint_id: int, doc_id: int, user: dict) -> Row:
    row = conn.execute(
        "SELECT is_confidential, filename, object_key, pending_review FROM complaint_documents "
        "WHERE id = %s AND complaint_id = %s FOR UPDATE",
        (doc_id, complaint_id),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Document not found")
    if row["is_confidential"] and not has_permission(user, "complaints.view_private"):
        raise HTTPException(status_code=403, detail="Confidential document requires complaints.view_private")
    return row


@router.patch("/{complaint_id}/documents/{doc_id}")
def update_complaint_document(
    complaint_id: int,
    doc_id: int,
    body: ComplaintDocumentPatch,
    user: dict = Depends(require_permission("complaints.manage")),
):
    """Make a document public or confidential; either decision completes its review."""
    require_not_demo_mode("Changing complaint documents")
    with pool.connection() as conn, conn.transaction():
        doc = _lock_document(conn, complaint_id, doc_id, user)
        if doc["pending_review"] or doc["is_confidential"] != body.is_confidential:
            conn.execute(
                "UPDATE complaint_documents SET is_confidential = %s, pending_review = FALSE WHERE id = %s",
                (body.is_confidential, doc_id),
            )
            record_audit(
                user["username"],
                "complaint.document_visibility",
                "complaints",
                str(complaint_id),
                f"Marked '{doc['filename']}' {'confidential' if body.is_confidential else 'public'}",
                conn=conn,
            )
        return load_staff_case(conn, complaint_id, has_permission(user, "complaints.view_private"))


@router.delete("/{complaint_id}/documents/{doc_id}")
def delete_complaint_document(
    complaint_id: int,
    doc_id: int,
    user: dict = Depends(require_permission("complaints.manage")),
):
    require_not_demo_mode("Deleting complaint documents")
    with pool.connection() as conn, conn.transaction():
        doc = _lock_document(conn, complaint_id, doc_id, user)
        conn.execute("DELETE FROM complaint_documents WHERE id = %s", (doc_id,))
        record_audit(
            user["username"],
            "complaint.document_deleted",
            "complaints",
            str(complaint_id),
            f"Deleted document '{doc['filename']}'",
            conn=conn,
        )
        case = load_staff_case(conn, complaint_id, has_permission(user, "complaints.view_private"))
    remove_storage_objects([doc["object_key"]])
    return case


MAX_PUBLIC_COMPLAINT_MESSAGES = 50
_TERMINAL_COMPLAINT_STATUSES = frozenset({"resolved", "dismissed"})


@router.post("/{complaint_id}/messages", status_code=201)
def post_complaint_message(  # noqa: C901
    complaint_id: int,
    body: ComplaintMessageIn,
    request: Request,
    user: dict = Depends(require_permission("complaints.submit", "complaints.manage")),
):
    """Post a two-way message on a complaint (or internal staff note)."""
    # audit-exempt: logged in complaint_activity_log
    text = body.body.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Message text is required")
    is_mgr = has_permission(user, "complaints.manage")
    internal = bool(body.is_internal and is_mgr)
    can_view_private = has_permission(user, "complaints.view_private")

    with pool.connection() as conn, conn.transaction():
            row = conn.execute(
                sql.SQL("SELECT {} FROM complaints WHERE id = %s FOR UPDATE").format(sql.SQL(_SELECT_COLS)),
                (complaint_id,),
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Complaint not found")
            if not is_mgr and row["complainant_user_id"] != user["id"]:
                raise HTTPException(status_code=403, detail="Access denied")
            if not is_mgr and (row["status"] or "").strip().lower() in _TERMINAL_COMPLAINT_STATUSES:
                raise HTTPException(status_code=409, detail="Cannot post messages on a closed complaint")
            if not is_mgr:
                msg_row = conn.execute(
                    "SELECT COUNT(*) FROM complaint_messages WHERE complaint_id = %s",
                    (complaint_id,),
                ).fetchone()
                msg_count = msg_row[0] if msg_row else 0
                if isinstance(msg_count, int) and msg_count >= MAX_PUBLIC_COMPLAINT_MESSAGES:
                    raise HTTPException(
                        status_code=429,
                        detail=f"Maximum number of messages per complaint reached ({MAX_PUBLIC_COMPLAINT_MESSAGES})",
                    )

            recipient_email = (row["complainant_email"] or "").strip()
            if not recipient_email and row["complainant_user_id"]:
                u_row = conn.execute("SELECT email FROM users WHERE id = %s", (row["complainant_user_id"],)).fetchone()
                if u_row and u_row["email"]:
                    recipient_email = u_row["email"].strip()

            conn.execute(
                "INSERT INTO complaint_messages (complaint_id, sender_username, sender_role, is_internal, body) "
                "VALUES (%s, %s, %s, %s, %s)",
                (complaint_id, user["username"], user["role"], internal, text),
            )
            conn.execute(
                "INSERT INTO complaint_activity_log (complaint_id, action, actor_username, is_internal, note) "
                "VALUES (%s, %s, %s, %s, %s)",
                (
                    complaint_id,
                    "internal_note" if internal else "message",
                    user["username"],
                    internal,
                    "Internal note added" if internal else MESSAGE_ACTIVITY_NOTE,
                ),
            )
            can_priv = can_view_private or row["complainant_user_id"] == user["id"]
            if is_mgr:
                case = load_staff_case(conn, complaint_id, can_view_private, row=row)
            else:
                case = serialize_private(
                    row,
                    docs=fetch_docs(
                        conn, complaint_id, include_confidential=can_view_private,
                        include_pending=can_priv, own_uploader=user["username"],
                    ),
                    activity=fetch_activity(conn, complaint_id, include_internal=False),
                    messages=fetch_messages(
                        conn, complaint_id, include_internal=False, include_sender=False,
                        complainant_username=row["complainant_username"] or "",
                    ),
                    include_internal=False,
                    include_complainant_private=can_priv,
                )
            if is_mgr and not internal and recipient_email and "@" in recipient_email and user["id"] != row["complainant_user_id"]:
                mail.send_direct_email(
                    [recipient_email],
                    f"[DocketHall] Update on Complaint {row['complaint_number']}",
                    f"City staff posted an update regarding complaint {row['complaint_number']}:\n\n{text}",
                    link_path="/app#my-complaints" if row["complainant_user_id"] else "/#complaints",
                    request=request,
                    conn=conn,
                )
            elif not is_mgr:
                send_notification_email(
                    "complaints_submitted",
                    f"[DocketHall] Resident Reply on Complaint {row['complaint_number']}",
                    f"The complainant posted a reply on complaint {row['complaint_number']}:\n\n{text}",
                    link_path=f"/app#complaints-manage/{complaint_id}",
                    request=request,
                    conn=conn,
                )

    return case


@router.delete("/{complaint_id}")
def delete_complaint(complaint_id: int, user: dict = Depends(require_permission("complaints.manage"))):
    require_not_demo_mode("Deleting complaints")
    with pool.connection() as conn, conn.transaction():
        locked = conn.execute(
            "SELECT id, complaint_number FROM complaints WHERE id = %s FOR UPDATE",
            (complaint_id,),
        ).fetchone()
        if not locked:
            raise HTTPException(status_code=404, detail="Complaint not found")
        keys = [
            r["object_key"]
            for r in conn.execute(
                "SELECT object_key FROM complaint_documents WHERE complaint_id = %s",
                (complaint_id,),
            ).fetchall()
        ]
        row = conn.execute("DELETE FROM complaints WHERE id = %s RETURNING id, complaint_number", (complaint_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Complaint not found")
    mc = document_storage()
    bkt = document_bucket()
    for k in keys:
        try:
            mc.remove_object(bkt, k)
        except Exception:
            logger.warning("Could not delete a stored complaint file", exc_info=True)
    record_audit(user["username"], "complaint.deleted", "complaints", row["complaint_number"], f"Deleted complaint {row['complaint_number']}")
    return {"deleted": True, "id": complaint_id}
