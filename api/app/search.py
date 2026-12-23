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
from .db import pool
from .module_parts import PerformanceReport
from .registry import (
    get_enabled_module_ids,
    get_enabled_modules,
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
def public_share_card(request: Request, path: str = Query("/", max_length=512)):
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
            read = next((m.link_previews[section] for m in get_enabled_modules() if section in m.link_previews), None)
            preview = read(conn, item_key) if read and item_key and is_public_card_enabled(section) else None
            if preview:
                title = f"{preview.title} — {city_title}"
                description = preview.description[:220] or description
                image_path = preview.image_path or image_path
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
