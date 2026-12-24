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

"""Finding agendas by words in them, their items, and their uploaded packets and minutes."""
from __future__ import annotations

from ...rows import Conn, Row
from .helpers import AGENDA_IS_FINALIZED, MINUTES_ARE_APPROVED

_EXCERPT = (
    "ts_headline('english', {column}, websearch_to_tsquery('english', %(query)s), "
    "'MaxWords=45, MinWords=15, StartSel=**, StopSel=**, MaxFragments=2, FragmentDelimiter= ... ')"
)


def _visible(published_only: bool) -> tuple[str, str]:
    """Which agendas may be found, and for which of them the minutes may be too."""
    return (AGENDA_IS_FINALIZED, MINUTES_ARE_APPROVED) if published_only else ("TRUE", "TRUE")


def _words(terms: list[str]) -> dict[str, str]:
    return {f"word{n}": f"%{term}%" for n, term in enumerate(terms)}


def _has_every_word(terms: list[str], columns: tuple[str, ...], minutes_column: str, minutes: str) -> str:
    """SQL that is true when each word is in one of the columns. The minutes count only where ``minutes`` is true."""
    return " AND ".join(
        "(" + " OR ".join(f"{column} ILIKE %({word})s" for column in columns)
        + f" OR ({minutes} AND {minutes_column} ILIKE %({word})s))"
        for word in _words(terms)
    )


def _item_has_every_word(terms: list[str], minutes: str) -> str:
    return _has_every_word(terms, ("ai.title", "ai.description", "ai.recommended_motion"), "ai.minutes_notes", minutes)


def search_agendas(conn: Conn, query: str, terms: list[str], limit: int, *, published_only: bool) -> list[Row]:
    """Agendas with the query or with every term, the latest meeting first.

    Pass ``published_only`` for anyone who does not manage agendas. It leaves out drafts, and minutes not yet approved.
    """
    agendas, minutes = _visible(published_only)
    in_agenda = _has_every_word(terms, ("a.title", "a.body", "a.uploaded_packet_text"), "a.uploaded_minutes_text", minutes)
    return conn.execute(
        "SELECT a.id, a.title, a.body, a.meeting_date, a.status, a.uploaded_packet_name, a.uploaded_packet_text, "
        f"  CASE WHEN {minutes} THEN a.uploaded_minutes_name ELSE '' END AS uploaded_minutes_name, "
        f"  CASE WHEN {minutes} THEN a.uploaded_minutes_text ELSE '' END AS uploaded_minutes_text, "
        "  CASE WHEN a.uploaded_packet_text != '' "
        f"    THEN {_EXCERPT.format(column='a.uploaded_packet_text')} ELSE '' END AS packet_snip, "
        f"  CASE WHEN {minutes} AND a.uploaded_minutes_text != '' "
        f"    THEN {_EXCERPT.format(column='a.uploaded_minutes_text')} ELSE '' END AS minutes_snip "
        "FROM agendas a "
        f"WHERE {agendas} AND ( "
        "  a.title ILIKE %(phrase)s OR a.body ILIKE %(phrase)s "
        "  OR to_tsvector('english', coalesce(a.title, '') || ' ' || coalesce(a.body, '') || ' ' "
        "       || coalesce(a.uploaded_packet_text, '') || ' ' "
        f"       || (CASE WHEN {minutes} THEN coalesce(a.uploaded_minutes_text, '') ELSE '' END)) "
        "     @@ websearch_to_tsquery('english', %(query)s) "
        f"  OR ({in_agenda}) "
        f"  OR EXISTS (SELECT 1 FROM agenda_items ai WHERE ai.agenda_id = a.id AND ({_item_has_every_word(terms, minutes)})) "
        ") "
        "ORDER BY a.meeting_date DESC NULLS LAST, a.id DESC LIMIT %(limit)s",
        {**_words(terms), "query": query, "phrase": f"%{query}%", "limit": limit},
    ).fetchall()


def matching_items(conn: Conn, agenda_id: int, terms: list[str], limit: int, *, published_only: bool) -> list[Row]:
    """The first items of an agenda with every term. Whoever asks must already be allowed to see the agenda."""
    _, minutes = _visible(published_only)
    return conn.execute(
        "SELECT ai.title, ai.section, ai.description FROM agenda_items ai "
        "JOIN agendas a ON a.id = ai.agenda_id "
        f"WHERE ai.agenda_id = %(agenda_id)s AND ({_item_has_every_word(terms, minutes)}) "
        "ORDER BY ai.position ASC, ai.id ASC LIMIT %(limit)s",
        {**_words(terms), "agenda_id": agenda_id, "limit": limit},
    ).fetchall()
