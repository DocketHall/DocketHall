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

import re

from ...text.search_words import containing
from ...db.rows import Conn, Row
from .finality import AGENDA_IS_FINALIZED, MINUTES_ARE_APPROVED

_EXCERPT = (
    "ts_headline('english', {column}, websearch_to_tsquery('english', %(query)s), "
    "'MaxWords=45, MinWords=15, StartSel=**, StopSel=**, MaxFragments=2, FragmentDelimiter= ... ')"
)


def _visible(published_only: bool) -> tuple[str, str]:
    """Which agendas may be found, and for which of them the minutes may be too."""
    return (AGENDA_IS_FINALIZED, MINUTES_ARE_APPROVED) if published_only else ("TRUE", "TRUE")


def _words(terms: list[str]) -> dict[str, str]:
    return {f"word{n}": containing(term) for n, term in enumerate(terms)}


def _has_every_word(terms: list[str], columns: tuple[str, ...]) -> str:
    """SQL that is true when each word is in one of the columns."""
    return " AND ".join(
        "(" + " OR ".join(f"{column} ILIKE %({word})s" for column in columns) + ")" for word in _words(terms)
    )


def _item_has_every_word(terms: list[str], minutes: str) -> str:
    """The same for an agenda item. Its minutes count only where ``minutes`` is true."""
    return _has_every_word(
        terms, ("ai.title", "ai.description", "ai.recommended_motion", f"CASE WHEN {minutes} THEN ai.minutes_notes END")
    )


# The text of an uploaded packet can be as long as a book, so it is never read for a search: these use an index.
# The first has the minutes only once they are approved (see schema.py, which has an index for each).
_PUBLIC_TEXT = "found.public_search"
_ALL_TEXT = (
    "to_tsvector('english', coalesce(found.title, '') || ' ' || coalesce(found.body, '') || ' ' || "
    "coalesce(found.uploaded_packet_text, '') || ' ' || coalesce(found.uploaded_minutes_text, ''))"
)


def text_matches(*, published_only: bool) -> str:
    """SQL that is true for an agenda ``a`` whose title, packet or minutes have ``query``, or words that start as in ``starts``.

    It does not check that the agenda is finalized.
    """
    return (
        f"a.id IN (SELECT found.id FROM agendas found WHERE {_PUBLIC_TEXT if published_only else _ALL_TEXT} "
        "@@ (websearch_to_tsquery('english', %(query)s) || to_tsquery('english', %(starts)s)))"
    )


_QUERY = "(websearch_to_tsquery('english', %(query)s) || to_tsquery('english', %(starts)s))"


def attachment_matches(*, published_only: bool) -> str:
    """SQL like ``text_matches``, for the PDFs attached to the items of an agenda ``a``.

    Residents get those files only where no uploaded packet takes their place.
    """
    shown = "AND a.uploaded_packet_key = ''" if published_only else ""
    return (
        "(a.id IN (SELECT i.agenda_id FROM agenda_document_texts t JOIN agenda_documents d ON d.id = t.document_id "
        f"JOIN agenda_items i ON i.id = d.agenda_item_id WHERE t.search @@ {_QUERY}) {shown})"
    )


def places_found(conn: Conn, agenda_ids: list[int], words: str, *, published_only: bool) -> dict[int, list[Row]]:
    """Where the words are in the files of these agendas: the packet, the minutes, then the attachments.

    For each file, the first page that has all the words, with the text around them. ``page`` is None where a text was
    saved before its pages were told apart. Whether the agendas may be seen is for the caller to have checked.
    """
    _, minutes = _visible(published_only)
    shown = "AND a.uploaded_packet_key = ''" if published_only else ""
    rows = conn.execute(
        "SELECT files.agenda_id, files.file, files.document_id, files.name, "
        "  CASE WHEN files.text LIKE '%%' || chr(12) || '%%' THEN found.page END AS page, "
        f"  ts_headline('english', found.words, {_QUERY}, "
        "    'MaxWords=18, MinWords=6, StartSel=\"\", StopSel=\"\", MaxFragments=1') AS excerpt "
        "FROM ( "
        "  SELECT a.id AS agenda_id, 1 AS rank, 'packet' AS file, NULL::bigint AS document_id, a.uploaded_packet_name AS name, a.uploaded_packet_text AS text "
        "  FROM agendas a WHERE a.id = ANY(%(ids)s) "
        "  UNION ALL SELECT a.id, 2, 'minutes', NULL, a.uploaded_minutes_name, a.uploaded_minutes_text "
        f"  FROM agendas a WHERE a.id = ANY(%(ids)s) AND {minutes} "
        "  UNION ALL SELECT a.id, 3, 'attachment', d.id, COALESCE(NULLIF(d.title, ''), d.filename), t.text "
        "  FROM agendas a JOIN agenda_items i ON i.agenda_id = a.id JOIN agenda_documents d ON d.agenda_item_id = i.id "
        f"  JOIN agenda_document_texts t ON t.document_id = d.id WHERE a.id = ANY(%(ids)s) AND t.search @@ {_QUERY} {shown} "
        ") files CROSS JOIN LATERAL ( "
        "  SELECT page, words FROM unnest(string_to_array(files.text, chr(12))) WITH ORDINALITY AS pages(words, page) "
        f"  WHERE to_tsvector('english', words) @@ {_QUERY} ORDER BY page LIMIT 1 "
        ") found ORDER BY files.agenda_id, files.rank, files.document_id",
        {"ids": agenda_ids, "query": words, "starts": word_starts(words)},
    ).fetchall()
    places: dict[int, list[Row]] = {}
    for row in rows:
        places.setdefault(row["agenda_id"], []).append(row)
    return places


def place_link(place: Row) -> str:
    """The address of the file for residents, opened at the page."""
    file = f"documents/{place['document_id']}/file" if place["document_id"] else f"{place['file']}.pdf"
    return f"/api/agendas/public/{place['agenda_id']}/{file}{'#page=' + str(place['page']) if place['page'] else ''}"


def place_name(place: Row) -> str:
    """"Packet, page 34", for people."""
    name = place["name"] if place["document_id"] else place["file"].capitalize()
    return f"{name}, page {place['page']}" if place["page"] else name


def word_starts(text: str) -> str:
    """Every word of ``text`` as the start of a word, for ``text_matches``."""
    return " & ".join(f"{word}:*" for word in re.findall(r"[^\W_]+", text))


def search_agendas(conn: Conn, query: str, terms: list[str], limit: int, *, published_only: bool) -> list[Row]:
    """Agendas with the query or with every term, the latest meeting first.

    Pass ``published_only`` for anyone who does not manage agendas. It leaves out drafts, and minutes not yet approved.
    """
    agendas, minutes = _visible(published_only)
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
        f"  OR {text_matches(published_only=published_only)} "
        f"  OR {attachment_matches(published_only=published_only)} "
        f"  OR ({_has_every_word(terms, ('a.title', 'a.body'))}) "
        f"  OR EXISTS (SELECT 1 FROM agenda_items ai WHERE ai.agenda_id = a.id AND ({_item_has_every_word(terms, minutes)})) "
        ") "
        "ORDER BY a.meeting_date DESC NULLS LAST, a.id DESC LIMIT %(limit)s",
        {**_words(terms), "query": query, "starts": word_starts(" ".join(terms)), "phrase": containing(query), "limit": limit},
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
