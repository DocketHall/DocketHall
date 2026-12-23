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

"""Global Public Portal search and performance transparency across all enabled modules."""
from datetime import date, datetime, UTC
from html import escape as _html_escape
import io
import logging
import re
import urllib.parse

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, Response

from .csv_utils import safe_csv_writer
from .civic_time import CITY_TIMEZONE_SQL, CITY_TODAY_SQL, city_today
from .db import pool
from .feature_gate import off_notice_categories
from .registry import (
    get_enabled_module_ids,
    get_enabled_modules,
    is_feature_enabled,
    is_public_card_enabled,
    require_public_card_enabled,
)
from .complaints.schema import load_complaint_settings
from .mail import get_app_base_url
from .search_models import PerformanceOut, SearchOut, TransparencyOut
from .rows import Conn, returned_row
from .site_settings.general import get_preferences_branding

router = APIRouter(prefix="/api/public", tags=["public-search"])
logger = logging.getLogger(__name__)


# City Code sections the public may see: published, in a published chapter, with every parent published.
_VISIBLE_SECTIONS_CTE = (
    "WITH RECURSIVE vis AS ("
    "  SELECT s.id, s.section_number, s.title, s.body, s.sort_order, ARRAY[s.id] AS path "
    "  FROM code_sections s "
    "  JOIN code_chapters c ON c.id = s.chapter_id "
    "  WHERE s.is_published = TRUE AND c.is_published = TRUE AND s.parent_id IS NULL "
    "  UNION ALL "
    "  SELECT cs.id, cs.section_number, cs.title, cs.body, cs.sort_order, vis.path || cs.id "
    "  FROM code_sections cs "
    "  JOIN vis ON cs.parent_id = vis.id "
    "  WHERE cs.is_published = TRUE AND NOT (cs.id = ANY(vis.path))"
    ") "
)


def _search_pages(conn: Conn, like: str) -> list[dict]:
    """City pages and quick links."""
    results: list[dict] = []
    for r in conn.execute(
        "SELECT title, summary, category FROM city_pages "
        "WHERE is_public = TRUE AND (title ILIKE %s OR summary ILIKE %s OR body ILIKE %s) "
        "ORDER BY sort_order ASC, title ASC LIMIT 6",
        (like, like, like),
    ).fetchall():
        results.append({
            "module_id": "pages",
            "module_label": "City Info",
            "title": r["title"],
            "subtitle": r["summary"] or r["category"] or "",
            "tab": "pages",
        })
    for r in conn.execute(
        "SELECT label, description, url FROM city_quick_links "
        "WHERE is_public = TRUE AND (label ILIKE %s OR description ILIKE %s) "
        "ORDER BY sort_order ASC LIMIT 4",
        (like, like),
    ).fetchall():
        results.append({
            "module_id": "pages",
            "module_label": "Quick Link",
            "title": r["label"],
            "subtitle": r["description"] or r["url"],
            "tab": "pages",
            "href": r["url"],
        })
    return results


def _search_notices(conn: Conn, like: str) -> list[dict]:
    """Published notices and news."""
    results: list[dict] = []
    for r in conn.execute(
        "SELECT title, summary, category FROM city_notices "
        f"WHERE is_published = TRUE AND publish_at <= now() AND (expires_at IS NULL OR expires_at >= {CITY_TODAY_SQL}) "
        "AND (title ILIKE %s OR summary ILIKE %s OR body ILIKE %s) AND NOT (category = ANY(%s)) "
        "ORDER BY is_pinned DESC, publish_at DESC LIMIT 6",
        (like, like, like, off_notice_categories()),
    ).fetchall():
        results.append({
            "module_id": "notices",
            "module_label": "Notice / News",
            "title": r["title"],
            "subtitle": r["summary"] or r["category"].replace("_", " ").title(),
            "tab": "notices",
        })
    return results


def _search_blog(conn: Conn, like: str) -> list[dict]:
    """Published posts in public categories."""
    results: list[dict] = []
    for r in conn.execute(
        "SELECT p.title, p.lead_in, c.name, p.slug FROM blog_posts p "
        "JOIN blog_categories c ON c.id = p.category_id "
        "WHERE c.is_public = TRUE AND p.is_published = TRUE "
        f"AND p.publish_at <= now() AND (p.expires_at IS NULL OR p.expires_at >= {CITY_TODAY_SQL}) "
        "AND (p.title ILIKE %s OR p.lead_in ILIKE %s OR p.body ILIKE %s OR p.tags::text ILIKE %s) "
        "ORDER BY p.is_featured DESC, p.publish_at DESC LIMIT 6",
        (like, like, like, like),
    ).fetchall():
        results.append({
            "module_id": "blog",
            "module_label": "Blog Post",
            "title": r["title"],
            "subtitle": r["lead_in"] or r["name"],
            "tab": "blog",
            "slug": r["slug"],
        })
    return results


def _search_forms(conn: Conn, like: str) -> list[dict]:
    """Open public forms and polls."""
    results: list[dict] = []
    for r in conn.execute(
        "SELECT title, description, form_kind FROM city_forms "
        f"WHERE is_public = TRUE AND (closes_at IS NULL OR closes_at >= {CITY_TODAY_SQL}) "
        "AND (title ILIKE %s OR description ILIKE %s) "
        "ORDER BY sort_order ASC LIMIT 6",
        (like, like),
    ).fetchall():
        results.append({
            "module_id": "forms",
            "module_label": "Poll" if r["form_kind"] == "poll" else "Form",
            "title": r["title"],
            "subtitle": r["description"] or "",
            "tab": "forms",
        })
    return results


def _search_directory(conn: Conn, like: str) -> list[dict]:
    """Contacts, FAQs, community resources and board seats."""
    results: list[dict] = []
    for r in conn.execute(
        "SELECT name, title_role, department FROM city_directory_entries "
        "WHERE is_public = TRUE AND (name ILIKE %s OR title_role ILIKE %s OR department ILIKE %s) "
        "ORDER BY is_elected DESC, sort_order ASC LIMIT 5",
        (like, like, like),
    ).fetchall():
        results.append({
            "module_id": "directory",
            "module_label": "Directory",
            "title": r["name"],
            "subtitle": " · ".join(x for x in (r["title_role"], r["department"]) if x),
            "tab": "directory",
        })
    for r in conn.execute(
        "SELECT question, category FROM city_faqs "
        "WHERE is_public = TRUE AND (question ILIKE %s OR answer ILIKE %s) "
        "ORDER BY sort_order ASC LIMIT 5",
        (like, like),
    ).fetchall():
        results.append({
            "module_id": "directory",
            "module_label": "FAQ",
            "title": r["question"],
            "subtitle": r["category"],
            "tab": "directory",
        })
    if is_feature_enabled("communications", "resources"):
        for r in conn.execute(
            "SELECT name, category, address FROM city_community_resources "
            "WHERE is_public = TRUE AND (name ILIKE %s OR category ILIKE %s OR description ILIKE %s OR address ILIKE %s) "
            "ORDER BY is_featured DESC, sort_order ASC, name ASC LIMIT 5",
            (like, like, like, like),
        ).fetchall():
            results.append({
                "module_id": "directory",
                "module_label": "Community Resource",
                "title": r["name"],
                "subtitle": " · ".join(x for x in (r["category"], r["address"]) if x),
                "tab": "directory",
            })
    for r in conn.execute(
        "SELECT board_name, seat_name, member_name, is_vacant FROM city_board_members "
        "WHERE is_public = TRUE AND (board_name ILIKE %s OR seat_name ILIKE %s OR member_name ILIKE %s) "
        "ORDER BY board_name ASC, sort_order ASC LIMIT 5",
        (like, like, like),
    ).fetchall():
        results.append({
            "module_id": "directory",
            "module_label": "Board / Commission",
            "title": f"{r['board_name']}{f' — {r["seat_name"]}' if r['seat_name'] else ''}",
            "subtitle": "Vacant Seat (Open)" if r["is_vacant"] else (r["member_name"] or "Appointed Seat"),
            "tab": "directory",
        })
    return results


def _search_agendas(conn: Conn, like: str, term: str) -> list[dict]:
    """Finalized agendas, their items, packets and approved minutes."""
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
        })
    return results


def _search_codification(conn: Conn, like: str) -> list[dict]:
    """Published code sections."""
    results: list[dict] = []
    for r in conn.execute(
        f"{_VISIBLE_SECTIONS_CTE}"
        "SELECT section_number, title FROM vis "
        "WHERE (section_number ILIKE %s OR title ILIKE %s OR body ILIKE %s) "
        "ORDER BY sort_order ASC, section_number ASC LIMIT 6",
        (like, like, like),
    ).fetchall():
        results.append({
            "module_id": "codification",
            "module_label": "City Code",
            "title": f"§ {r['section_number']} — {r['title']}",
            "subtitle": "Municipal Code Section",
            "tab": "codification",
            "slug": str(r["section_number"]),
        })
    return results


def _search_records(conn: Conn, like: str) -> list[dict]:
    """Public records that have not expired."""
    results: list[dict] = []
    today = city_today(conn)
    added = 0
    for r in conn.execute(
        "SELECT title, category, doc_number, expiration_date, auto_unpublish_on_expire "
        "FROM repository_documents WHERE is_public = TRUE "
        "AND (title ILIKE %s OR tags ILIKE %s OR doc_number ILIKE %s) "
        "ORDER BY id DESC LIMIT 12",
        (like, like, like),
    ).fetchall():
        if r["auto_unpublish_on_expire"] and r["expiration_date"]:
            try:
                if date.fromisoformat(r["expiration_date"]) < today:
                    continue
            except ValueError:
                logger.debug("Optional search/metrics query skipped", exc_info=True)
                continue
        results.append({
            "module_id": "records",
            "module_label": "Public Record",
            "title": r["title"],
            "subtitle": " · ".join(x for x in (r["category"], r["doc_number"]) if x),
            "tab": "records",
        })
        added += 1
        if added >= 6:
            break
    return results


def _search_calendar(conn: Conn, like: str) -> list[dict]:
    """Public calendar events."""
    results: list[dict] = []
    for r in conn.execute(
        "SELECT title, event_date, location FROM calendar_events "
        "WHERE is_public = TRUE AND (title ILIKE %s OR description ILIKE %s OR location ILIKE %s) "
        "ORDER BY event_date DESC LIMIT 5",
        (like, like, like),
    ).fetchall():
        results.append({
            "module_id": "calendar",
            "module_label": "Calendar",
            "title": r["title"],
            "subtitle": " · ".join(x for x in (r["event_date"].isoformat() if r["event_date"] else "", r["location"]) if x),
            "tab": "calendar",
        })
    return results


def _search_permits(conn: Conn, like: str) -> list[dict]:
    """Permit types and uses open for application."""
    results: list[dict] = []
    for r in conn.execute(
        "SELECT t.name AS type_name, u.name AS use_name, u.fee_amount FROM permit_uses u "
        "JOIN permit_types t ON t.id = u.permit_type_id "
        "WHERE t.is_active = TRUE AND u.is_active = TRUE AND (t.name ILIKE %s OR u.name ILIKE %s) "
        "ORDER BY t.sort_order ASC, u.sort_order ASC LIMIT 6",
        (like, like),
    ).fetchall():
        results.append({
            "module_id": "permits",
            "module_label": "Permit",
            "title": f"{r['type_name']} — {r['use_name']}",
            "subtitle": f"Fee: {r['fee_amount']}" if r["fee_amount"] else "Apply online",
            "tab": "permits",
        })
    return results


def _search_communications(conn: Conn, like: str) -> list[dict]:
    """Each public section of the communications module that is showing."""
    results: list[dict] = []
    if is_public_card_enabled("pages"):
        results += _search_pages(conn, like)
    if is_public_card_enabled("notices"):
        results += _search_notices(conn, like)
    if is_public_card_enabled("blog") and is_feature_enabled("communications", "blog"):
        results += _search_blog(conn, like)
    if is_public_card_enabled("forms"):
        results += _search_forms(conn, like)
    if is_public_card_enabled("directory"):
        results += _search_directory(conn, like)
    return results


def _shows(enabled: set[str], module: str) -> bool:
    return module in enabled and is_public_card_enabled(module)


@router.get("/search", response_model=SearchOut, response_model_exclude_unset=True)
def global_public_search(q: str = Query("", max_length=200)):
    term = q.strip()
    if len(term) < 2:
        return {"query": term, "results": []}
    like = f"%{term}%"
    enabled = set(get_enabled_module_ids())
    results: list[dict] = []

    with pool.connection() as conn:
        if "communications" in enabled:
            results += _search_communications(conn, like)
        if _shows(enabled, "agendas"):
            results += _search_agendas(conn, like, term)
        if _shows(enabled, "codification"):
            results += _search_codification(conn, like)
        if _shows(enabled, "records"):
            results += _search_records(conn, like)
        if _shows(enabled, "calendar"):
            results += _search_calendar(conn, like)
        if _shows(enabled, "permits"):
            results += _search_permits(conn, like)
        for module in get_enabled_modules():
            if module.search and is_public_card_enabled(module.id):
                results += module.search(conn, like)

    return {"query": term, "results": results[:40]}


@router.get("/transparency", dependencies=[Depends(require_public_card_enabled("transparency"))], response_model=TransparencyOut, response_model_exclude_unset=True)
def public_transparency_snapshot():  # noqa: C901
    """Return anonymized YTD & active civic metrics across enabled public modules (no PII)."""
    enabled = set(get_enabled_module_ids())
    metrics: list[dict] = []
    with pool.connection() as conn:
        if "permits" in enabled:
            try:
                with conn.transaction():
                    p_sub = returned_row(conn.execute(
                        f"SELECT COUNT(*) FROM permits WHERE EXTRACT(YEAR FROM created_at AT TIME ZONE {CITY_TIMEZONE_SQL}) = EXTRACT(YEAR FROM {CITY_TODAY_SQL})"
                    ))[0]
                    p_iss = returned_row(conn.execute(
                        "SELECT COUNT(*) FROM permits WHERE status IN ('issued','closed') "
                        f"AND EXTRACT(YEAR FROM COALESCE(issued_at, created_at) AT TIME ZONE {CITY_TIMEZONE_SQL}) = EXTRACT(YEAR FROM {CITY_TODAY_SQL})"
                    ))[0]
                    metrics.append({"label": "Permits Issued (YTD)", "value": int(p_iss), "tab": "permits"})
                    metrics.append({"label": "Permit Applications (YTD)", "value": int(p_sub), "tab": "permits"})
            except Exception:
                logger.debug("Optional search/metrics query skipped", exc_info=True)
        if "agendas" in enabled:
            try:
                with conn.transaction():
                    ag = returned_row(conn.execute(
                        "SELECT COUNT(*) FROM agendas "
                        "WHERE (finalized_at IS NOT NULL OR LOWER(status) LIKE 'finalized%') "
                        f"AND meeting_date >= {CITY_TODAY_SQL}"
                    ))[0]
                    metrics.append({"label": "Upcoming Finalized Meetings", "value": int(ag), "tab": "agendas"})
            except Exception:
                logger.debug("Optional search/metrics query skipped", exc_info=True)
        if "complaints" in enabled:
            try:
                with conn.transaction():
                    ce = returned_row(conn.execute(
                        "SELECT COUNT(*) FROM complaints WHERE status IN ('resolved','dismissed') "
                        f"AND EXTRACT(YEAR FROM COALESCE(resolved_at, updated_at) AT TIME ZONE {CITY_TIMEZONE_SQL}) = EXTRACT(YEAR FROM {CITY_TODAY_SQL})"
                    ))[0]
                    metrics.append({"label": "Code Cases Resolved (YTD)", "value": int(ce), "tab": "complaints"})
            except Exception:
                logger.debug("Optional search/metrics query skipped", exc_info=True)
        if "communications" in enabled:
            try:
                with conn.transaction():
                    nt = returned_row(conn.execute(
                        "SELECT COUNT(*) FROM city_notices WHERE is_published = TRUE AND publish_at <= now() AND category IN ('bid','bid_rfp','job') "
                        f"AND (expires_at IS NULL OR expires_at >= {CITY_TODAY_SQL})"
                    ))[0]
                    metrics.append({"label": "Open RFPs / Bids & Jobs", "value": int(nt), "tab": "notices"})
            except Exception:
                logger.debug("Optional search/metrics query skipped", exc_info=True)
        if "records" in enabled:
            try:
                with conn.transaction():
                    rc = returned_row(conn.execute(
                        "SELECT COUNT(*) FROM repository_documents "
                        f"WHERE is_public = TRUE AND NOT (auto_unpublish_on_expire = TRUE AND expiration_date <> '' AND expiration_date < {CITY_TODAY_SQL}::text)"
                    ))[0]
                    metrics.append({"label": "Published Public Records", "value": int(rc), "tab": "records"})
            except Exception:
                logger.debug("Optional search/metrics query skipped", exc_info=True)
    return {"metrics": metrics}


_OTHER_GROUP = "Other"
_SECTION_NUMBER_RE = re.compile(r"[0-9A-Za-z]{1,12}(?:[.\-:][0-9A-Za-z]{1,12}){1,6}")


def _group_key(text: str) -> str:
    return " ".join((text or "").split()).casefold()


def _known_departments(conn: Conn) -> dict[str, str]:
    """Department names the city itself publishes, keyed for case-insensitive matching."""
    names = ["City Clerk"]
    if returned_row(conn.execute("SELECT to_regclass('city_directory_entries')"))[0]:
        names += [
            r[0].strip()
            for r in conn.execute(
                "SELECT DISTINCT department FROM city_directory_entries WHERE is_public = TRUE AND TRIM(department) <> ''"
            ).fetchall()
        ]
    known: dict[str, str] = {}
    for name in names:
        known.setdefault(_group_key(name), name)
    return known


def _department_groups(conn: Conn) -> tuple[list[str], list[str]]:
    """Map each department typed on a records request to a name that is safe to publish."""
    known = _known_departments(conn)
    typed = [
        r[0] for r in conn.execute(
            "SELECT DISTINCT TRIM(department) FROM public_records_requests WHERE TRIM(department) <> ''"
        ).fetchall()
    ]
    return typed, [known.get(_group_key(t), _OTHER_GROUP) for t in typed]


def _code_section_groups(conn: Conn) -> tuple[list[str], list[str]]:
    """Map each code section typed on a complaint to a listed complaint type or a published section."""

    known = {_group_key(p): p for p in load_complaint_settings(conn)["ordinance_presets"]}
    sections: dict[str, str] = {}
    if returned_row(conn.execute("SELECT to_regclass('code_sections')"))[0]:
        for db_row in conn.execute(
            f"{_VISIBLE_SECTIONS_CTE}"
            "SELECT section_number, title FROM vis WHERE TRIM(section_number) <> '' ORDER BY sort_order, id"
        ).fetchall():
            number, title = db_row["section_number"], db_row["title"]
            sections.setdefault(_group_key(number), f"§ {number.strip()} — {title.strip()}")
    typed = [
        r[0] for r in conn.execute(
            "SELECT DISTINCT TRIM(ordinance_section) FROM complaints WHERE TRIM(ordinance_section) <> ''"
        ).fetchall()
    ]
    labels = []
    for text in typed:
        label = known.get(_group_key(text)) or sections.get(_group_key(text))
        if not label:
            # Show the published title, never the rest of what was typed.
            label = next(
                (sections[_group_key(n)] for n in _SECTION_NUMBER_RE.findall(text) if _group_key(n) in sections),
                _OTHER_GROUP,
            )
        labels.append(label)
    return typed, labels


def _build_performance_metrics() -> dict:  # noqa: C901
    enabled = set(get_enabled_module_ids())
    complaints_by_cat: list[dict] = []
    permits_by_type: list[dict] = []
    foia_by_dept: list[dict] = []
    foia_summary: dict[str, float | None] = {
        "total_requests": 0,
        "fulfilled_count": 0,
        "on_time_count": 0,
        "compliance_rate_pct": None,
        "avg_fulfillment_days": None,
    }
    overall_311_avg = None
    overall_permit_avg = None

    with pool.connection() as conn:
        if "complaints" in enabled:
            try:
                with conn.transaction():
                    rows = conn.execute(
                        "SELECT CASE WHEN TRIM(ordinance_section) = '' THEN 'General 311 / Code' "
                        "            ELSE COALESCE(grp.label, 'Other') END AS cat, "
                        "       COUNT(*) AS total, "
                        "       COUNT(*) FILTER (WHERE status IN ('resolved', 'dismissed')) AS resolved, "
                        "       ROUND(AVG(EXTRACT(EPOCH FROM (COALESCE(resolved_at, updated_at) - created_at)) / 86400.0) "
                        "             FILTER (WHERE status IN ('resolved', 'dismissed'))::numeric, 1) AS avg_days "
                        "FROM complaints "
                        "LEFT JOIN unnest(%s::text[], %s::text[]) AS grp(typed, label) ON grp.typed = TRIM(ordinance_section) "
                        "GROUP BY 1 ORDER BY 2 DESC, 1 ASC",
                        _code_section_groups(conn),
                    ).fetchall()
                    for r in rows:
                        complaints_by_cat.append({
                            "category": r["cat"],
                            "total_cases": int(r["total"]),
                            "resolved_cases": int(r["resolved"]),
                            "avg_resolution_days": float(r["avg_days"]) if r["avg_days"] is not None else None,
                        })
                    ov = conn.execute(
                        "SELECT ROUND(AVG(EXTRACT(EPOCH FROM (COALESCE(resolved_at, updated_at) - created_at)) / 86400.0)::numeric, 1) "
                        "FROM complaints WHERE status IN ('resolved', 'dismissed')"
                    ).fetchone()
                    if ov and ov[0] is not None:
                        overall_311_avg = float(ov[0])
            except Exception:
                logger.debug("Optional search/metrics query skipped", exc_info=True)

        if "permits" in enabled:
            try:
                with conn.transaction():
                    rows = conn.execute(
                        "SELECT COALESCE(NULLIF(TRIM(permit_type_name), ''), 'General Permit') AS ptype, "
                        "       COUNT(*) AS total, "
                        "       COUNT(*) FILTER (WHERE status IN ('approved', 'issued', 'closed')) AS issued, "
                        "       ROUND(AVG(EXTRACT(EPOCH FROM (COALESCE(issued_at, closed_at, updated_at) - created_at)) / 86400.0) "
                        "             FILTER (WHERE status IN ('approved', 'issued', 'closed'))::numeric, 1) AS avg_days "
                        "FROM permits "
                        "GROUP BY 1 ORDER BY 2 DESC, 1 ASC"
                    ).fetchall()
                    for r in rows:
                        permits_by_type.append({
                            "permit_type": r["ptype"],
                            "total_applications": int(r["total"]),
                            "issued_count": int(r["issued"]),
                            "avg_turnaround_days": float(r["avg_days"]) if r["avg_days"] is not None else None,
                        })
                    ov = conn.execute(
                        "SELECT ROUND(AVG(EXTRACT(EPOCH FROM (COALESCE(issued_at, closed_at, updated_at) - created_at)) / 86400.0)::numeric, 1) "
                        "FROM permits WHERE status IN ('approved', 'issued', 'closed')"
                    ).fetchone()
                    if ov and ov[0] is not None:
                        overall_permit_avg = float(ov[0])
            except Exception:
                logger.debug("Optional search/metrics query skipped", exc_info=True)

        if "records" in enabled and is_feature_enabled("records", "foia_requests"):
            try:
                with conn.transaction():
                    rows = conn.execute(
                        "SELECT CASE WHEN TRIM(department) = '' THEN 'City Clerk' ELSE COALESCE(grp.label, 'Other') END AS dept, "
                        "       COUNT(*) AS total, "
                        "       COUNT(*) FILTER (WHERE status IN ('fulfilled', 'closed', 'ready')) AS fulfilled, "
                        "       COUNT(*) FILTER (WHERE status IN ('fulfilled', 'closed', 'ready') "
                        "             AND (due_date = '' OR (due_date ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' "
                        "                  AND (COALESCE(fulfilled_at, updated_at) AT TIME ZONE " + CITY_TIMEZONE_SQL + ")::date <= (CASE WHEN due_date ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' THEN due_date::date END)))) AS on_time, "
                        "       ROUND(AVG(EXTRACT(EPOCH FROM (COALESCE(fulfilled_at, updated_at) - created_at)) / 86400.0) "
                        "             FILTER (WHERE status IN ('fulfilled', 'closed', 'ready'))::numeric, 1) AS avg_days "
                        "FROM public_records_requests "
                        "LEFT JOIN unnest(%s::text[], %s::text[]) AS grp(typed, label) ON grp.typed = TRIM(department) "
                        "GROUP BY 1 ORDER BY 2 DESC, 1 ASC",
                        _department_groups(conn),
                    ).fetchall()
                    tot_req = 0
                    tot_ful = 0
                    tot_on = 0
                    for r in rows:
                        t_c, f_c, o_c = int(r["total"]), int(r["fulfilled"]), int(r["on_time"])
                        tot_req += t_c
                        tot_ful += f_c
                        tot_on += o_c
                        foia_by_dept.append({
                            "department": r["dept"],
                            "total_requests": t_c,
                            "fulfilled_count": f_c,
                            "on_time_count": o_c,
                            "compliance_rate_pct": round((o_c / f_c) * 100, 1) if f_c > 0 else None,
                            "avg_fulfillment_days": float(r["avg_days"]) if r["avg_days"] is not None else None,
                        })
                    ov_f = conn.execute(
                        "SELECT ROUND(AVG(EXTRACT(EPOCH FROM (COALESCE(fulfilled_at, updated_at) - created_at)) / 86400.0)::numeric, 1) "
                        "FROM public_records_requests WHERE status IN ('fulfilled', 'closed', 'ready')"
                    ).fetchone()
                    foia_summary = {
                        "total_requests": tot_req,
                        "fulfilled_count": tot_ful,
                        "on_time_count": tot_on,
                        "compliance_rate_pct": round((tot_on / tot_ful) * 100, 1) if tot_ful > 0 else None,
                        "avg_fulfillment_days": float(ov_f[0]) if ov_f and ov_f[0] is not None else None,
                    }
            except Exception:
                logger.debug("Optional search/metrics query skipped", exc_info=True)

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "summary": {
            "complaints_avg_resolution_days": overall_311_avg,
            "permits_avg_turnaround_days": overall_permit_avg,
            "foia": foia_summary,
        },
        "complaints_by_category": complaints_by_cat,
        "permits_by_type": permits_by_type,
        "foia_by_department": foia_by_dept,
    }


@router.get("/performance", dependencies=[Depends(require_public_card_enabled("transparency"))], response_model=PerformanceOut, response_model_exclude_unset=True)
def public_performance_dashboard(download: int = 0):
    """Return anonymized public performance metrics (311 response times, permit turnaround, FOIA compliance)."""
    data = _build_performance_metrics()
    if download:
        return Response(
            content=io.StringIO(__import__("json").dumps(data, indent=2)).getvalue(),
            media_type="application/json",
            headers={
                "Content-Disposition": 'attachment; filename="dockethall-performance-metrics.json"',
                "X-Content-Type-Options": "nosniff",
            },
        )
    return data


@router.get("/performance.csv", dependencies=[Depends(require_public_card_enabled("transparency"))])
def public_performance_csv():
    """Export public performance metrics as an open-data CSV file."""
    data = _build_performance_metrics()
    buf = io.StringIO()
    w = safe_csv_writer(buf)
    w.writerow(["Dataset", "Group / Category", "Total", "Completed / Resolved", "On-Time / Rate", "Avg Days"])
    for c in data["complaints_by_category"]:
        w.writerow([
            "311 & Code Enforcement",
            c["category"],
            c["total_cases"],
            c["resolved_cases"],
            "",
            c["avg_resolution_days"] if c["avg_resolution_days"] is not None else "",
        ])
    for p in data["permits_by_type"]:
        w.writerow([
            "Permit Turnaround",
            p["permit_type"],
            p["total_applications"],
            p["issued_count"],
            "",
            p["avg_turnaround_days"] if p["avg_turnaround_days"] is not None else "",
        ])
    for f in data["foia_by_department"]:
        rate = f"{f['compliance_rate_pct']}%" if f["compliance_rate_pct"] is not None else ""
        w.writerow([
            "FOIA Compliance",
            f["department"],
            f["total_requests"],
            f["fulfilled_count"],
            rate,
            f["avg_fulfillment_days"] if f["avg_fulfillment_days"] is not None else "",
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="dockethall-performance-metrics.csv"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/share-card", response_class=HTMLResponse)
def public_share_card(request: Request, path: str = Query("/", max_length=512)):  # noqa: C901, PLR0912, PLR0915
    """Return OpenGraph / link-preview HTML metadata for social & chat crawlers."""
    raw_clean = urllib.parse.unquote((path or "/").split("?")[0]).replace("\\", "/")
    raw_clean = "".join(c for c in raw_clean if ord(c) >= 32 and c != "\x7f")
    parts = [p for p in raw_clean.split("/") if p and p not in (".", "..")]
    clean = "/".join(parts)
    section = parts[0] if parts else "overview"
    item_key = parts[1] if len(parts) > 1 else ""

    city_title = "DocketHall"
    title = "DocketHall — Public Portal"
    description = "Self-service municipal portal for agendas, permits, city code, public records, notices, and 311 requests."
    image_path = "/api/branding/logo"

    try:
        b = get_preferences_branding() or {}
        if (b.get("city_title") or "").strip():
            city_title = b["city_title"].strip()
            title = f"{city_title} — Public Portal"
        if (b.get("home_heading") or "").strip():
            description = b["home_heading"].strip()
    except Exception:
        logger.debug("Optional search/metrics query skipped", exc_info=True)

    with pool.connection() as conn:
        try:
            if (
                section == "blog" and item_key and is_public_card_enabled("blog")
                and is_feature_enabled("communications", "blog")
            ):
                r = conn.execute(
                    "SELECT p.id, p.title, p.lead_in, (p.image_key != '') AS has_image FROM blog_posts p "
                    "JOIN blog_categories c ON c.id = p.category_id "
                    "WHERE p.slug = %s AND c.is_public = TRUE AND p.is_published = TRUE "
                    f"AND p.publish_at <= now() AND (p.expires_at IS NULL OR p.expires_at >= {CITY_TODAY_SQL}) "
                    "LIMIT 1",
                    (item_key,),
                ).fetchone()
                if r:
                    title = f"{r['title']} — {city_title}"
                    if (r["lead_in"] or "").strip():
                        description = r["lead_in"].strip()[:220]
                    if r["has_image"]:
                        image_path = f"/api/blog/public/posts/{r['id']}/image"
            elif section == "pages" and item_key and is_public_card_enabled("pages"):
                if item_key.isdigit():
                    r = conn.execute(
                        "SELECT title, summary FROM city_pages WHERE id = %s AND is_public = TRUE LIMIT 1",
                        (int(item_key),),
                    ).fetchone()
                else:
                    r = conn.execute(
                        "SELECT title, summary FROM city_pages WHERE slug = %s AND is_public = TRUE LIMIT 1",
                        (item_key,),
                    ).fetchone()
                if r:
                    title = f"{r['title']} — {city_title}"
                    if (r["summary"] or "").strip():
                        description = r["summary"].strip()[:220]
            elif section == "notices" and item_key.isdigit() and is_public_card_enabled("notices"):
                r = conn.execute(
                    "SELECT title, summary FROM city_notices "
                    "WHERE id = %s AND is_published = TRUE AND publish_at <= now() "
                    f"AND (expires_at IS NULL OR expires_at >= {CITY_TODAY_SQL}) LIMIT 1",
                    (int(item_key),),
                ).fetchone()
                if r:
                    title = f"{r['title']} — {city_title}"
                    if (r["summary"] or "").strip():
                        description = r["summary"].strip()[:220]
            elif section == "forms" and item_key.isdigit() and is_public_card_enabled("forms"):
                r = conn.execute(
                    "SELECT title, description FROM city_forms "
                    "WHERE id = %s AND is_public = TRUE "
                    f"AND (closes_at IS NULL OR closes_at >= {CITY_TODAY_SQL}) LIMIT 1",
                    (int(item_key),),
                ).fetchone()
                if r:
                    title = f"{r['title']} — {city_title}"
                    if (r["description"] or "").strip():
                        description = r["description"].strip()[:220]
            elif section == "agendas" and item_key.isdigit() and is_public_card_enabled("agendas"):
                r = conn.execute(
                    "SELECT title, body, meeting_date FROM agendas "
                    "WHERE id = %s AND (finalized_at IS NOT NULL OR LOWER(status) LIKE 'finalized%%') LIMIT 1",
                    (int(item_key),),
                ).fetchone()
                if r:
                    title = f"{r['title']} — {city_title}"
                    description = f"Meeting agenda & minutes ({r['body'] or 'Council'}, {r['meeting_date'] or ''})".strip(" ,()")
        except Exception:
            logger.debug("Optional search/metrics query skipped", exc_info=True)

    base = get_app_base_url(request, require_configured=True).rstrip("/")
    canonical = f"{base}/{clean}" if clean else (f"{base}/" if base else "/")
    og_image = f"{base}{image_path}" if base else image_path
    t_esc = _html_escape(title)
    d_esc = _html_escape(description)
    u_esc = _html_escape(canonical)
    i_esc = _html_escape(og_image)

    html = (
        "<!doctype html><html lang=\"en\"><head>"
        "<meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        f"<title>{t_esc}</title>"
        f"<meta name=\"description\" content=\"{d_esc}\">"
        f"<link rel=\"canonical\" href=\"{u_esc}\">"
        "<meta property=\"og:type\" content=\"article\">"
        f"<meta property=\"og:title\" content=\"{t_esc}\">"
        f"<meta property=\"og:description\" content=\"{d_esc}\">"
        f"<meta property=\"og:url\" content=\"{u_esc}\">"
        f"<meta property=\"og:image\" content=\"{i_esc}\">"
        "<meta name=\"twitter:card\" content=\"summary_large_image\">"
        f"<meta name=\"twitter:title\" content=\"{t_esc}\">"
        f"<meta name=\"twitter:description\" content=\"{d_esc}\">"
        f"</head><body><main><h1>{t_esc}</h1><p>{d_esc}</p><p><a href=\"{u_esc}\">Open in DocketHall</a></p></main></body></html>"
    )
    return HTMLResponse(
        content=html,
        headers={
            "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "public, max-age=60",
            "Vary": "Host",
        },
    )
