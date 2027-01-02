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

"""The SQL behind one meeting: its live board, its minutes, its uploaded PDFs and what residents see of it.

The rules are in live_meeting, minutes, uploaded_pdfs, packets and public_agenda.
"""
from __future__ import annotations

from typing import Literal

from psycopg import sql

from ...db.rows import Conn, Row, returned_row
from ...saving.writes import insert_row


def agenda_exists(conn: Conn, agenda_id: int) -> bool:
    return conn.execute("SELECT 1 FROM agendas WHERE id = %s", (agenda_id,)).fetchone() is not None


def lock_agenda_row(conn: Conn, agenda_id: int) -> None:
    conn.execute("SELECT 1 FROM agendas WHERE id = %s FOR UPDATE", (agenda_id,))


def item_is_on_agenda(conn: Conn, agenda_id: int, item_id: int) -> bool:
    return conn.execute(
        "SELECT 1 FROM agenda_items WHERE id = %s AND agenda_id = %s", (item_id, agenda_id)
    ).fetchone() is not None


def title_and_time(conn: Conn, agenda_id: int) -> Row:
    return returned_row(conn.execute("SELECT title, meeting_date, meeting_time FROM agendas WHERE id = %s", (agenda_id,)))


# ------------------------------------------------------------------ the live board


def agenda_on_board(conn: Conn, agenda_id: int) -> Row | None:
    return conn.execute(
        "SELECT id, title, meeting_date, meeting_time, status, live_item_id, live_board_active, minutes_status "
        "FROM agendas WHERE id = %s",
        (agenda_id,),
    ).fetchone()


def items_on_board(conn: Conn, agenda_id: int) -> list[Row]:
    return conn.execute(
        "SELECT id, position, title, section, recommended_motion, minutes_action, "
        "minutes_motion_by, minutes_second_by, minutes_vote, minutes_roll_call "
        "FROM agenda_items WHERE agenda_id = %s ORDER BY position ASC, id ASC",
        (agenda_id,),
    ).fetchall()


def change_live_board(conn: Conn, agenda_id: int, *, set_item: bool, item_id: int | None, active: bool | None) -> Row | None:
    """The item only changes with ``set_item``. None for ``active`` keeps what is there."""
    return conn.execute(
        "UPDATE agendas SET live_item_id = CASE WHEN %s THEN %s ELSE live_item_id END, "
        "live_board_active = COALESCE(%s, live_board_active), updated_at = now() "
        "WHERE id = %s RETURNING id, live_item_id, live_board_active",
        (set_item, item_id, active, agenda_id),
    ).fetchone()


# ------------------------------------------------------------------ minutes


def save_draft_minutes(conn: Conn, agenda_id: int, *, notes: str, attendance: str) -> None:
    conn.execute(
        "UPDATE agendas SET minutes_notes = %s, minutes_attendance = %s, minutes_status = 'draft', "
        "updated_at = now() WHERE id = %s",
        (notes, attendance, agenda_id),
    )


def insert_minutes_document(conn: Conn, values: dict) -> None:
    insert_row(conn, "agenda_documents", values)


# ------------------------------------------------------------------ uploaded PDFs

# Where an agenda keeps the key, the name and the text of each.
_UPLOADED_PDF_COLS = {
    "packet": ("uploaded_packet_key", "uploaded_packet_name", "uploaded_packet_text"),
    "minutes": ("uploaded_minutes_key", "uploaded_minutes_name", "uploaded_minutes_text"),
}


def agenda_status(conn: Conn, agenda_id: int) -> Row | None:
    """What says whether the agenda is final and its minutes are approved."""
    return conn.execute(
        "SELECT status, finalized_at, minutes_status FROM agendas WHERE id = %s",
        (agenda_id,),
    ).fetchone()


def lock_uploaded_pdf(conn: Conn, agenda_id: int, kind: Literal["packet", "minutes"]) -> Row | None:
    """The ``object_key`` and ``name`` of the uploaded PDF, with what ``agenda_status`` gives. Locks the agenda."""
    key_col, name_col, _ = _UPLOADED_PDF_COLS[kind]
    return conn.execute(
        sql.SQL("SELECT {} AS object_key, {} AS name, status, finalized_at, minutes_status FROM agendas WHERE id = %s FOR UPDATE").format(
            sql.Identifier(key_col), sql.Identifier(name_col)
        ),
        (agenda_id,),
    ).fetchone()


def save_uploaded_pdf(
    conn: Conn, agenda_id: int, kind: Literal["packet", "minutes"], *, object_key: str, name: str, text: str
) -> None:
    key_col, name_col, text_col = _UPLOADED_PDF_COLS[kind]
    conn.execute(
        sql.SQL(
            "UPDATE agendas SET {} = %s, {} = %s, {} = %s, updated_at = now() WHERE id = %s"
        ).format(sql.Identifier(key_col), sql.Identifier(name_col), sql.Identifier(text_col)),
        (object_key, name, text, agenda_id),
    )


def save_scanned_text(conn: Conn, agenda_id: int, kind: Literal["packet", "minutes"], *, object_key: str, text: str) -> bool:
    """Save the words that were read from a scan. False if that file is no longer the agenda's."""
    key_col, _, text_col = _UPLOADED_PDF_COLS[kind]
    return conn.execute(
        sql.SQL("UPDATE agendas SET {} = %s WHERE id = %s AND {} = %s").format(sql.Identifier(text_col), sql.Identifier(key_col)),
        (text, agenda_id, object_key),
    ).rowcount == 1


def uploaded_text(conn: Conn, agenda_id: int, kind: Literal["packet", "minutes"]) -> str:
    _, _, text_col = _UPLOADED_PDF_COLS[kind]
    row = conn.execute(sql.SQL("SELECT {} FROM agendas WHERE id = %s").format(sql.Identifier(text_col)), (agenda_id,)).fetchone()
    return row[0] if row else ""


def clear_uploaded_pdf(conn: Conn, agenda_id: int, kind: Literal["packet", "minutes"]) -> None:
    key_col, name_col, text_col = _UPLOADED_PDF_COLS[kind]
    conn.execute(
        sql.SQL(
            "UPDATE agendas SET {} = '', {} = '', {} = '', updated_at = now() WHERE id = %s"
        ).format(sql.Identifier(key_col), sql.Identifier(name_col), sql.Identifier(text_col)),
        (agenda_id,),
    )


# ------------------------------------------------------------------ what residents see


def packet_attachment(conn: Conn, agenda_id: int, document_id: int) -> Row | None:
    """One file of the agenda's items, with the key of the uploaded packet that is used instead of them, if any."""
    return conn.execute(
        "SELECT d.filename, d.object_key, a.uploaded_packet_key "
        "FROM agenda_documents d JOIN agenda_items i ON i.id = d.agenda_item_id "
        "JOIN agendas a ON a.id = i.agenda_id WHERE d.id = %s AND a.id = %s",
        (document_id, agenda_id),
    ).fetchone()


def approved_comments(conn: Conn, agenda_id: int) -> list[Row]:
    """The newest 200, with the item that each is about."""
    return conn.execute(
        "SELECT c.id, c.agenda_item_id, i.position, i.title, c.author_name, c.body, c.created_at "
        "FROM agenda_public_comments c "
        "LEFT JOIN agenda_items i ON i.id = c.agenda_item_id AND i.agenda_id = c.agenda_id "
        "WHERE c.agenda_id = %s AND c.status = 'approved' "
        "ORDER BY c.id DESC LIMIT 200",
        (agenda_id,),
    ).fetchall()
