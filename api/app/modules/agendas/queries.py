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

"""Agenda, item and council submission queries, shared by the staff screens and the assistant."""
from __future__ import annotations

from datetime import date

from psycopg.types.json import Jsonb

from ...offers import CityGathering, CityGatherings, AgendaBacklog, BacklogItem, MeetingDefaults, MeetingItem, MeetingItems, PublicMeeting, PublicMeetings
from ...tool_helpers import require_screen_limits
from ...writes import NOW, insert_row, update_row, upsert_row
from ...rows import Conn, Row, returned_row
from .helpers import (
    AGENDA_IS_FINALIZED,
    next_item_position,
    require_agenda_not_finalized,
    require_minutes_editable,
    touch_agenda,
)
from .models import AgendaPreferencesIn, ItemIn

_ANY_AGENDA = object()


def _item_where(item_id: int, agenda_id) -> dict:
    return {"id": item_id} if agenda_id is _ANY_AGENDA else {"id": item_id, "agenda_id": agenda_id}


def save_agenda_settings(conn: Conn, changes: dict) -> None:
    """Write only the named columns. Keys come from the request models, never from raw input."""
    if changes:
        upsert_row(conn, "agenda_preferences", "id", {"id": 1, **changes, "updated_at": NOW})


def insert_agenda(conn: Conn, values: dict, returning: str = "id") -> Row:
    return insert_row(conn, "agendas", values, returning)


def lock_agenda(conn: Conn, agenda_id: int) -> Row | None:
    """The agenda's own columns, locked until the transaction ends."""
    return conn.execute(
        "SELECT title, body, meeting_date, meeting_time, status, finalized_at, minutes_status, "
        "       uploaded_packet_key, uploaded_minutes_key "
        "FROM agendas WHERE id = %s FOR UPDATE",
        (agenda_id,),
    ).fetchone()


def _published(published_only: bool) -> str:
    return AGENDA_IS_FINALIZED if published_only else "TRUE"


def agenda_details(conn: Conn, agenda_id: int, *, published_only: bool = False) -> Row | None:
    """Pass ``published_only`` for anyone who does not manage agendas: they may not know of a draft."""
    return conn.execute(
        "SELECT a.id, a.title, a.body, a.meeting_date, a.meeting_time, a.status, a.finalized_at, a.minutes_status "
        f"FROM agendas a WHERE a.id = %s AND {_published(published_only)}",
        (agenda_id,),
    ).fetchone()


def latest_agendas(conn: Conn, limit: int, *, published_only: bool) -> list[Row]:
    """The assistant's short list, with the latest meeting first."""
    return conn.execute(
        "SELECT a.id, a.title, a.body, a.meeting_date, a.meeting_time, a.status FROM agendas a "
        f"WHERE {_published(published_only)} ORDER BY a.meeting_date DESC NULLS LAST, a.id DESC LIMIT %s",
        (limit,),
    ).fetchall()


def update_agenda(conn: Conn, agenda_id: int, changes: dict, returning: str = "id") -> Row | None:
    return update_row(conn, "agendas", {**changes, "updated_at": NOW}, {"id": agenda_id}, returning)


def stamp_finalized(conn: Conn, agenda_id: int) -> None:
    """Record when an agenda that is already in a finalized category was published, and end its schedule."""
    update_row(conn, "agendas", {"finalized_at": NOW, "scheduled_publish_at": None}, {"id": agenda_id})


def delete_agenda(conn: Conn, agenda_id: int) -> None:
    conn.execute("DELETE FROM agendas WHERE id = %s", (agenda_id,))


def lock_agendas_to_publish(conn: Conn) -> list[int]:
    """Agendas whose scheduled time has come, without those another process is publishing."""
    rows = conn.execute(
        "SELECT id FROM agendas WHERE scheduled_publish_at IS NOT NULL AND scheduled_publish_at <= now() "
        "AND finalized_at IS NULL ORDER BY id FOR UPDATE SKIP LOCKED"
    ).fetchall()
    return [r["id"] for r in rows]


def staff_agenda_list(conn: Conn, status: str | None, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        "SELECT a.id, a.title, a.body, a.meeting_date, a.meeting_time, a.status, a.finalized_at, "
        "       a.created_at, a.updated_at, a.media_url, a.media_type, a.minutes_status, a.amended_at, "
        "       COUNT(DISTINCT i.id) AS item_count, "
        "       COUNT(d.id) AS doc_count "
        "FROM agendas a "
        "LEFT JOIN agenda_items i ON i.agenda_id = a.id "
        "LEFT JOIN agenda_documents d ON d.agenda_item_id = i.id "
        "WHERE (%(status)s::text IS NULL OR a.status = %(status)s) "
        "GROUP BY a.id ORDER BY a.updated_at DESC, a.id DESC LIMIT %(limit)s OFFSET %(offset)s",
        {"status": status or None, "limit": limit, "offset": offset},
    ).fetchall()


def finalized_agenda_list(conn: Conn, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        "SELECT a.id, a.title, a.body, a.meeting_date, a.meeting_time, a.status, "
        "       a.finalized_at, a.created_at, a.updated_at, a.media_url, a.media_type, a.minutes_status, a.amended_at, "
        "       COUNT(DISTINCT i.id) AS item_count, "
        "       COUNT(d.id) AS doc_count, "
        "       a.media_captions_confirmed AND a.media_transcript <> '' AS has_transcript, "
        "       a.media_captions_confirmed AND a.media_captions_vtt <> '' AS has_captions, "
        "       COALESCE((SELECT jsonb_object_agg(s.kind, s.size_bytes) FROM agenda_pdf_sizes s "
        "                 WHERE s.agenda_id = a.id AND (s.kind <> 'minutes' OR a.minutes_status = 'approved')), '{}') AS pdf_sizes "
        "FROM agendas a "
        "LEFT JOIN agenda_items i ON i.agenda_id = a.id "
        "LEFT JOIN agenda_documents d ON d.agenda_item_id = i.id "
        f"WHERE {AGENDA_IS_FINALIZED} "
        "GROUP BY a.id ORDER BY a.meeting_date DESC NULLS LAST, a.updated_at DESC, a.id DESC LIMIT %s OFFSET %s",
        (limit, offset),
    ).fetchall()


def council_usernames(conn: Conn) -> list[str]:
    rows = conn.execute(
        "SELECT username FROM users WHERE is_active = TRUE AND role = 'council_member' ORDER BY username"
    ).fetchall()
    return [r["username"] for r in rows]


def member_accounts(conn: Conn) -> list[Row]:
    """Council accounts and everyone who has proposed an item, under the sign-in name they had."""
    return conn.execute(
        "SELECT username AS sign_in_name, first_name, last_name FROM users WHERE role = 'council_member' "
        "UNION SELECT s.submitted_username, COALESCE(u.first_name, ''), COALESCE(u.last_name, '') "
        "FROM council_submissions s LEFT JOIN users u ON u.id = s.submitted_by WHERE s.submitted_username <> ''"
    ).fetchall()


def submitter_name(conn: Conn, user_id: int | None) -> Row | None:
    return conn.execute("SELECT first_name, last_name FROM users WHERE id = %s", (user_id,)).fetchone()


def recent_roll_calls(conn: Conn) -> list:
    rows = conn.execute(
        "SELECT minutes_roll_call FROM agenda_items WHERE jsonb_array_length(minutes_roll_call) > 0 ORDER BY id DESC LIMIT 50"
    ).fetchall()
    return [r["minutes_roll_call"] for r in rows]


def ordinance_items(conn: Conn, limit: int, offset: int) -> list[Row]:
    """Items about an ordinance or a resolution, with the meeting each was on."""
    return conn.execute(
        "SELECT i.id AS item_id, i.ordinance_number, i.title, i.minutes_action, i.minutes_motion_by, "
        "       i.minutes_second_by, i.minutes_vote, i.minutes_roll_call, "
        "       a.id AS agenda_id, a.title AS agenda_title, a.body, a.meeting_date "
        "FROM agenda_items i "
        "JOIN agendas a ON a.id = i.agenda_id "
        "WHERE i.ordinance_number <> '' OR i.title ILIKE '%%ordinance%%' OR i.title ILIKE '%%resolution%%' "
        "ORDER BY a.meeting_date DESC NULLS LAST, i.id DESC "
        "LIMIT %s OFFSET %s",
        (limit, offset),
    ).fetchall()


def template(conn: Conn, template_id: int) -> Row | None:
    return conn.execute("SELECT name, items FROM agenda_templates WHERE id = %s", (template_id,)).fetchone()


def template_name_in_use(conn: Conn, name: str) -> bool:
    return conn.execute("SELECT 1 FROM agenda_templates WHERE LOWER(name) = LOWER(%s)", (name,)).fetchone() is not None


def insert_template(conn: Conn, *, name: str, body: str, meeting_time: str, items: list[dict]) -> int:
    values = {"name": name, "body": body, "meeting_time": meeting_time, "items": Jsonb(items)}
    return insert_row(conn, "agenda_templates", values)["id"]


def agenda_items(conn: Conn, agenda_id: int) -> list[Row]:
    """What staff typed about each item, in the order of the meeting."""
    return conn.execute(
        "SELECT id, position, title, description, section, presenter, recommended_motion, fiscal_impact "
        "FROM agenda_items WHERE agenda_id = %s ORDER BY position, id",
        (agenda_id,),
    ).fetchall()


def agenda_item(conn: Conn, agenda_id: int, item_id: int) -> Row | None:
    return conn.execute(
        "SELECT id, title FROM agenda_items WHERE id = %s AND agenda_id = %s", (item_id, agenda_id)
    ).fetchone()


def item_title(conn: Conn, item_id: int) -> str:
    return returned_row(conn.execute("SELECT title FROM agenda_items WHERE id = %s", (item_id,)))["title"]


def newest_item(conn: Conn, agenda_id: int) -> Row | None:
    """The item added last, wherever it is in the meeting."""
    return conn.execute(
        "SELECT id, title FROM agenda_items WHERE agenda_id = %s ORDER BY id DESC LIMIT 1", (agenda_id,)
    ).fetchone()


def section_end(conn: Conn, agenda_id: int, section: str) -> Row | None:
    """A section as the agenda spells it, ignoring capital letters, and the position of its last item."""
    return conn.execute(
        "SELECT section, MAX(position) AS last_position FROM agenda_items "
        "WHERE agenda_id = %s AND LOWER(trim(section)) = LOWER(trim(%s)) "
        "GROUP BY section ORDER BY MAX(position) DESC LIMIT 1",
        (agenda_id, section),
    ).fetchone()


def item_is_elsewhere(conn: Conn, agenda_id: int, item: Row) -> bool:
    """Whether the backlog or another agenda has the same item, so that nothing is lost with this one.

    An item with files is never a copy. Nor is a to-do made from an item: it only follows it up.
    """
    return conn.execute(
        "SELECT 1 FROM agenda_items "
        "WHERE (agenda_id IS NULL OR agenda_id <> %(agenda_id)s) "
        "  AND lower(trim(title)) = lower(trim(%(title)s)) AND trim(description) = trim(%(description)s) "
        "  AND trim(presenter) = trim(%(presenter)s) AND trim(recommended_motion) = trim(%(recommended_motion)s) "
        "  AND trim(fiscal_impact) = trim(%(fiscal_impact)s) "
        "  AND NOT EXISTS (SELECT 1 FROM agenda_documents WHERE agenda_item_id = %(id)s) LIMIT 1",
        {**{column: item[column] for column in ("id", "title", "description", "presenter", "recommended_motion", "fiscal_impact")},
         "agenda_id": agenda_id},
    ).fetchone() is not None


def move_item_to_folder(conn: Conn, item_id: int, *, position: int, folder: str, target_body: str) -> None:
    """Put an item of a deleted meeting in the backlog."""
    conn.execute(
        "UPDATE agenda_items SET "
        "agenda_id = NULL, "
        "position = %s, "
        "folder = %s, "
        "target_body = CASE WHEN target_body = '' THEN %s ELSE target_body END, "
        "todo_status = CASE WHEN todo_status = '' THEN 'open' ELSE todo_status END, "
        "source_agenda_id = NULL "
        "WHERE id = %s",
        (position, folder, target_body, item_id),
    )


def insert_item(conn: Conn, values: dict) -> int:
    return insert_row(conn, "agenda_items", values)["id"]


def update_item(conn: Conn, item_id: int, changes: dict, *, agenda_id=_ANY_AGENDA, returning: str = "id") -> Row | None:
    """Pass `agenda_id=None` to change only a backlog item."""
    return update_row(conn, "agenda_items", changes, _item_where(item_id, agenda_id), returning)


def delete_item(conn: Conn, item_id: int, agenda_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM agenda_items WHERE id = %s AND agenda_id = %s RETURNING id, title",
        (item_id, agenda_id),
    ).fetchone()


def next_backlog_position(conn: Conn) -> int:
    return returned_row(conn.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM agenda_items WHERE agenda_id IS NULL"))[0]


def find_backlog_items(conn: Conn, text: str, status: str, limit: int) -> list[Row]:
    """The newest backlog items with these words and this status in small letters. Either may be ""."""
    like = f"%{text}%"
    return conn.execute(
        "SELECT id, title, description, target_body, target_date, todo_status, assigned_to "
        "FROM agenda_items WHERE agenda_id IS NULL "
        "AND (%s = '' OR title ILIKE %s OR description ILIKE %s) "
        "AND (%s = '' OR LOWER(todo_status) = %s) ORDER BY id DESC LIMIT %s",
        (text, like, like, status, status, limit),
    ).fetchall()


def add_backlog_item(conn: Conn, values: dict) -> int:
    """Add an item at the end of the backlog, on no agenda."""
    return insert_item(conn, {**values, "agenda_id": None, "position": next_backlog_position(conn)})


def _add_offered_item(conn: Conn, item: BacklogItem) -> int:
    return add_backlog_item(conn, item._asdict())


AGENDA_BACKLOG = AgendaBacklog(add=_add_offered_item)


def _add_offered_meeting_item(conn: Conn, agenda_id: int, item: MeetingItem, user: dict) -> int:
    require_agenda_not_finalized(conn, agenda_id, f"Agenda #{agenda_id} not found")
    require_minutes_editable(conn, agenda_id, user)
    values = item._asdict()
    require_screen_limits(ItemIn, **values)
    position = next_item_position(conn, agenda_id, item.section, item.title)
    item_id = insert_item(conn, {"agenda_id": agenda_id, "position": position, **values})
    touch_agenda(conn, agenda_id)
    return item_id


MEETING_ITEMS = MeetingItems(add=_add_offered_meeting_item)


def lock_item_documents(conn: Conn, item_id: int) -> list[Row]:
    return conn.execute(
        "SELECT id, object_key FROM agenda_documents WHERE agenda_item_id = %s FOR UPDATE", (item_id,)
    ).fetchall()


def object_keys_in_use(conn: Conn, object_keys: list[str]) -> set[str]:
    """Which of these stored files an agenda document still uses."""
    rows = conn.execute(
        "SELECT object_key FROM agenda_documents WHERE object_key = ANY(%s)", (object_keys,)
    ).fetchall()
    return {r["object_key"] for r in rows}


def move_item_documents(conn: Conn, from_item_id: int, to_item_id: int) -> None:
    """Attach one item's documents after the other's."""
    last = returned_row(conn.execute(
        "SELECT COALESCE(MAX(position), 0) FROM agenda_documents WHERE agenda_item_id = %s", (to_item_id,)
    ))[0]
    conn.execute(
        "UPDATE agenda_documents SET agenda_item_id = %s, position = position + %s WHERE agenda_item_id = %s",
        (to_item_id, last, from_item_id),
    )


_SUBMISSION_LIST = (
    "SELECT s.id, s.submitted_username, s.title, s.description, s.section, "
    "       s.recommended_motion, s.fiscal_impact, s.target_date, s.target_note, "
    "       s.status, s.accepted_agenda_id, s.accepted_item_id, a.title AS accepted_agenda_title, "
    "       a.meeting_date AS accepted_agenda_date, s.reviewed_username, "
    "       s.review_note, s.created_at, s.reviewed_at, "
    "       s.target_agenda_id, ta.title AS target_agenda_title, "
    "       ta.meeting_date AS target_agenda_date "
    "FROM council_submissions s "
    "LEFT JOIN agendas a ON a.id = s.accepted_agenda_id "
    "LEFT JOIN agendas ta ON ta.id = s.target_agenda_id "
)


def insert_submission(conn: Conn, values: dict, returning: str = "id") -> Row:
    return insert_row(conn, "council_submissions", values, returning)


def submissions_to_review(conn: Conn, limit: int, offset: int) -> list[Row]:
    """Proposals that wait for staff, or that have a document that does."""
    return conn.execute(
        f"{_SUBMISSION_LIST}WHERE s.status = 'pending' "
        "   OR EXISTS (SELECT 1 FROM council_submission_documents sd "
        "              WHERE sd.submission_id = s.id AND sd.approval_status = 'pending') "
        "ORDER BY s.created_at DESC, s.id DESC LIMIT %s OFFSET %s",
        (limit, offset),
    ).fetchall()


def own_submissions(conn: Conn, user_id: int, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        f"{_SUBMISSION_LIST}WHERE s.submitted_by = %s ORDER BY s.created_at DESC, s.id DESC LIMIT %s OFFSET %s",
        (user_id, limit, offset),
    ).fetchall()


def newest_submissions(conn: Conn, user_id: int | None, status: str, limit: int, *, everyones: bool) -> list[Row]:
    """The assistant's short list: one person's proposals, or ``everyones`` for staff. ``status`` may be ""."""
    whose, person = ("", ()) if everyones else ("submitted_by = %s AND ", (user_id,))
    return conn.execute(
        "SELECT id, title, section, submitted_username, status, target_date, description "
        f"FROM council_submissions WHERE {whose}(%s = '' OR status = %s) ORDER BY id DESC LIMIT %s",
        (*person, status, status, limit),
    ).fetchall()


def pending_submission_titled(conn: Conn, user_id: int, title: str) -> Row | None:
    return conn.execute(
        "SELECT id FROM council_submissions "
        "WHERE submitted_by = %s AND status = 'pending' AND LOWER(title) = LOWER(%s) "
        "ORDER BY id DESC LIMIT 1",
        (user_id, title),
    ).fetchone()


def lock_submission(conn: Conn, submission_id: int) -> Row | None:
    return conn.execute(
        "SELECT id, submitted_by, status, title, accepted_item_id FROM council_submissions WHERE id = %s FOR UPDATE",
        (submission_id,),
    ).fetchone()


def update_submission(conn: Conn, submission_id: int, changes: dict) -> None:
    update_row(conn, "council_submissions", changes, {"id": submission_id})


def submission_document(conn: Conn, submission_id: int, document_id: int) -> Row | None:
    """One file of a proposal, with the person who made the proposal."""
    return conn.execute(
        "SELECT sd.filename, sd.content_type, sd.object_key, s.submitted_by "
        "FROM council_submission_documents sd JOIN council_submissions s ON s.id = sd.submission_id "
        "WHERE sd.id = %s AND sd.submission_id = %s",
        (document_id, submission_id),
    ).fetchone()


def delete_submission_document(conn: Conn, submission_id: int, document_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM council_submission_documents WHERE id = %s AND submission_id = %s RETURNING filename, object_key",
        (document_id, submission_id),
    ).fetchone()


# ------------------------------------------------------------------ for other modules

_PUBLIC_MEETINGS = (
    "SELECT a.id, a.title, a.body, a.meeting_date, a.meeting_time, p.meeting_location FROM agendas a "
    "JOIN agenda_preferences p ON p.id = 1 "
    f"WHERE {AGENDA_IS_FINALIZED} "
)


def public_meetings_between(conn: Conn, start: date, end: date) -> list[PublicMeeting]:
    """Meetings with a published agenda, from ``start`` until the day before ``end``."""
    rows = conn.execute(
        _PUBLIC_MEETINGS + "AND a.meeting_date >= %s AND a.meeting_date < %s ORDER BY a.meeting_date ASC, a.id ASC", (start, end)
    ).fetchall()
    return [PublicMeeting(*r) for r in rows]


def find_public_meeting(conn: Conn, meeting_id: int) -> PublicMeeting | None:
    """One such meeting, if it has a date."""
    row = conn.execute(_PUBLIC_MEETINGS + "AND a.id = %s AND a.meeting_date IS NOT NULL", (meeting_id,)).fetchone()
    return PublicMeeting(*row) if row else None


PUBLIC_MEETINGS = PublicMeetings(between=public_meetings_between, find=find_public_meeting)


def gatherings_between(conn: Conn, first: date, last: date | None) -> list[CityGathering]:
    """Meetings in those days, published or not, at the usual meeting place from the agenda preferences."""
    rows = conn.execute(
        "SELECT a.title, p.meeting_location, a.meeting_time, a.meeting_date FROM agendas a "
        "JOIN agenda_preferences p ON p.id = 1 "
        "WHERE a.meeting_date >= %s AND a.meeting_date <= COALESCE(%s::date, 'infinity') ORDER BY a.meeting_date, a.id",
        (first, last),
    ).fetchall()
    return [
        CityGathering(r["title"], r["meeting_location"], r["meeting_time"], "", r["meeting_date"], meeting=True)
        for r in rows
    ]


CITY_GATHERINGS = CityGatherings(between=gatherings_between)


def check_meeting_defaults(values: dict[str, str]) -> None:
    require_screen_limits(AgendaPreferencesIn, **values)


MEETING_DEFAULTS = MeetingDefaults(check=check_meeting_defaults, save=save_agenda_settings)
