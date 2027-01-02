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
"""The query of the register of decisions."""
from __future__ import annotations

from ...db.rows import Conn
from ...text.search_words import each_word
from .finality import AGENDA_IS_FINALIZED

# The first motion of an item is kept on the item, and the others in a table of their own.
_MOTIONS = (
    "SELECT i.id AS item_id, NULL::bigint AS motion_id, 0 AS place, i.recommended_motion AS motion, i.minutes_action, "
    "  i.minutes_motion_by, i.minutes_second_by, i.minutes_vote, i.minutes_roll_call FROM agenda_items i "
    "UNION ALL SELECT m.agenda_item_id, m.id, m.position, m.motion, m.minutes_action, "
    "  m.minutes_motion_by, m.minutes_second_by, m.minutes_vote, m.minutes_roll_call FROM agenda_item_motions m"
)
# Somebody is named with a vote. "All in favor" alone does not say who was there.
_NAMED = "EXISTS (SELECT 1 FROM jsonb_array_elements(d.minutes_roll_call) v WHERE COALESCE(v->>'member', '') <> '' AND COALESCE(v->>'vote', '') <> '')"


def decisions(conn: Conn, *, words: str, body: str, unnamed: bool, published_only: bool, limit: int, offset: int) -> list[dict]:
    rows = conn.execute(
        "SELECT a.id AS agenda_id, a.title AS agenda_title, a.body, a.meeting_date, COALESCE(a.minutes_status, 'draft') AS minutes_status, "
        "  i.ordinance_number AS number, i.title, d.item_id, d.motion_id, d.motion, d.minutes_action, d.minutes_motion_by, "
        "  d.minutes_second_by, d.minutes_vote, d.minutes_roll_call "
        f"FROM ({_MOTIONS}) d JOIN agenda_items i ON i.id = d.item_id JOIN agendas a ON a.id = i.agenda_id "
        "WHERE d.minutes_action <> '' AND a.cancelled_at IS NULL "
        "AND concat_ws(' ', i.title, i.ordinance_number, i.description, i.minutes_notes, d.motion, d.minutes_action, "
        "  d.minutes_motion_by, d.minutes_second_by) ILIKE ALL(%(words)s) "
        "AND (%(body)s = '' OR a.body = %(body)s) "
        f"AND (NOT %(unnamed)s OR NOT {_NAMED}) "
        f"AND (NOT %(published_only)s OR {AGENDA_IS_FINALIZED}) "
        "ORDER BY a.meeting_date DESC NULLS LAST, a.id DESC, i.position, i.id, d.place, d.motion_id LIMIT %(limit)s OFFSET %(offset)s",
        {"words": each_word(words), "body": body, "unnamed": unnamed, "published_only": published_only, "limit": limit, "offset": offset},
    ).fetchall()
    return [dict(zip(row.keys(), row, strict=True)) for row in rows]
