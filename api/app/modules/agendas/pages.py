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


"""What agendas add to the shared pages: search, transparency figures and the bell."""
from ...dates import in_words
from ...auth.roles import has_permission
from ...civic_time import CITY_TODAY_SQL
from ...module_parts import LinkPreview
from ...notification_items import Bell, table_exists
from ...registry import is_feature_enabled
from ...rows import Conn, returned_row
from ...search_words import each_word
from .helpers import AGENDA_IS_FINALIZED, MINUTES_ARE_APPROVED
from .notifications import (
    council_proposal_items,
    missing_packet_items,
    proposal_file_items,
    public_comment_items,
    speaker_items,
)
from .text_search import text_matches, word_starts


def search(conn: Conn, like: str) -> list[dict]:
    """Finalized agendas, their items, packets and approved minutes."""
    term = like[1:-1]  # What was typed, for the full-text search.
    results: list[dict] = []
    for r in conn.execute(
        "SELECT a.id, a.title, a.body, a.meeting_date, "
        "  CASE WHEN a.uploaded_packet_text ILIKE %(like)s THEN "
        "    ts_headline('english', a.uploaded_packet_text, websearch_to_tsquery('english', %(query)s), "
        "                'MaxWords=18, MinWords=6, StartSel=\"\", StopSel=\"\", MaxFragments=1') "
        f"  WHEN {MINUTES_ARE_APPROVED} AND a.uploaded_minutes_text ILIKE %(like)s THEN "
        "    ts_headline('english', a.uploaded_minutes_text, websearch_to_tsquery('english', %(query)s), "
        "                'MaxWords=18, MinWords=6, StartSel=\"\", StopSel=\"\", MaxFragments=1') "
        "  ELSE COALESCE(( "
        "    SELECT ai.title FROM agenda_items ai "
        "    WHERE ai.agenda_id = a.id "
        "      AND concat_ws(' ', ai.title, ai.description, ai.recommended_motion, "
        f"           CASE WHEN {MINUTES_ARE_APPROVED} THEN ai.minutes_notes END) ILIKE ALL(%(words)s) "
        "    ORDER BY ai.position ASC, ai.id ASC LIMIT 1 "
        "  ), '') END AS snippet "
        "FROM agendas a "
        f"WHERE {AGENDA_IS_FINALIZED} "
        "AND ( "
        "  concat_ws(' ', a.title, a.body) ILIKE ALL(%(words)s) "
        f"  OR {text_matches(published_only=True)} "
        "  OR EXISTS ( "
        "    SELECT 1 FROM agenda_items ai WHERE ai.agenda_id = a.id "
        "    AND concat_ws(' ', ai.title, ai.description, ai.recommended_motion, "
        f"         CASE WHEN {MINUTES_ARE_APPROVED} THEN ai.minutes_notes END) ILIKE ALL(%(words)s) "
        "  ) "
        ") "
        "ORDER BY a.meeting_date DESC NULLS LAST, a.id DESC LIMIT 6",
        {"like": like, "query": term, "starts": word_starts(term), "words": each_word(like)},
    ).fetchall():
        meta = " · ".join(x for x in (r["body"], r["meeting_date"].isoformat() if r["meeting_date"] else "") if x)
        snippet = " ".join((r["snippet"] or "").split())
        subtitle = f"{meta} — {snippet}" if (meta and snippet) else (snippet or meta)
        results.append({
            "module_id": "agendas",
            "module_label": "Agenda",
            "id": r["id"],
            "title": r["title"],
            "subtitle": subtitle,
            "tab": "agendas",
            "slug": str(r["id"]),
        })
    return results


def public_figures(conn: Conn) -> list[dict]:
    """Counts for the public transparency page. They name nobody."""
    ag = returned_row(conn.execute(
        "SELECT COUNT(*) FROM agendas a "
        f"WHERE {AGENDA_IS_FINALIZED} "
        f"AND a.meeting_date >= {CITY_TODAY_SQL}"
    ))[0]
    return [{"label": "Upcoming Finalized Meetings", "value": int(ag), "tab": "agendas"}]


def action_items(bell: Bell) -> list[dict]:
    """Packets that could not be made, proposals, public comments and speaker sign-ups."""
    if bell.is_resident:
        return []
    items: list[dict] = missing_packet_items(bell.cur) if has_permission(bell.user, "agendas.manage") else []
    if (
        table_exists(bell.cur, "council_submissions")
        and is_feature_enabled("agendas", "council_submissions")
        and bell.shows("agendas_council_submission", "agendas.manage")
    ):
        items += council_proposal_items(bell.cur) + proposal_file_items(bell.cur)
    if table_exists(bell.cur, "agenda_public_comments") and bell.shows("agendas_public_comment", "agendas.manage"):
        items += public_comment_items(bell.cur)
    if table_exists(bell.cur, "agenda_speakers") and bell.shows("agendas_speaker_signup", "agendas.manage"):
        items += speaker_items(bell.cur)
    return items


def preview_agenda(conn: Conn, key: str) -> LinkPreview | None:
    """A link to a finalized agenda."""
    if not key.isdigit():
        return None
    r = conn.execute(
        "SELECT a.title, a.body, a.meeting_date FROM agendas a "
        f"WHERE a.id = %s AND {AGENDA_IS_FINALIZED} LIMIT 1",
        (int(key),),
    ).fetchone()
    return LinkPreview(
        r["title"], f"Meeting agenda & minutes ({r['body'] or 'Council'}, {in_words(r['meeting_date'])})".strip(" ,()"),
    ) if r else None
