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
import secrets

from fastapi import HTTPException, Request
from psycopg import sql
from pydantic import BaseModel, Field, field_validator

from ..civic_time import city_today
from ..blog_utils import validate_email_field
from ..db import pool
from ..field_errors import field_error
from ..mail import send_notification_email
from ..money import format_cents


from .schema import (
    check_finite_coord,
    VALID_CHANNELS,
)
from .. import webhooks
from ..rows import Conn, Row, returned_row

logger = logging.getLogger(__name__)

def iso_or_empty(v) -> str:
    return v.isoformat() if v else ""


def _uploader(name: str, staff: bool, own_uploader: str) -> str:
    """Staff see who uploaded a file; anyone else only sees their own name."""
    return name if staff or (own_uploader and name == own_uploader) else ""


def fetch_docs(
    conn: Conn, complaint_id: int, include_confidential: bool, include_pending: bool = False,
    own_uploader: str = ""
) -> list[dict]:
    """Case documents. Resident uploads awaiting review are left out unless asked for:
    only case staff and the filer may see those."""
    sql = """
        SELECT id, complaint_id, doc_category, is_confidential, title, filename,
               content_type, size_bytes, uploaded_by, created_at, pending_review
        FROM complaint_documents
        WHERE complaint_id = %s
    """
    params: list = [complaint_id]
    if not include_confidential:
        # Someone may always see what they uploaded themselves.
        sql += " AND (is_confidential = FALSE OR (%s <> '' AND uploaded_by = %s))"
        params += [own_uploader, own_uploader]
    if not include_pending:
        sql += " AND pending_review = FALSE"
    sql += " ORDER BY id ASC"
    rows = conn.execute(sql, params).fetchall()
    return [
        {
            "id": r["id"],
            "complaint_id": r["complaint_id"],
            "doc_category": r["doc_category"],
            "is_confidential": r["is_confidential"],
            "pending_review": r["pending_review"],
            "title": r["title"],
            "filename": r["filename"],
            "content_type": r["content_type"],
            "size_bytes": r["size_bytes"],
            "uploaded_by": _uploader(r["uploaded_by"], include_confidential, own_uploader),
            "created_at": iso_or_empty(r["created_at"]),
        }
        for r in rows
    ]


# Activity notes that never carry private text, so they may be shown as stored.
_PUBLIC_NOTE_ACTIONS = {"submitted", "updated", "notice_of_violation"}
MESSAGE_ACTIVITY_NOTE = "Message exchanged with staff"


def public_activity_note(action: str, note: str) -> str:
    """Activity note as shown outside City Hall. Messages, inspector notes and file names
    are private, and rows written by earlier versions contain them, so redact on read."""
    if action in _PUBLIC_NOTE_ACTIONS:
        return note or ""
    return {
        "message": MESSAGE_ACTIVITY_NOTE,
        "reinspection": "Reinspection recorded",
        "document_uploaded": "Document added",
    }.get(action, "Case updated")


def _activity_note(action: str, note: str, include_internal: bool, include_private: bool) -> str:
    # The file may be confidential now even if it was not when it was uploaded; the file list decides who sees its name.
    if include_internal and (include_private or action != "document_uploaded"):
        return note
    return public_activity_note(action, note)


def _mask_activity_actor(
    action: str,
    actor: str,
    include_internal: bool,
    include_complainant_private: bool,
    complainant_username: str,
    actor_is_resident: bool = False,
) -> str:
    if not include_internal:
        return ""
    if not include_complainant_private:
        if actor_is_resident:
            return "Resident"
        if complainant_username and actor.lower() == complainant_username.lower():
            return "Resident"
        if action == "submitted" and actor not in ("", "anonymous", "public"):
            return "Resident"
    return actor


def _mask_message_sender(
    sender: str,
    sender_role: str,
    include_sender: bool,
    include_complainant_private: bool,
    complainant_username: str,
) -> str:
    if not include_sender:  # for the person who complained: their own name, and no staff sign-in names
        own = bool(complainant_username) and sender.lower() == complainant_username.lower()
        return sender if own else "City Staff"
    if (
        not include_complainant_private
        and (sender_role == "applicant" or (complainant_username and sender.lower() == complainant_username.lower()))
    ):
        return "Resident"
    return sender


def fetch_activity(
    conn: Conn,
    complaint_id: int,
    include_internal: bool,
    include_complainant_private: bool = True,
    complainant_username: str = "",
) -> list[dict]:
    sql_q = """
        SELECT id, complaint_id, action, actor_username, is_internal, note, created_at,
               EXISTS (SELECT 1 FROM users u WHERE u.username = actor_username AND u.role IN ('applicant', 'read_only')) AS actor_is_public
        FROM complaint_activity_log
        WHERE complaint_id = %s
    """
    if not include_internal:
        sql_q += " AND is_internal = FALSE"
    sql_q += " ORDER BY id DESC"
    rows = conn.execute(sql_q, (complaint_id,)).fetchall()
    return [
        {
            "id": r["id"],
            "complaint_id": r["complaint_id"],
            "action": r["action"],
            "actor_username": _mask_activity_actor(
                r["action"], r["actor_username"] or "", include_internal, include_complainant_private, complainant_username, bool(r["actor_is_public"])
            ),
            "is_internal": r["is_internal"],
            "note": _activity_note(r["action"], r["note"], include_internal, include_complainant_private),
            "created_at": iso_or_empty(r["created_at"]),
        }
        for r in rows
    ]


def fetch_messages(
    conn: Conn,
    complaint_id: int,
    include_internal: bool,
    include_sender: bool = True,
    include_complainant_private: bool = True,
    complainant_username: str = "",
) -> list[dict]:
    sql_q = """
        SELECT id, complaint_id, sender_username, sender_role, is_internal, body, created_at
        FROM complaint_messages
        WHERE complaint_id = %s
    """
    if not include_internal:
        sql_q += " AND is_internal = FALSE"
    sql_q += " ORDER BY id ASC"
    rows = conn.execute(sql_q, (complaint_id,)).fetchall()
    return [
        {
            "id": r["id"],
            "complaint_id": r["complaint_id"],
            "sender_username": _mask_message_sender(r["sender_username"] or "", r["sender_role"] or "", include_sender, include_complainant_private, complainant_username),
            "sender_role": r["sender_role"],
            "is_internal": bool(r["is_internal"]),
            "body": r["body"],
            "created_at": iso_or_empty(r["created_at"]),
        }
        for r in rows
    ]


def batch_fetch_docs(
    conn: Conn, complaint_ids: list[int], include_confidential: bool, include_pending: bool = False,
    own_uploader: str = ""
) -> dict[int, list[dict]]:
    if not complaint_ids:
        return {}
    sql_q = """
        SELECT id, complaint_id, doc_category, is_confidential, title, filename,
               content_type, size_bytes, uploaded_by, created_at, pending_review
        FROM complaint_documents
        WHERE complaint_id = ANY(%s)
    """
    params: list = [complaint_ids]
    if not include_confidential:
        # Someone may always see what they uploaded themselves.
        sql_q += " AND (is_confidential = FALSE OR (%s <> '' AND uploaded_by = %s))"
        params += [own_uploader, own_uploader]
    if not include_pending:
        sql_q += " AND pending_review = FALSE"
    sql_q += " ORDER BY id ASC"
    out: dict[int, list[dict]] = {}
    for r in conn.execute(sql_q, params).fetchall():
        out.setdefault(r["complaint_id"], []).append({
            "id": r["id"],
            "complaint_id": r["complaint_id"],
            "doc_category": r["doc_category"],
            "is_confidential": r["is_confidential"],
            "pending_review": r["pending_review"],
            "title": r["title"],
            "filename": r["filename"],
            "content_type": r["content_type"],
            "size_bytes": r["size_bytes"],
            "uploaded_by": _uploader(r["uploaded_by"], include_confidential, own_uploader),
            "created_at": iso_or_empty(r["created_at"]),
        })
    return out


def batch_fetch_activity(
    conn: Conn,
    complaint_ids: list[int],
    include_internal: bool,
    include_complainant_private: bool = True,
    complainant_usernames: dict[int, str] | None = None,
) -> dict[int, list[dict]]:
    if not complaint_ids:
        return {}
    sql_q = """
        SELECT id, complaint_id, action, actor_username, is_internal, note, created_at,
               EXISTS (SELECT 1 FROM users u WHERE u.username = actor_username AND u.role IN ('applicant', 'read_only')) AS actor_is_public
        FROM complaint_activity_log
        WHERE complaint_id = ANY(%s)
    """
    if not include_internal:
        sql_q += " AND is_internal = FALSE"
    sql_q += " ORDER BY id DESC"
    cnames = complainant_usernames or {}
    out: dict[int, list[dict]] = {}
    for r in conn.execute(sql_q, (complaint_ids,)).fetchall():
        out.setdefault(r["complaint_id"], []).append({
            "id": r["id"],
            "complaint_id": r["complaint_id"],
            "action": r["action"],
            "actor_username": _mask_activity_actor(
                r["action"], r["actor_username"] or "", include_internal, include_complainant_private, cnames.get(r["complaint_id"], ""), bool(r["actor_is_public"])
            ),
            "is_internal": r["is_internal"],
            "note": _activity_note(r["action"], r["note"], include_internal, include_complainant_private),
            "created_at": iso_or_empty(r["created_at"]),
        })
    return out


def batch_fetch_messages(
    conn: Conn,
    complaint_ids: list[int],
    include_internal: bool,
    include_sender: bool = True,
    include_complainant_private: bool = True,
    complainant_usernames: dict[int, str] | None = None,
) -> dict[int, list[dict]]:
    if not complaint_ids:
        return {}
    sql_q = """
        SELECT id, complaint_id, sender_username, sender_role, is_internal, body, created_at
        FROM complaint_messages
        WHERE complaint_id = ANY(%s)
    """
    if not include_internal:
        sql_q += " AND is_internal = FALSE"
    sql_q += " ORDER BY id ASC"
    cnames = complainant_usernames or {}
    out: dict[int, list[dict]] = {}
    for r in conn.execute(sql_q, (complaint_ids,)).fetchall():
        out.setdefault(r["complaint_id"], []).append({
            "id": r["id"],
            "complaint_id": r["complaint_id"],
            "sender_username": _mask_message_sender(
                r["sender_username"] or "", r["sender_role"] or "", include_sender, include_complainant_private, cnames.get(r["complaint_id"], "")
            ),
            "sender_role": r["sender_role"],
            "is_internal": bool(r["is_internal"]),
            "body": r["body"],
            "created_at": iso_or_empty(r["created_at"]),
        })
    return out


def batch_fetch_reinspections(conn: Conn, complaint_ids: list[int]) -> dict[int, list[dict]]:
    if not complaint_ids:
        return {}
    rows = conn.execute(
        "SELECT id, complaint_id, inspect_date, inspector, outcome, notes, created_at "
        "FROM complaint_reinspections WHERE complaint_id = ANY(%s) ORDER BY id DESC",
        (complaint_ids,),
    ).fetchall()
    out: dict[int, list[dict]] = {}
    for r in rows:
        out.setdefault(r["complaint_id"], []).append({
            "id": r["id"],
            "complaint_id": r["complaint_id"],
            "inspect_date": r["inspect_date"],
            "inspector": r["inspector"],
            "outcome": r["outcome"],
            "notes": r["notes"],
            "created_at": iso_or_empty(r["created_at"]),
        })
    return out


def batch_fetch_linked_code_sections(conn: Conn, section_ids: list[int]) -> dict[int, dict]:
    clean_ids = sorted({sid for sid in section_ids if sid})
    if not clean_ids:
        return {}
    try:
        with conn.transaction():
            rows = conn.execute(
                "SELECT s.id, s.section_number, s.title, s.summary, c.code_prefix, c.title AS chapter_title "
                "FROM code_sections s LEFT JOIN code_chapters c ON c.id = s.chapter_id "
                "WHERE s.id = ANY(%s)",
                (clean_ids,),
            ).fetchall()
        return {
            r["id"]: {
                "id": r["id"],
                "section_number": r["section_number"] or "",
                "title": r["title"] or "",
                "summary": r["summary"] or "",
                "chapter_number": r["code_prefix"] or "",
                "chapter_title": r["chapter_title"] or "",
            }
            for r in rows
        }
    except Exception:
        logger.warning("Could not load code section names", exc_info=True)
        return {}


def _fetch_reinspections(conn: Conn, complaint_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT id, complaint_id, inspect_date, inspector, outcome, notes, created_at "
        "FROM complaint_reinspections WHERE complaint_id = %s ORDER BY id DESC",
        (complaint_id,),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "complaint_id": r["complaint_id"],
            "inspect_date": r["inspect_date"],
            "inspector": r["inspector"],
            "outcome": r["outcome"],
            "notes": r["notes"],
            "created_at": iso_or_empty(r["created_at"]),
        }
        for r in rows
    ]


def fetch_linked_code_section(conn: Conn, code_section_id: int | None) -> dict | None:
    if not code_section_id:
        return None
    try:
        with conn.transaction():
            row = conn.execute(
                "SELECT s.id, s.section_number, s.title, s.summary, c.code_prefix, c.title AS chapter_title "
                "FROM code_sections s LEFT JOIN code_chapters c ON c.id = s.chapter_id "
                "WHERE s.id = %s",
                (code_section_id,),
            ).fetchone()
    except Exception:
        logger.warning("Could not load a code section", exc_info=True)
        return None
    if not row:
        return None
    return {
        "id": row["id"],
        "section_number": row["section_number"],
        "title": row["title"],
        "summary": row["summary"] or "",
        "chapter_number": row["code_prefix"],
        "chapter_title": row["chapter_title"],
    }


_SELECT_COLS = """
    id, complaint_number, intake_channel, is_anonymous, is_real_property_complaint,
    complainant_user_id, complainant_username, complainant_name, complainant_email,
    complainant_phone, complainant_address,
    subject_property_address, subject_person_name, ordinance_section,
    conduct_description, date_observed,
    status, assigned_to, assisting_agency, investigation_report, internal_notes,
    nov_issued_at, nov_issuing_official, nov_violation_datetime,
    nov_required_action, nov_compliance_deadline, hearing_requested_at,
    council_meeting_date, final_resolution, resolved_at,
    created_at, updated_at,
    code_section_id, enforcement_stage, reinspection_date, citation_amount_cents, citation_issued_at
"""


def serialize_public(
    row: Row,
    docs: list[dict] | None = None,
    activity: list[dict] | None = None,
    messages: list[dict] | None = None,
    reinspections: list[dict] | None = None,
    linked_code_section: dict | None = None,
) -> dict:
    """Public Complaint Log Book representation (Section 618.025 & MN Stat. 13.44).
    Complainant identity, contact info, and internal staff notes are strictly omitted.
    """
    return {
        "id": row["id"],
        "complaint_number": row["complaint_number"],
        "intake_channel": row["intake_channel"],
        "is_anonymous": row["is_anonymous"],
        "is_real_property_complaint": row["is_real_property_complaint"],
        "subject_property_address": row["subject_property_address"],
        "subject_person_name": row["subject_person_name"],
        "ordinance_section": row["ordinance_section"],
        "conduct_description": row["conduct_description"],
        "date_observed": row["date_observed"],
        "status": row["status"],
        "assisting_agency": row["assisting_agency"],
        "investigation_report": row["investigation_report"],
        "nov_issued_at": iso_or_empty(row["nov_issued_at"]),
        "nov_issuing_official": row["nov_issuing_official"],
        "nov_violation_datetime": row["nov_violation_datetime"],
        "nov_required_action": row["nov_required_action"],
        "nov_compliance_deadline": row["nov_compliance_deadline"],
        "hearing_requested_at": iso_or_empty(row["hearing_requested_at"]),
        "council_meeting_date": row["council_meeting_date"],
        "final_resolution": row["final_resolution"],
        "resolved_at": iso_or_empty(row["resolved_at"]),
        "created_at": iso_or_empty(row["created_at"]),
        "updated_at": iso_or_empty(row["updated_at"]),
        "code_section_id": row["code_section_id"],
        "enforcement_stage": row["enforcement_stage"] or "intake",
        "reinspection_date": row["reinspection_date"] or "",
        "citation_amount": format_cents(row["citation_amount_cents"]),
        "citation_issued_at": iso_or_empty(row["citation_issued_at"]),
        "linked_code_section": linked_code_section,
        "reinspections": reinspections if reinspections is not None else [],
        "documents": docs if docs is not None else [],
        "activity": activity if activity is not None else [],
        "messages": messages if messages is not None else [],
    }


def serialize_private(
    row: Row,
    docs: list[dict] | None = None,
    activity: list[dict] | None = None,
    messages: list[dict] | None = None,
    include_internal: bool = True,
    include_complainant_private: bool = True,
    reinspections: list[dict] | None = None,
    linked_code_section: dict | None = None,
) -> dict:
    """Representation for staff (with complainant private data gated on complaints.view_private)
    or the complainant viewing their own filing.
    """
    base = serialize_public(
        row,
        docs=docs,
        activity=activity,
        messages=messages,
        reinspections=reinspections,
        linked_code_section=linked_code_section,
    )
    base.update(
        {
            "complainant_user_id": row["complainant_user_id"] if include_complainant_private else None,
            "complainant_username": row["complainant_username"] if include_complainant_private else "",
            "complainant_name": row["complainant_name"] if include_complainant_private else "",
            "complainant_email": row["complainant_email"] if include_complainant_private else "",
            "complainant_phone": row["complainant_phone"] if include_complainant_private else "",
            "complainant_address": row["complainant_address"] if include_complainant_private else "",
            "assigned_to": row["assigned_to"] if include_internal else "",
            "internal_notes": row["internal_notes"] if include_internal else "",
            "can_view_private": include_complainant_private,
        }
    )
    return base


def load_staff_case(conn: Conn, complaint_id: int, can_view_private: bool, row: Row | None = None) -> dict:
    """Full case detail for the staff workspace; every staff action returns this shape."""
    if row is None:
        row = conn.execute(
            sql.SQL("SELECT {} FROM complaints WHERE id = %s").format(sql.SQL(_SELECT_COLS)),
            (complaint_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Complaint not found")
    username = row["complainant_username"] or ""
    out = serialize_private(
        row,
        docs=fetch_docs(conn, complaint_id, include_confidential=can_view_private, include_pending=True),
        activity=fetch_activity(
            conn, complaint_id, include_internal=True, include_complainant_private=can_view_private, complainant_username=username
        ),
        messages=fetch_messages(
            conn, complaint_id, include_internal=True, include_complainant_private=can_view_private, complainant_username=username
        ),
        include_internal=True,
        include_complainant_private=can_view_private,
        reinspections=_fetch_reinspections(conn, complaint_id),
        linked_code_section=fetch_linked_code_section(conn, row["code_section_id"]),
    )
    out["restricted_document_count"] = restricted_doc_counts(conn, [complaint_id], can_view_private).get(complaint_id, 0)
    return out


def restricted_doc_counts(conn: Conn, complaint_ids: list[int], can_view_private: bool) -> dict[int, int]:
    """Confidential files hidden from this viewer, so staff know evidence exists."""
    if can_view_private or not complaint_ids:
        return {}
    return dict(
        conn.execute(
            "SELECT complaint_id, COUNT(*) FROM complaint_documents "
            "WHERE complaint_id = ANY(%s) AND is_confidential GROUP BY complaint_id",
            (complaint_ids,),
        ).fetchall()
    )


class ComplaintCreateIn(BaseModel):
    intake_channel: str = Field(default="written", max_length=32)
    is_anonymous: bool = False
    is_real_property_complaint: bool = True
    complainant_name: str = Field(default="", max_length=200)
    complainant_email: str = Field(default="", max_length=254)
    complainant_phone: str = Field(default="", max_length=40)
    complainant_address: str = Field(default="", max_length=300)
    subject_property_address: str = Field(default="", max_length=300)
    subject_person_name: str = Field(default="", max_length=200)
    ordinance_section: str = Field(default="", max_length=200)
    conduct_description: str = Field(..., max_length=5000)
    date_observed: str = Field(default="", max_length=64)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0, allow_inf_nan=False)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0, allow_inf_nan=False)

    _validate_email = field_validator("complainant_email")(validate_email_field)

    _check_finite_coord = field_validator("latitude", "longitude")(check_finite_coord)


class ComplaintPatchIn(BaseModel):
    status: str | None = Field(default=None, max_length=32)
    assigned_to: str | None = Field(default=None, max_length=120)
    assisting_agency: str | None = Field(default=None, max_length=200)
    investigation_report: str | None = Field(default=None, max_length=20000)
    internal_notes: str | None = Field(default=None, max_length=20000)
    ordinance_section: str | None = Field(default=None, max_length=200)
    subject_property_address: str | None = Field(default=None, max_length=300)
    subject_person_name: str | None = Field(default=None, max_length=200)
    council_meeting_date: str | None = Field(default=None, max_length=64)
    final_resolution: str | None = Field(default=None, max_length=10000)
    hearing_requested: bool | None = None
    code_section_id: int | None = None
    enforcement_stage: str | None = Field(default=None, max_length=64)
    reinspection_date: str | None = Field(default=None, max_length=64)
    citation_amount: str | None = Field(default=None, max_length=64)


class ReinspectionIn(BaseModel):
    inspect_date: str = Field(default="", max_length=64)
    inspector: str = Field(default="", max_length=120)
    outcome: str = Field(default="scheduled", max_length=64)
    notes: str = Field(default="", max_length=5000)
    resolve_if_compliant: bool = False


class ComplaintDocumentPatch(BaseModel):
    is_confidential: bool


class NoticeOfViolationIn(BaseModel):
    issuing_official: str = Field(..., max_length=200)
    violation_datetime: str = Field(..., max_length=64)  # YYYY-MM-DD, or YYYY-MM-DDTHH:MM when the time is known
    required_action: str = Field(..., max_length=5000)
    compliance_deadline: str = Field(..., max_length=64)  # YYYY-MM-DD, <= 60 days from today per Section 618.040


class ComplaintMessageIn(BaseModel):
    body: str = Field(..., max_length=5000)
    is_internal: bool = False


def create_complaint_row(
    body: ComplaintCreateIn,
    user: dict | None,
    allow_staff_channel: bool,
    request: Request | None = None,
) -> dict:
    conduct = body.conduct_description.strip()
    if not conduct:
        raise field_error("Conduct description is required", "conduct_description")

    channel = (body.intake_channel or "written").strip().lower()
    if channel not in VALID_CHANNELS:
        channel = "written"
    if not allow_staff_channel and channel == "oral":
        channel = "written"

    is_anon = bool(body.is_anonymous) or channel == "anonymous"
    cname = "" if is_anon else body.complainant_name.strip()
    cemail = "" if is_anon else body.complainant_email.strip()
    cphone = "" if is_anon else body.complainant_phone.strip()
    caddr = "" if is_anon else body.complainant_address.strip()

    # Staff log paper complaints for others, often unsigned. Link a filing to the staff
    # member only when the complainant details are recognizably their own.
    is_own_filing = user is not None and (
        cname.lower() == user["username"].lower()
        or (bool(cemail) and cemail.lower() == (user.get("email") or "").lower())
    )
    staff_on_behalf = allow_staff_channel and (channel == "oral" or not is_own_filing)
    if is_anon or staff_on_behalf or not user:
        uid = None
        uname = ""
    else:
        uid = user["id"]
        uname = user["username"]

    year = city_today().year
    temp_cnum = f"CMP-{year}-{secrets.token_hex(6)}"
    raw_upload_token = secrets.token_urlsafe(32) if uid is None else ""
    upload_token_hash = hash_upload_token(raw_upload_token) if raw_upload_token else ""

    with pool.connection() as conn, conn.transaction():
        inserted = returned_row(conn.execute(
            """
            INSERT INTO complaints (
                complaint_number, intake_channel, is_anonymous, is_real_property_complaint,
                complainant_user_id, complainant_username,
                complainant_name, complainant_email, complainant_phone, complainant_address,
                subject_property_address, subject_person_name, ordinance_section,
                conduct_description, date_observed, latitude, longitude, upload_token_hash
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                temp_cnum,
                "anonymous" if is_anon else channel,
                is_anon,
                body.is_real_property_complaint,
                uid,
                uname,
                cname,
                cemail,
                cphone,
                caddr,
                body.subject_property_address.strip(),
                body.subject_person_name.strip(),
                body.ordinance_section.strip(),
                conduct,
                body.date_observed.strip(),
                body.latitude,
                body.longitude,
                upload_token_hash,
            ),
        ))
        cid = inserted["id"]
        cnum = f"CMP-{year}-{cid:04d}-{secrets.token_hex(4).upper()}"
        row = returned_row(conn.execute(
            sql.SQL("UPDATE complaints SET complaint_number = %s WHERE id = %s RETURNING {}").format(
                sql.SQL(_SELECT_COLS)
            ),
            (cnum, cid),
        ))
        actor = "anonymous" if is_anon else (user["username"] if user else "public")
        conn.execute(
            """
            INSERT INTO complaint_activity_log (complaint_id, action, actor_username, is_internal, note)
            VALUES (%s, 'submitted', %s, FALSE, %s)
            """,
            (
                cid,
                actor,
                f"Complaint {cnum} filed ({'anonymous' if is_anon else channel}). No filing fee.",
            ),
        )
        docs = fetch_docs(conn, cid, include_confidential=True)
        act = fetch_activity(conn, cid, include_internal=False)
        send_notification_email(
            "complaints_submitted",
            f"[DocketHall] New Complaint {cnum}",
            f"Complaint {cnum} ({'anonymous' if is_anon else channel}) was filed"
            + (f" regarding {body.subject_property_address.strip()}" if body.subject_property_address.strip() else "")
            + ".\n\n(Complainant identity is kept confidential in DocketHall per applicable public-records law.)",
            link_path=f"/app#complaints-manage/{cid}",
            request=request,
            conn=conn,
        )
        webhooks.dispatch_webhook_event("complaint.created", {"id": cid, "reference_number": cnum, "status": "submitted", "category": channel}, conn=conn)
    out = serialize_private(row, docs=docs, activity=act, include_internal=False)
    if out.get("complainant_user_id") is None and raw_upload_token:
        out["upload_token"] = raw_upload_token
    return out


def hash_upload_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
