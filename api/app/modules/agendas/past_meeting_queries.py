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

"""The queries of the import of past meetings. The rules are in past_meetings."""
from __future__ import annotations

from datetime import date

from ...db.locks import AdvisoryLock
from ...db.rows import Conn, Row, returned_row
from .finality import AGENDA_IS_OPEN

AGENDA_COLUMNS = (
    "id, title, status, finalized_at, scheduled_publish_at, minutes_status, "
    "uploaded_packet_key, uploaded_packet_name, uploaded_minutes_key, uploaded_minutes_name"
)


def wait_for_other_imports(conn: Conn) -> None:
    """Until this transaction ends: two files of one meeting, sent at once, must not start two agendas."""
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.PAST_MEETINGS,))


def lock_agendas_of_day(conn: Conn, body: str, day: date) -> list[Row]:
    """This board's agendas of one day, except those of cancelled meetings."""
    return conn.execute(
        f"SELECT {AGENDA_COLUMNS} FROM agendas WHERE body = %s AND meeting_date = %s AND cancelled_at IS NULL ORDER BY id FOR UPDATE",
        (body, day),
    ).fetchall()


def agenda_with_import(conn: Conn, digest: str) -> Row | None:
    """The agenda that an import has already given a file with this SHA-256 digest."""
    key = f"%/imported/{digest}-%"
    return conn.execute(
        "SELECT a.id, a.title FROM agendas a WHERE a.uploaded_packet_key LIKE %(key)s OR a.uploaded_minutes_key LIKE %(key)s "
        "OR EXISTS (SELECT 1 FROM agenda_items i JOIN agenda_documents d ON d.agenda_item_id = i.id "
        "           WHERE i.agenda_id = a.id AND d.object_key LIKE %(key)s) ORDER BY a.id LIMIT 1",
        {"key": key},
    ).fetchone()


def item_called(conn: Conn, agenda_id: int, title: str) -> int | None:
    found = conn.execute(
        "SELECT id FROM agenda_items WHERE agenda_id = %s AND title = %s ORDER BY id LIMIT 1", (agenda_id, title),
    ).fetchone()
    return found["id"] if found else None


def next_position(conn: Conn, agenda_id: int) -> int:
    return returned_row(conn.execute(
        "SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id = %s", (agenda_id,),
    ))[0]


def meetings_to_publish(
    conn: Conn, *, before: date, final_names: list[str], heading: int, ids: list[int] | None, limit: int | None, offset: int,
) -> list[Row]:
    """Open agendas of meetings before this day that hold an imported file. With `ids`, only those."""
    return conn.execute(
        "SELECT * FROM (SELECT a.id, a.title, a.body, a.meeting_date, a.status, a.finalized_at, a.minutes_status, "
        "a.uploaded_packet_key, a.uploaded_packet_name, a.uploaded_minutes_key, a.uploaded_minutes_name, "
        "LEFT(a.uploaded_packet_text, %s) AS packet_heading, LEFT(a.uploaded_minutes_text, %s) AS minutes_heading, "
        "ARRAY(SELECT d.filename FROM agenda_items i JOIN agenda_documents d ON d.agenda_item_id = i.id "
        "      WHERE i.agenda_id = a.id AND d.object_key LIKE '%%/imported/%%' ORDER BY d.position, d.id) AS attachments, "
        "(SELECT COUNT(DISTINCT found.number[1]) FROM ( "
        "   SELECT a.uploaded_packet_text UNION ALL SELECT a.uploaded_minutes_text "
        "   UNION ALL SELECT t.text FROM agenda_items i JOIN agenda_documents d ON d.agenda_item_id = i.id "
        "   JOIN agenda_document_texts t ON t.document_id = d.id WHERE i.agenda_id = a.id "
        " ) texts(text), LATERAL regexp_matches(texts.text, '[0-9]{3}[) .-]{1,2}[0-9]{3}[ .-][0-9]{4}', 'g') AS found(number)) AS phone_numbers, "
        "EXISTS (SELECT 1 FROM agenda_scan_queue q WHERE q.agenda_id = a.id) AS still_reading "
        "FROM agendas a WHERE a.meeting_date < %s AND a.cancelled_at IS NULL AND a.scheduled_publish_at IS NULL "
        "AND (%s::int[] IS NULL OR a.id = ANY(%s))) m "
        f"WHERE {AGENDA_IS_OPEN} AND (uploaded_packet_key LIKE '%%/imported/%%' OR uploaded_minutes_key LIKE '%%/imported/%%' OR attachments <> '{{}}') "
        "ORDER BY meeting_date, id LIMIT %s OFFSET %s",
        (heading, heading, before, ids, ids, final_names, limit, offset),
    ).fetchall()
