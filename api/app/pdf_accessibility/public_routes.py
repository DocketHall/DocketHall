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

"""The web versions that residents may open."""
from __future__ import annotations

import html
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse

from ..values.civic_time import city_timezone
from ..db import pool
from ..registry import find_stored_pdf_kind
from . import exemptions
from .companions import NO_WEB_VERSION, can_be_web_only
from .exemptions import is_public_document as _is_parent_publicly_visible
from .models import PublicCompanionOut, PublicCompanionsOut
from .remediation_requests import request_link
from .request_emails import is_reachable
from .status import contact_line, get_accessibility_contact
from .stored_files import stored_pdf_kind
from .stored_source import validate_source_type
from .web_page import _PUBLIC_PAGE_HEADERS, _plain_public_page, _render_companion_html_page

router = APIRouter(prefix="/api/pdf", tags=["pdf"])


@router.get("/public/companions", response_model=PublicCompanionsOut, response_model_exclude_unset=True)
def list_public_companions(
    response: Response,
    source_type: str = Query("", max_length=200),
):
    """The web versions residents may open, those being updated, and the files found only in the archive, for public pages."""
    requested_types: list[str] = []
    if source_type.strip():
        for raw in source_type.split(","):
            st = raw.strip().lower()
            if not st:
                continue
            if not find_stored_pdf_kind(st):
                raise HTTPException(status_code=400, detail="Unsupported PDF source type")
            if st not in requested_types:
                requested_types.append(st)

    with pool.connection() as conn:
        if requested_types:
            rows = conn.execute(
                "SELECT source_type, source_id, title, status, publication "
                "FROM accessible_html_companions "
                "WHERE (status = 'approved' OR (status = 'stale' AND published_at IS NOT NULL)) AND source_type = ANY(%s) "
                "ORDER BY source_type, source_id",
                (requested_types,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT source_type, source_id, title, status, publication "
                "FROM accessible_html_companions "
                "WHERE status = 'approved' OR (status = 'stale' AND published_at IS NOT NULL) "
                "ORDER BY source_type, source_id"
            ).fetchall()
        archived = [
            {"source_type": r["source_type"], "source_id": int(r["source_id"]),
             "url": exemptions.entry_url(r["source_type"], int(r["source_id"]))}
            for r in conn.execute(
                "SELECT source_type, source_id FROM pdf_triage_status "
                "WHERE triage_status = 'archived_exempt' AND exemption_type = 'archived_web' "
                "AND (%(all)s OR source_type = ANY(%(types)s)) ORDER BY source_type, source_id",
                {"all": not requested_types, "types": requested_types},
            ).fetchall()
            if _is_parent_publicly_visible(conn, r["source_type"], int(r["source_id"]))
        ]
        only_in_archive = {(a["source_type"], a["source_id"]) for a in archived}
        visible_items: list[dict[str, Any]] = []
        updating: list[dict[str, Any]] = []
        for r in rows:
            st, sid, title = r["source_type"], r["source_id"], r["title"]
            status, publication = r["status"], r["publication"]
            if (st, int(sid)) not in only_in_archive and _is_parent_publicly_visible(conn, st, int(sid)):
                item = {
                    "source_type": st,
                    "source_id": int(sid),
                    "title": title or "",
                    "url": f"/api/pdf/public/companions/{st}/{int(sid)}",
                }
                if status == "approved":
                    visible_items.append({**item, "web_only": publication == "web_only" and can_be_web_only(st)})
                else:
                    updating.append({**item, "message": "Accessible version being updated"})
    response.headers["Cache-Control"] = "public, max-age=30"
    response.headers["Vary"] = "Host"
    return {"items": visible_items, "updating": updating, "archived": archived}


@router.get("/public/companions/{source_type}/{source_id}", response_model=PublicCompanionOut, response_model_exclude_unset=True)
def get_public_companion(
    source_type: str,
    source_id: int,
    request: Request,
    output_format: str = Query("", alias="format", max_length=16),
):
    """An approved web version (HTML for browsers, JSON for API clients)."""
    st = validate_source_type(source_type)
    with pool.connection() as conn:
        if not _is_parent_publicly_visible(conn, st, source_id):
            raise HTTPException(status_code=404, detail=NO_WEB_VERSION)
        row = conn.execute(
            "SELECT title, language, html_content, source_page_count, used_ocr, reviewed_at, published_at, "
            "status, publication "
            "FROM accessible_html_companions "
            "WHERE source_type = %s AND source_id = %s "
            "AND (status = 'approved' OR (status = 'stale' AND published_at IS NOT NULL))",
            (st, source_id),
        ).fetchone()
        triage_row = conn.execute(
            "SELECT triage_status, exemption_type FROM pdf_triage_status WHERE source_type = %s AND source_id = %s",
            (st, source_id),
        ).fetchone()
        contact = get_accessibility_contact(conn)
        tz = city_timezone(conn)
        document_url = stored_pdf_kind(st).public_url(conn, source_id)
    if not row:
        raise HTTPException(status_code=404, detail=NO_WEB_VERSION)
    accept = (request.headers.get("accept") or "").lower()
    want_html = output_format.lower() == "html" or (output_format.lower() != "json" and "text/html" in accept)
    if row["status"] != "approved":
        if not want_html:
            raise HTTPException(status_code=404, detail="Accessible version being updated")
        ask = html.escape(request_link(row["title"], document_url, st, source_id), quote=True)
        now = f'<a href="{ask}">request an accessible version</a>'
        if is_reachable(contact):
            now += f", or contact {html.escape(contact_line(contact))}"
        return _plain_public_page(
            "Accessible version being updated",
            f"<p>The document changed, so its accessible version is being checked again.</p><p>If you need it now, {now}.</p>",
            language=row["language"],
        )
    is_archived_exempt = bool(
        triage_row and triage_row["triage_status"] == "archived_exempt" and triage_row["exemption_type"] == "archived_web"
    )
    payload = {
        "source_type": st,
        "source_id": source_id,
        "title": row["title"],
        "language": row["language"],
        "html_content": row["html_content"],
        "source_page_count": row["source_page_count"],
        "used_ocr": bool(row["used_ocr"]),
        "reviewed_at": row["reviewed_at"].isoformat() if row["reviewed_at"] else None,
        "published_at": row["published_at"].isoformat() if row["published_at"] else None,
        "publication": row["publication"],
        "is_archived_exempt": is_archived_exempt,
        "archived_label": "Archived reference document" if is_archived_exempt else "",
    }
    if want_html:
        reviewed_date = row["reviewed_at"].astimezone(tz).date().isoformat() if row["reviewed_at"] else None
        page = _render_companion_html_page({**payload, "reviewed_date": reviewed_date})
        return HTMLResponse(content=page, headers=_PUBLIC_PAGE_HEADERS)
    return payload
