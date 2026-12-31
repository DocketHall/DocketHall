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

"""The SQL behind the list of people who signed up to speak at a meeting. The rules are in live_meeting."""
from __future__ import annotations

from ...db.rows import Conn, Row, returned_row
from ...saving.writes import insert_row

_SPEAKER_SELECT = (
    "SELECT s.id, s.agenda_id, s.agenda_item_id, s.speaker_name, s.organization, "
    "s.email, s.phone, s.stance, s.topic_note, s.queue_order, s.status, "
    "s.speaking_seconds, s.created_at, s.client_key = '' AS added_by_staff, COALESCE(i.title, '') AS item_title, i.position AS item_position, "
    # 1 for whoever speaks now or next. Nobody has a place once they spoke, were skipped or cancelled.
    "CASE WHEN s.status IN ('speaking', 'waiting') THEN (SELECT COUNT(*) FROM agenda_speakers a "
    "WHERE a.agenda_id = s.agenda_id AND a.status IN ('speaking', 'waiting') "
    "AND (a.status = 'waiting', a.queue_order, a.id) <= (s.status = 'waiting', s.queue_order, s.id)) END AS queue_place "
    "FROM agenda_speakers s "
    "LEFT JOIN agenda_items i ON i.id = s.agenda_item_id AND i.agenda_id = s.agenda_id "
)


def speakers(conn: Conn, agenda_id: int) -> list[Row]:
    return conn.execute(
        _SPEAKER_SELECT
        + "WHERE s.agenda_id = %s "
        "ORDER BY CASE s.status WHEN 'speaking' THEN 0 WHEN 'waiting' THEN 1 ELSE 2 END, s.queue_order ASC, s.id ASC",
        (agenda_id,),
    ).fetchall()


def speakers_not_cancelled(conn: Conn, agenda_id: int) -> list[Row]:
    return conn.execute(
        _SPEAKER_SELECT
        + "WHERE s.agenda_id = %s AND s.status != 'cancelled' "
        "ORDER BY CASE s.status WHEN 'speaking' THEN 0 WHEN 'waiting' THEN 1 ELSE 2 END, s.queue_order ASC, s.id ASC",
        (agenda_id,),
    ).fetchall()


def speakers_now_or_next(conn: Conn, agenda_id: int) -> list[Row]:
    return conn.execute(
        _SPEAKER_SELECT
        + "WHERE s.agenda_id = %s AND s.status IN ('speaking', 'waiting') "
        "ORDER BY CASE s.status WHEN 'speaking' THEN 0 ELSE 1 END, s.queue_order ASC, s.id ASC",
        (agenda_id,),
    ).fetchall()


def saved_speaker(conn: Conn, speaker_id: int) -> Row:
    """A speaker that this transaction added or changed."""
    return returned_row(conn.execute(_SPEAKER_SELECT + "WHERE s.id = %s", (speaker_id,)))


def count_speakers(conn: Conn, agenda_id: int, client: str) -> Row:
    """How many have signed up (``speakers``), and how many of them from this connection (``client_speakers``)."""
    return returned_row(conn.execute(
        "SELECT COUNT(*) AS speakers, COUNT(*) FILTER (WHERE client_key = %s) AS client_speakers "
        "FROM agenda_speakers WHERE agenda_id = %s AND status != 'cancelled'",
        (client, agenda_id),
    ))


def is_signed_up(conn: Conn, agenda_id: int, item_id: int | None, *, name: str, email: str, phone: str) -> bool:
    """Whether the same name with the same address or number is still waiting."""
    return conn.execute(
        "SELECT 1 FROM agenda_speakers WHERE agenda_id = %s AND agenda_item_id IS NOT DISTINCT FROM %s "
        "AND status IN ('waiting', 'speaking') AND LOWER(speaker_name) = LOWER(%s) "
        "AND ((email <> '' AND LOWER(email) = LOWER(%s)) OR (phone <> '' AND phone = %s))",
        (agenda_id, item_id, name, email, phone),
    ).fetchone() is not None


def next_queue_order(conn: Conn, agenda_id: int) -> int:
    return returned_row(conn.execute(
        "SELECT COALESCE(MAX(queue_order), 0) + 1 FROM agenda_speakers WHERE agenda_id = %s",
        (agenda_id,),
    ))[0]


def insert_speaker(conn: Conn, values: dict) -> int:
    return insert_row(conn, "agenda_speakers", values)["id"]


def save_cancel_token(conn: Conn, speaker_id: int, token_hash: str) -> None:
    conn.execute("UPDATE agenda_speakers SET cancel_token_hash = %s WHERE id = %s", (token_hash, speaker_id))


_WAITING_SIGNUP = (
    "SELECT s.id, a.title FROM agenda_speakers s JOIN agendas a ON a.id = s.agenda_id "
    "WHERE s.cancel_token_hash = %s AND s.status = 'waiting'"
)


def waiting_signup(conn: Conn, token_hash: str) -> Row | None:
    """The sign-up a cancel link is for, while it is still waiting to be called, and the title of its agenda."""
    return conn.execute(_WAITING_SIGNUP, (token_hash,)).fetchone()


def lock_waiting_signup(conn: Conn, token_hash: str) -> Row | None:
    return conn.execute(_WAITING_SIGNUP + " FOR UPDATE OF s", (token_hash,)).fetchone()


def mark_cancelled(conn: Conn, speaker_id: int) -> None:
    conn.execute("UPDATE agenda_speakers SET status = 'cancelled', updated_at = now() WHERE id = %s", (speaker_id,))


def finish_other_speakers(conn: Conn, agenda_id: int, speaker_id: int) -> None:
    """Whoever else is speaking has finished."""
    conn.execute(
        "UPDATE agenda_speakers SET status = 'completed', updated_at = now() "
        "WHERE agenda_id = %s AND status = 'speaking' AND id != %s",
        (agenda_id, speaker_id),
    )


def change_speaker(
    conn: Conn, agenda_id: int, speaker_id: int, *, status: str | None, queue_order: int | None, speaking_seconds: int | None
) -> bool:
    """None keeps what is there. False when this agenda has no such speaker."""
    return conn.execute(
        "UPDATE agenda_speakers SET "
        "status = COALESCE(%s, status), "
        "queue_order = COALESCE(%s, queue_order), "
        "speaking_seconds = COALESCE(%s, speaking_seconds), "
        "updated_at = now() "
        "WHERE id = %s AND agenda_id = %s RETURNING id",
        (status, queue_order, speaking_seconds, speaker_id, agenda_id),
    ).fetchone() is not None


def delete_speaker(conn: Conn, agenda_id: int, speaker_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM agenda_speakers WHERE id = %s AND agenda_id = %s RETURNING speaker_name",
        (speaker_id, agenda_id),
    ).fetchone()
