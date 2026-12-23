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
from ..agendas.notifications import council_proposal_items, missing_packet_items, public_comment_items, speaker_items
from ..auth.roles import has_permission
from ..civic_time import CITY_TODAY_SQL
from ..module_parts import LinkPreview
from ..notification_items import Bell, table_exists
from ..registry import is_feature_enabled
from ..rows import Conn, returned_row


def search(conn: Conn, like: str) -> list[dict]:
    """Finalized agendas, their items, packets and approved minutes."""
    term = like[1:-1]  # What was typed, for the full-text search.
    results: list[dict] = []
    for r in conn.execute(
        "SELECT a.id, a.title, a.body, a.meeting_date, "
        "  CASE WHEN a.uploaded_packet_text ILIKE %s THEN "
        "    ts_headline('english', a.uploaded_packet_text, websearch_to_tsquery('english', %s), "
        "                'MaxWords=18, MinWords=6, StartSel=, StopSel=, MaxFragments=1') "
        "  WHEN COALESCE(a.minutes_status, 'draft') = 'approved' AND a.uploaded_minutes_text ILIKE %s THEN "
        "    ts_headline('english', a.uploaded_minutes_text, websearch_to_tsquery('english', %s), "
        "                'MaxWords=18, MinWords=6, StartSel=, StopSel=, MaxFragments=1') "
        "  ELSE COALESCE(( "
        "    SELECT ai.title FROM agenda_items ai "
        "    WHERE ai.agenda_id = a.id "
        "      AND (ai.title ILIKE %s OR ai.description ILIKE %s OR ai.recommended_motion ILIKE %s "
        "           OR (COALESCE(a.minutes_status, 'draft') = 'approved' AND ai.minutes_notes ILIKE %s)) "
        "    ORDER BY ai.position ASC, ai.id ASC LIMIT 1 "
        "  ), '') END AS snippet "
        "FROM agendas a "
        "WHERE (a.finalized_at IS NOT NULL OR STARTS_WITH(LOWER(a.status), 'finalized')) "
        "AND ( "
        "  a.title ILIKE %s OR a.body ILIKE %s "
        "  OR a.uploaded_packet_text ILIKE %s "
        "  OR (COALESCE(a.minutes_status, 'draft') = 'approved' AND a.uploaded_minutes_text ILIKE %s) "
        "  OR to_tsvector('english', coalesce(a.title, '') || ' ' || coalesce(a.body, '') || ' ' || coalesce(a.uploaded_packet_text, '') || ' ' || (CASE WHEN COALESCE(a.minutes_status, 'draft') = 'approved' THEN coalesce(a.uploaded_minutes_text, '') ELSE '' END)) @@ websearch_to_tsquery('english', %s) "
        "  OR EXISTS ( "
        "    SELECT 1 FROM agenda_items ai WHERE ai.agenda_id = a.id "
        "    AND (ai.title ILIKE %s OR ai.description ILIKE %s OR ai.recommended_motion ILIKE %s "
        "         OR (COALESCE(a.minutes_status, 'draft') = 'approved' AND ai.minutes_notes ILIKE %s)) "
        "  ) "
        ") "
        "ORDER BY a.meeting_date DESC NULLS LAST, a.id DESC LIMIT 6",
        (
            like, term, like, term,
            like, like, like, like,
            like, like, like, like, term,
            like, like, like, like,
        ),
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
        "SELECT COUNT(*) FROM agendas "
        "WHERE (finalized_at IS NOT NULL OR LOWER(status) LIKE 'finalized%') "
        f"AND meeting_date >= {CITY_TODAY_SQL}"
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
        items += council_proposal_items(bell.cur)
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
        "SELECT title, body, meeting_date FROM agendas "
        "WHERE id = %s AND (finalized_at IS NOT NULL OR LOWER(status) LIKE 'finalized%%') LIMIT 1",
        (int(key),),
    ).fetchone()
    return LinkPreview(
        r["title"], f"Meeting agenda & minutes ({r['body'] or 'Council'}, {r['meeting_date'] or ''})".strip(" ,()"),
    ) if r else None
