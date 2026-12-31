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

"""What the routes for council proposals share: which agendas take them, their locks, their files and their emails."""
import uuid

from fastapi import HTTPException
from pydantic import BaseModel, Field

from ...messages.told import was_told
from ...messages.mail import send_direct_email
from ...db.rows import Conn, Row, returned_row
from ...storage import document_bucket, document_storage
from ...tenancy import tenant_object_key
from ...values.civic_time import city_today
from .finality import AGENDA_IS_OPEN, final_category_names, require_agenda_not_finalized
from .helpers import load_preferences
from .schema import CopySource


class DeclineSubmissionIn(BaseModel):
    review_note: str = Field(default="", max_length=1000)


def agendas_open_to_proposals(conn: Conn) -> list[Row]:
    """The upcoming meetings, soonest first, that a proposal may ask for: of a body that takes proposals, and not final."""
    return conn.execute(
        "SELECT id, title, body, meeting_date FROM agendas "
        "WHERE LOWER(body) = ANY(SELECT LOWER(name) FROM unnest(%s::text[]) AS name) "
        f"  AND (meeting_date IS NULL OR meeting_date >= %s) AND {AGENDA_IS_OPEN} "
        "ORDER BY meeting_date ASC NULLS LAST, id DESC",
        (load_preferences(conn)["proposal_bodies"], city_today(conn), final_category_names(conn)),
    ).fetchall()


def require_target_agenda_available(conn: Conn, agenda_id: int) -> None:
    """Raise 400 unless a proposal may ask for this agenda."""
    if all(row["id"] != agenda_id for row in agendas_open_to_proposals(conn)):
        raise HTTPException(status_code=400, detail="Selected target agenda is not available")


def lock_accepted_item(conn: Conn, item_id: int | None) -> int | None:
    """Lock an accepted submission's item and return the agenda it is on now (None: backlog).

    Items can move after acceptance, so the finalized check applies to the current agenda.
    """
    row = conn.execute("SELECT agenda_id FROM agenda_items WHERE id = %s", (item_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=400, detail="Submission is not linked to an agenda item")
    if row["agenda_id"] is not None:
        require_agenda_not_finalized(conn, row["agenda_id"], "Target agenda not found")
    locked = conn.execute("SELECT agenda_id FROM agenda_items WHERE id = %s FOR UPDATE", (item_id,)).fetchone()
    if not locked or locked["agenda_id"] != row["agenda_id"]:
        raise HTTPException(status_code=409, detail="The agenda item was moved; please retry")
    return row["agenda_id"]


def require_open_for_files(sub: Row) -> None:
    """Refuse a new file for a proposal that was declined, or whose agenda item was removed since."""
    if sub["status"] == "declined":
        raise HTTPException(status_code=400, detail="Cannot attach files to a declined submission")
    if sub["status"] == "accepted" and sub["accepted_item_id"] is None:
        raise HTTPException(
            status_code=400,
            detail="The agenda item made from this proposal was removed, so it cannot take more files. Submit a new proposal.",
        )


def email_submitter(
    conn: Conn, submitted_by: int | None, subject: str, body: str, *, link_path: str
) -> str:
    """Tell the person who made a proposal. Answers whether they were emailed, for the staff member."""
    row = conn.execute("SELECT email FROM users WHERE id = %s", (submitted_by,)).fetchone()
    email = ((row and row["email"]) or "").strip()
    sent = send_direct_email([email], subject, body, link_path=link_path, conn=conn) if email else 0
    return was_told(email, sent, who="The person who proposed it")


def copy_submission_doc_object(src_key: str, prefix: str, filename: str) -> str:
    """Copy a submission attachment in object storage outside a DB transaction."""
    bucket = document_bucket()
    dst_key = tenant_object_key(f"{prefix}/{uuid.uuid4().hex[:12]}_{filename}")
    document_storage().copy_object(bucket, dst_key, CopySource(bucket, src_key))
    return dst_key


def attach_submission_doc_to_item(
    conn: Conn,
    sub_doc_id: int,
    title: str,
    filename: str,
    content_type: str,
    size_bytes: int,
    sha256: str,
    dst_key: str,
    item_id: int,
    uploaded_by: int | None,
) -> int:
    """Insert an agenda_documents row for a pre-copied submission attachment and link agenda_doc_id."""
    doc_pos = returned_row(conn.execute(
        "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_documents WHERE agenda_item_id = %s",
        (item_id,),
    ))[0]
    drow = returned_row(conn.execute(
        "INSERT INTO agenda_documents "
        "(agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (item_id, doc_pos, title, filename, content_type, size_bytes, sha256, dst_key, uploaded_by),
    ))
    agenda_doc_id = drow["id"]
    conn.execute(
        "UPDATE council_submission_documents SET agenda_doc_id = %s WHERE id = %s",
        (agenda_doc_id, sub_doc_id),
    )
    return agenda_doc_id
