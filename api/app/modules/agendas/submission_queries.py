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

"""The SQL for changing and deciding on council members' proposals and their files. Lists of them are in queries.

The rules are in council_submissions, submission_documents and submission_review.
"""
from __future__ import annotations

from ...db.rows import Conn, Row, returned_row
from ...saving.writes import insert_row

# ------------------------------------------------------------------ proposals


def count_pending_submissions(conn: Conn, user_id: int) -> int:
    return returned_row(conn.execute(
        "SELECT COUNT(*) FROM council_submissions WHERE submitted_by = %s AND status = 'pending'",
        (user_id,),
    ))[0]


def account_email(conn: Conn, user_id: int) -> str:
    row = conn.execute("SELECT email FROM users WHERE id = %s", (user_id,)).fetchone()
    return (row["email"] or "") if row else ""


def submission_status(conn: Conn, submission_id: int) -> str | None:
    row = conn.execute("SELECT status FROM council_submissions WHERE id = %s", (submission_id,)).fetchone()
    return row["status"] if row else None


def submission_taking_files(conn: Conn, submission_id: int) -> Row | None:
    """What says whether a person may add a file to the proposal."""
    return conn.execute(
        "SELECT submitted_by, status, accepted_item_id FROM council_submissions WHERE id = %s",
        (submission_id,),
    ).fetchone()


def lock_submission_to_edit(conn: Conn, submission_id: int) -> Row | None:
    return conn.execute(
        "SELECT submitted_by, status, title, description, section, recommended_motion, fiscal_impact, "
        "       target_agenda_id, target_date, target_note "
        "FROM council_submissions WHERE id = %s FOR UPDATE",
        (submission_id,),
    ).fetchone()


def lock_submission_to_accept(conn: Conn, submission_id: int) -> Row | None:
    return conn.execute(
        "SELECT id, title, description, section, recommended_motion, fiscal_impact, "
        "       target_agenda_id, target_date, status, submitted_by "
        "FROM council_submissions WHERE id = %s FOR UPDATE",
        (submission_id,),
    ).fetchone()


def lock_submission_to_remove(conn: Conn, submission_id: int) -> Row | None:
    """For deleting or declining it."""
    return conn.execute(
        "SELECT submitted_by, status, title FROM council_submissions WHERE id = %s FOR UPDATE",
        (submission_id,),
    ).fetchone()


def delete_submission(conn: Conn, submission_id: int) -> None:
    conn.execute("DELETE FROM council_submissions WHERE id = %s", (submission_id,))


def mark_submission_accepted(
    conn: Conn, submission_id: int, *, agenda_id: int, item_id: int, reviewer_id: int, reviewer: str
) -> None:
    conn.execute(
        "UPDATE council_submissions "
        "SET status = 'accepted', accepted_agenda_id = %s, accepted_item_id = %s, "
        "    reviewed_by = %s, reviewed_username = %s, reviewed_at = now() "
        "WHERE id = %s",
        (agenda_id, item_id, reviewer_id, reviewer, submission_id),
    )


def mark_submission_declined(conn: Conn, submission_id: int, *, note: str, reviewer_id: int, reviewer: str) -> None:
    conn.execute(
        "UPDATE council_submissions "
        "SET status = 'declined', review_note = %s, reviewed_by = %s, "
        "    reviewed_username = %s, reviewed_at = now() "
        "WHERE id = %s",
        (note, reviewer_id, reviewer, submission_id),
    )


def body_of_agenda(conn: Conn, agenda_id: int | None) -> str | None:
    row = conn.execute("SELECT body FROM agendas WHERE id = %s", (agenda_id,)).fetchone()
    return row["body"] if row else None


def title_body_and_day(conn: Conn, agenda_id: int) -> Row:
    return returned_row(conn.execute("SELECT title, body, meeting_date FROM agendas WHERE id = %s", (agenda_id,)))


# ------------------------------------------------------------------ their files


def documents_of_submissions(conn: Conn, submission_ids: list[int]) -> list[Row]:
    return conn.execute(
        "SELECT id, submission_id, title, filename, size_bytes, approval_status, review_note, "
        "       uploaded_username, created_at "
        "FROM council_submission_documents "
        "WHERE submission_id = ANY(%s) ORDER BY id ASC",
        (submission_ids,),
    ).fetchall()


def submission_file_keys(conn: Conn, submission_id: int) -> list[str]:
    rows = conn.execute(
        "SELECT object_key FROM council_submission_documents WHERE submission_id = %s",
        (submission_id,),
    ).fetchall()
    return [r["object_key"] for r in rows]


def count_submission_documents(conn: Conn, submission_id: int) -> int:
    return returned_row(conn.execute(
        "SELECT COUNT(*) FROM council_submission_documents WHERE submission_id = %s",
        (submission_id,),
    ))[0]


def files_to_copy(conn: Conn, submission_id: int) -> list[Row]:
    """The files that were not declined."""
    return conn.execute(
        "SELECT id, filename, object_key "
        "FROM council_submission_documents "
        "WHERE submission_id = %s AND approval_status != 'declined' ORDER BY id ASC",
        (submission_id,),
    ).fetchall()


def files_to_attach(conn: Conn, submission_id: int) -> list[Row]:
    """The files that were not declined, with all that the agenda item needs of them."""
    return conn.execute(
        "SELECT id, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by "
        "FROM council_submission_documents "
        "WHERE submission_id = %s AND approval_status != 'declined' ORDER BY id ASC",
        (submission_id,),
    ).fetchall()


def insert_submission_document(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "council_submission_documents", values, "id, created_at")


def document_to_approve(conn: Conn, submission_id: int, document_id: int) -> Row | None:
    return conn.execute(
        "SELECT sd.id, sd.title, sd.filename, sd.content_type, sd.size_bytes, sd.sha256, "
        "       sd.object_key, sd.uploaded_by, sd.approval_status, "
        "       s.accepted_item_id "
        "FROM council_submission_documents sd "
        "JOIN council_submissions s ON s.id = sd.submission_id "
        "WHERE sd.id = %s AND sd.submission_id = %s",
        (document_id, submission_id),
    ).fetchone()


def lock_document_to_approve(conn: Conn, submission_id: int, document_id: int) -> Row | None:
    return conn.execute(
        "SELECT sd.id, sd.title, sd.filename, sd.content_type, sd.size_bytes, sd.sha256, "
        "       sd.object_key, sd.uploaded_by, sd.approval_status, "
        "       s.accepted_item_id, s.submitted_by, s.title AS proposal "
        "FROM council_submission_documents sd "
        "JOIN council_submissions s ON s.id = sd.submission_id "
        "WHERE sd.id = %s AND sd.submission_id = %s FOR UPDATE OF sd",  # harmless: the caller found it under this proposal, and a file never moves
        (document_id, submission_id),
    ).fetchone()


def lock_document_to_decline(conn: Conn, submission_id: int, document_id: int) -> Row | None:
    return conn.execute(
        "SELECT sd.approval_status, sd.filename, s.submitted_by, s.title AS proposal "
        "FROM council_submission_documents sd JOIN council_submissions s ON s.id = sd.submission_id "
        "WHERE sd.id = %s AND sd.submission_id = %s FOR UPDATE OF sd",
        (document_id, submission_id),
    ).fetchone()


def approve_document(conn: Conn, document_id: int, *, reviewer_id: int, reviewer: str) -> None:
    conn.execute(
        "UPDATE council_submission_documents "
        "SET approval_status = 'approved', reviewed_by = %s, reviewed_username = %s, reviewed_at = now() "
        "WHERE id = %s",
        (reviewer_id, reviewer, document_id),
    )


def decline_document(conn: Conn, document_id: int, *, note: str, reviewer_id: int, reviewer: str) -> None:
    conn.execute(
        "UPDATE council_submission_documents "
        "SET approval_status = 'declined', review_note = %s, reviewed_by = %s, reviewed_username = %s, reviewed_at = now() "
        "WHERE id = %s",
        (note, reviewer_id, reviewer, document_id),
    )
