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

"""What a case looks like to staff, to the person who filed it and to the public (MN Stat. 13.44)."""
from __future__ import annotations

from fastapi import HTTPException

from ...text.stand_ins import person, same_person
from ...auth.roles import has_permission
from ...auth.sessions import in_person
from ...values.money import format_cents
from ...db.rows import Conn, Row
from . import queries
from .city_code import linked_section
from .work_order_queries import orders_from_cases


def iso_or_empty(v) -> str:
    return v.isoformat() if v else ""


# ------------------------------------------------------------------ documents


def _uploader(name: str, staff: bool, own_uploader: str) -> str:
    """Staff see who uploaded a file; anyone else only sees their own name."""
    return name if staff or same_person(name, own_uploader) else ""


def batch_fetch_docs(
    conn: Conn, complaint_ids: list[int], include_confidential: bool, include_pending: bool = False,
    own_uploader: str = ""
) -> dict[int, list[dict]]:
    """Case documents. Resident uploads awaiting review are left out unless asked for:
    only the filer and staff who may see who complained get those. `own_uploader` also gets every file they added."""
    if not complaint_ids:
        return {}
    out: dict[int, list[dict]] = {}
    for r in queries.document_rows(conn, complaint_ids, include_confidential, include_pending, own_uploader):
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


def fetch_docs(
    conn: Conn, complaint_id: int, include_confidential: bool, include_pending: bool = False, own_uploader: str = ""
) -> list[dict]:
    return batch_fetch_docs(conn, [complaint_id], include_confidential, include_pending, own_uploader).get(complaint_id, [])


def adds_files_as(user: dict) -> str:
    """The name whose files this caller may open because they added them, or "" for a token, which is not its owner."""
    return user["username"] if in_person(user) else ""


def follows_own_cases(user: dict | None) -> bool:
    """Whether this caller may see the cases they filed: anyone signed in, and a token that may track its owner's reports."""
    return bool(user and (in_person(user) or has_permission(user, "complaints.submit")))


def may_handle_file(doc: Row, user: dict) -> bool:
    """Whether staff may see, release and delete a file. What a resident sent can tell them who complained, until someone
    has reviewed it. Whoever added a file may always handle it. `queries.document_rows` lists by the same rule."""
    return (
        not (doc["is_confidential"] or doc["pending_review"])
        or same_person(doc["uploaded_by"], adds_files_as(user))
        or has_permission(user, "complaints.view_private")
    )


def restricted_doc_counts(conn: Conn, complaint_ids: list[int], user: dict) -> dict[int, int]:
    """Confidential and unreviewed files hidden from this viewer, so staff know evidence exists."""
    if not complaint_ids or has_permission(user, "complaints.view_private"):
        return {}
    return queries.count_restricted_documents(conn, complaint_ids, adds_files_as(user))


# ------------------------------------------------------------------ history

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
        if action == "submitted" and person(actor):
            return "Resident"
    return actor


def batch_fetch_activity(
    conn: Conn,
    complaint_ids: list[int],
    include_internal: bool,
    include_complainant_private: bool = True,
    complainant_usernames: dict[int, str] | None = None,
) -> dict[int, list[dict]]:
    if not complaint_ids:
        return {}
    cnames = complainant_usernames or {}
    out: dict[int, list[dict]] = {}
    for r in queries.activity_rows(conn, complaint_ids, include_internal):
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


def fetch_activity(
    conn: Conn,
    complaint_id: int,
    include_internal: bool,
    include_complainant_private: bool = True,
    complainant_username: str = "",
) -> list[dict]:
    names = {complaint_id: complainant_username}
    return batch_fetch_activity(conn, [complaint_id], include_internal, include_complainant_private, names).get(complaint_id, [])


# ------------------------------------------------------------------ messages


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
    cnames = complainant_usernames or {}
    out: dict[int, list[dict]] = {}
    for r in queries.message_rows(conn, complaint_ids, include_internal):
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


def fetch_messages(
    conn: Conn,
    complaint_id: int,
    include_internal: bool,
    include_sender: bool = True,
    include_complainant_private: bool = True,
    complainant_username: str = "",
) -> list[dict]:
    names = {complaint_id: complainant_username}
    return batch_fetch_messages(
        conn, [complaint_id], include_internal, include_sender, include_complainant_private, names
    ).get(complaint_id, [])


# ------------------------------------------------------------------ reinspections


def batch_fetch_reinspections(conn: Conn, complaint_ids: list[int]) -> dict[int, list[dict]]:
    if not complaint_ids:  # harmless: with no cases the query below finds no rows and the answer is the same
        return {}
    out: dict[int, list[dict]] = {}
    for r in queries.reinspection_rows(conn, complaint_ids):
        out.setdefault(r["complaint_id"], []).append({
            "id": r["id"],
            "complaint_id": r["complaint_id"],
            "inspect_date": iso_or_empty(r["inspect_date"]),
            "inspector": r["inspector"],
            "outcome": r["outcome"],
            "notes": r["notes"],
            "created_at": iso_or_empty(r["created_at"]),
        })
    return out


# ------------------------------------------------------------------ the whole case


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
        "date_observed": iso_or_empty(row["date_observed"]),
        "status": row["status"],
        "assisting_agency": row["assisting_agency"],
        "investigation_report": row["investigation_report"],
        "nov_issued_at": iso_or_empty(row["nov_issued_at"]),
        "nov_issuing_official": row["nov_issuing_official"],
        "nov_violation_datetime": row["nov_violation_datetime"],
        "nov_required_action": row["nov_required_action"],
        "nov_compliance_deadline": iso_or_empty(row["nov_compliance_deadline"]),
        "hearing_requested_at": iso_or_empty(row["hearing_requested_at"]),
        "council_meeting_date": iso_or_empty(row["council_meeting_date"]),
        "final_resolution": row["final_resolution"],
        "resolved_at": iso_or_empty(row["resolved_at"]),
        "created_at": iso_or_empty(row["created_at"]),
        "updated_at": iso_or_empty(row["updated_at"]),
        "code_section_id": row["code_section_id"],
        "enforcement_stage": row["enforcement_stage"] or "intake",
        "reinspection_date": iso_or_empty(row["reinspection_date"]),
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
            "nov_observed_violation": row["nov_observed_violation"] if include_internal else "",
            "can_view_private": include_complainant_private,
        }
    )
    return base


def load_staff_case(conn: Conn, complaint_id: int, user: dict, row: Row | None = None) -> dict:
    """Full case detail for the staff workspace, as `user` may see it; every staff action returns this shape."""
    can_view_private = has_permission(user, "complaints.view_private")
    if row is None:
        row = queries.case_row(conn, complaint_id)
    if not row:
        raise HTTPException(status_code=404, detail="Complaint not found")
    username = row["complainant_username"] or ""
    out = serialize_private(
        row,
        docs=fetch_docs(conn, complaint_id, include_confidential=can_view_private, include_pending=can_view_private, own_uploader=adds_files_as(user)),
        activity=fetch_activity(
            conn, complaint_id, include_internal=True, include_complainant_private=can_view_private, complainant_username=username
        ),
        messages=fetch_messages(
            conn, complaint_id, include_internal=True, include_complainant_private=can_view_private, complainant_username=username
        ),
        include_internal=True,
        include_complainant_private=can_view_private,
        reinspections=batch_fetch_reinspections(conn, [complaint_id]).get(complaint_id, []),
        linked_code_section=linked_section(conn, row["code_section_id"]),
    )
    out["restricted_document_count"] = restricted_doc_counts(conn, [complaint_id], user).get(complaint_id, 0)
    out["work_orders"] = orders_from_cases(conn, [complaint_id]).get(complaint_id, [])
    return out
