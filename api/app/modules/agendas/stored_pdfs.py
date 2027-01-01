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

"""What the PDF accessibility tools need to know about agenda attachments, packets and minutes."""
from ...registry.module_parts import StoredPdfKind, StoredPdfTable
from ...db.rows import Conn
from .finality import is_council_finalized, require_agenda_not_finalized
from .agenda_pdf.packet_and_minutes import attachment_file_path


def _meeting_paper_title(paper: str) -> str:
    """SQL for the name of a packet or minutes. The date tells the meetings of one body apart."""
    return (
        f"title || ' — {paper}' || CASE WHEN meeting_date IS NULL OR position(meeting_date::text in title) > 0 "
        "OR position(to_char(meeting_date, 'FMDD Mon YYYY') in title) > 0 "
        "THEN '' ELSE ' (' || to_char(meeting_date, 'FMDD Mon YYYY') || ')' END"
    )


def _agenda_of_document(conn: Conn, document_id: int) -> int | None:
    row = conn.execute(
        "SELECT i.agenda_id FROM agenda_documents d "
        "JOIN agenda_items i ON i.id = d.agenda_item_id WHERE d.id = %s",
        (document_id,),
    ).fetchone()
    return int(row["agenda_id"]) if row and row["agenda_id"] is not None else None


def _document_agenda_is_finalized(conn: Conn, document_id: int) -> bool:
    agenda_id = _agenda_of_document(conn, document_id)
    return agenda_id is not None and is_council_finalized(conn, agenda_id)


def _document_is_public(conn: Conn, document_id: int) -> bool:
    """An uploaded packet replaces the assembled one and may leave attachments out, so then none is public."""
    agenda_id = _agenda_of_document(conn, document_id)
    if agenda_id is None or not is_council_finalized(conn, agenda_id):
        return False
    row = conn.execute("SELECT uploaded_packet_key FROM agendas WHERE id = %s", (agenda_id,)).fetchone()
    return bool(row and not (row["uploaded_packet_key"] or "").strip())


def _packet_is_public(conn: Conn, agenda_id: int) -> bool:
    """The web version is of the uploaded packet, so it goes when that is removed."""
    if not is_council_finalized(conn, agenda_id):
        return False
    row = conn.execute("SELECT uploaded_packet_key FROM agendas WHERE id = %s", (agenda_id,)).fetchone()
    return bool(row and (row["uploaded_packet_key"] or "").strip())


def _minutes_are_public(conn: Conn, agenda_id: int) -> bool:
    if not is_council_finalized(conn, agenda_id):
        return False
    row = conn.execute("SELECT minutes_status, uploaded_minutes_key FROM agendas WHERE id = %s", (agenda_id,)).fetchone()
    return bool(row and (row["minutes_status"] or "draft") == "approved" and (row["uploaded_minutes_key"] or "").strip())


def _require_agenda_unlocked(conn: Conn, agenda_id: int) -> None:
    require_agenda_not_finalized(
        conn,
        agenda_id,
        conflict_detail="This agenda is published, so its stored PDF cannot be modified in place. Publish a web version instead.",
    )


def _require_document_unlocked(conn: Conn, document_id: int) -> None:
    agenda_id = _agenda_of_document(conn, document_id)
    if agenda_id is not None:
        _require_agenda_unlocked(conn, agenda_id)


def _packet_url(_conn: Conn, agenda_id: int) -> str:
    return f"/api/agendas/public/{agenda_id}/packet.pdf"


def _minutes_url(_conn: Conn, agenda_id: int) -> str:
    return f"/api/agendas/public/{agenda_id}/minutes.pdf"


def _document_url(conn: Conn, document_id: int) -> str:
    return attachment_file_path(_agenda_of_document(conn, document_id), document_id)


STORED_PDFS = (
    StoredPdfKind(
        "agenda_document", "agendas", "agendas.manage", "Agendas", position=10,
        stored_in=StoredPdfTable(
            "agenda_documents", "object_key",
            title_sql="COALESCE(NULLIF(title, ''), NULLIF(filename, ''), 'Agenda Document')",
            filename_sql="COALESCE(filename, 'document.pdf')",
            listed_sql="(LOWER(filename) LIKE '%.pdf' OR content_type = 'application/pdf')",
            has_digest=True, stored_column="file_stored_at",
        ),
        public_url=_document_url,
        opens_pdf_tools=True,
        is_public=_document_is_public,
        is_locked=_document_agenda_is_finalized,
        require_unlocked=_require_document_unlocked,
    ),
    StoredPdfKind(
        "agenda_packet", "agendas", "agendas.manage", "Agendas", position=10,
        stored_in=StoredPdfTable(
            "agendas", "uploaded_packet_key", title_sql=_meeting_paper_title("Packet"), filename_sql="'packet.pdf'",
            stored_column="uploaded_packet_stored_at",
        ),
        public_url=_packet_url,
        opens_pdf_tools=True,
        is_public=_packet_is_public,
        is_locked=is_council_finalized,
        require_unlocked=_require_agenda_unlocked,
    ),
    StoredPdfKind(
        "agenda_minutes", "agendas", "agendas.manage", "Agendas", position=10,
        stored_in=StoredPdfTable(
            "agendas", "uploaded_minutes_key", title_sql=_meeting_paper_title("Minutes"), filename_sql="'minutes.pdf'",
            stored_column="uploaded_minutes_stored_at",
        ),
        public_url=_minutes_url,
        resident_facing=False,
        opens_pdf_tools=True,
        is_public=_minutes_are_public,
        is_locked=is_council_finalized,
        require_unlocked=_require_agenda_unlocked,
    ),
)
