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
from collections.abc import Callable
from datetime import datetime, UTC
from html import escape as _html_escape
import io
import logging
import urllib.parse

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, Response

from .csv_utils import safe_csv_writer
from .civic_time import CITY_TODAY_SQL
from .db import pool
from .module_parts import PerformanceReport
from .registry import (
    get_enabled_module_ids,
    get_enabled_modules,
    is_feature_enabled,
    is_public_card_enabled,
    modules_shown,
    require_public_card_enabled,
)
from .mail import get_app_base_url
from .search_models import PerformanceOut, SearchOut, TransparencyOut
from .rows import Conn
from .site_settings.general import get_preferences_branding

router = APIRouter(prefix="/api/public", tags=["public-search"])
logger = logging.getLogger(__name__)


@router.get("/search", response_model=SearchOut, response_model_exclude_unset=True)
def global_public_search(q: str = Query("", max_length=200)):
    term = q.strip()
    if len(term) < 2:
        return {"query": term, "results": []}
    results: list[dict] = []
    with pool.connection() as conn:
        for module in get_enabled_modules():
            if module.search and is_public_card_enabled(module.id):
                results += module.search(conn, f"%{term}%")
    return {"query": term, "results": results[:40]}


@router.get("/transparency", dependencies=[Depends(require_public_card_enabled("transparency"))], response_model=TransparencyOut, response_model_exclude_unset=True)
def public_transparency_snapshot():
    """Return anonymized YTD & active civic metrics across enabled public modules (no PII)."""
    metrics: list[dict] = []
    with pool.connection() as conn:
        for module in get_enabled_modules():
            if module.public_figures:
                metrics += _measure(conn, module.public_figures) or []
    return {"metrics": metrics}


def _measure[T](conn: Conn, read: Callable[[Conn], T]) -> T | None:
    """The figures, or None if they could not be read: one module's trouble does not empty the page."""
    try:
        with conn.transaction():
            return read(conn)
    except Exception:
        logger.debug("Optional search/metrics query skipped", exc_info=True)
        return None


def _performance_reports() -> list[PerformanceReport]:
    return [m.performance for m in modules_shown() if m.performance]


def _build_performance_metrics() -> dict:
    enabled = set(get_enabled_module_ids())
    summary: dict = {}
    tables: dict[str, list[dict]] = {}
    with pool.connection() as conn:
        for module in modules_shown():
            if report := module.performance:
                measured = _measure(conn, report.measure) if module.id in enabled else None
                tables[report.key], summary[report.summary_key] = measured or ([], report.no_summary)
    return {"generated_at": datetime.now(UTC).isoformat(), "summary": summary, **tables}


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
    for report in _performance_reports():
        for r in data[report.key]:
            w.writerow([report.csv_label, *("" if value is None else value for value in report.csv_row(r))])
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
