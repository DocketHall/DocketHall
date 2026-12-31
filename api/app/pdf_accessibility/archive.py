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

"""The public document archive: exempt files, under one heading for each kind of exemption."""
import html
import os
import re
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse

from ..values.dates import in_words, long_date
from ..db import pool
from ..answers.paging import PAGE_SIZE, Limit, Offset, cut_page
from ..db.rows import Conn
from ..storage import StoredFileResponse, open_stored_file, safe_inline_media_type
from .companions import web_only_url
from .exemptions import archive_entry, file_url, is_public_document
from .models import ArchiveOut
from .request_emails import is_reachable
from .remediation_requests import request_link
from .stored_files import resolve_single_target, stored_pdf_kind
from .stored_source import validate_source_type
from .web_page import _plain_public_page
from .status import compliance_date, contact_line, get_accessibility_contact

router = APIRouter(prefix="/api/pdf", tags=["pdf"])

_UNUSABLE = "It may not work with assistive technology."
_SECTIONS = (
    ("archived_web", "Archived documents", "Archived document"),
    ("preexisting_document", "Older documents posted before the compliance date", "Older document"),
)


def _intro(kind: str, limit_date: str) -> str:
    if kind == "archived_web":
        return (
            f"These documents, or the paper they were copied from, date from before {limit_date}. City staff have "
            "confirmed that the city keeps them only for reference, research or recordkeeping, and that they have "
            "not been changed since they were archived. You can open them only from this page, and other pages of "
            "this site link here."
        )
    return (
        f"These files were posted on this site before {limit_date}, the city's deadline under the federal web "
        "accessibility rule. City staff have confirmed that nobody currently uses them to apply, gain access, pay, "
        "comment, follow a rule or take part. Staff have also confirmed that the files are not instructions or a "
        "guide for doing any of these. The files also stay in their usual places on this site."
    )


def _entry(conn: Conn, source_type: str, source_id: int, kind: str, made: str) -> dict[str, Any] | None:
    """One line of the archive, or None while the public cannot open the file."""
    if not is_public_document(conn, source_type, source_id):
        return None
    try:
        title = resolve_single_target(conn, source_type, source_id)["default_title"]
    except HTTPException:
        return None
    page = web_only_url(conn, source_type, source_id)
    usual = page or stored_pdf_kind(source_type).public_url(conn, source_id)
    label = next(label for key, _, label in _SECTIONS if key == kind)
    return {
        "source_type": source_type,
        "source_id": source_id,
        "title": title,
        "document_date": made,
        "exemption_type": kind,
        "label": f"{label}. {_UNUSABLE}",
        # An archived file is opened from here. A preexisting one has not moved.
        "url": page or (file_url(source_type, source_id) if kind == "archived_web" else usual),
        "request_url": usual,
    }


def _entries(conn: Conn, only: tuple[str, int] | None) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT source_type, source_id, exemption_type, document_date FROM pdf_triage_status "
        "WHERE triage_status = 'archived_exempt' AND exemption_type <> '' "
        "ORDER BY exemption_type, document_date DESC NULLS LAST, source_type, source_id"
    ).fetchall()
    found = (
        _entry(conn, r["source_type"], int(r["source_id"]), r["exemption_type"],
               r["document_date"].isoformat() if r["document_date"] else "")
        for r in rows
        if only is None or (r["source_type"], int(r["source_id"])) == only
    )
    return [item for item in found if item]


def _line(item: dict[str, Any]) -> str:
    title = html.escape(item["title"])
    ask = request_link(item["title"], item["request_url"], item["source_type"], item["source_id"])
    dated = f' ({html.escape(in_words(item["document_date"]))})' if item["document_date"] else ""
    return (
        f'<li><a href="{html.escape(item["url"], quote=True)}">{title}</a>{dated}. {_UNUSABLE} '
        f'<a href="{html.escape(ask, quote=True)}">Request an accessible version of {title}</a></li>'
    )


def _sections(shown: list[dict[str, Any]], everything: list[dict[str, Any]], limit_date: str, one: bool) -> str:
    out = ""
    for kind, heading, _ in _SECTIONS:
        lines = "".join(_line(i) for i in shown if i["exemption_type"] == kind)
        if one and not lines:
            continue
        if not lines:
            elsewhere = any(i["exemption_type"] == kind for i in everything)
            lines_html = "<p>The documents in this section are listed on another page.</p>" if elsewhere else "<p>No documents are listed in this section.</p>"
        else:
            lines_html = f"<ul>{lines}</ul>"
        out += f"<h2>{heading}</h2><p>{html.escape(_intro(kind, limit_date))}</p>{lines_html}"
    return out


def _wanted(document: str) -> tuple[str, int] | None:
    match = re.fullmatch(r"([a-z_]+):(\d{1,18})", document)
    if document and not match:
        raise HTTPException(status_code=404, detail="This document is not in the archive")
    return (match[1], int(match[2])) if match else None


@router.get("/public/archive", response_model=ArchiveOut, response_model_exclude_unset=True)
def public_document_archive(
    request: Request, response: Response, output_format: str = Query("", alias="format", max_length=16),
    document: str = Query("", max_length=64), limit: Limit = PAGE_SIZE, offset: Offset = 0,
):
    """Exempt documents, listed in one place. ``document`` shows the entry of one, as ``record:12``."""
    only = _wanted(document)
    with pool.connection() as conn:
        contact = get_accessibility_contact(conn)
        limit_date = long_date(compliance_date(conn))
        everything = _entries(conn, only)
    # Paged after the visibility check, so every page but the last is full.
    items = cut_page(response, everything[offset:offset + limit + 1], limit, offset)
    accept = (request.headers.get("accept") or "").lower()
    if output_format.lower() != "html" and (output_format.lower() == "json" or "text/html" not in accept):
        return {"items": items, "contact": contact}
    how_to_ask = "use the request link beside it"
    if is_reachable(contact):
        how_to_ask += f", or contact {html.escape(contact_line(contact))}"
    listing = _sections(items, everything, limit_date, only is not None) if everything or not only else (
        "<p>This document is not in the archive.</p>"
    )
    if response.headers["X-Has-More"] == "true":
        listing += f'<p><a href="?format=html&amp;offset={offset + limit}&amp;limit={limit}">Next page of the archive</a></p>'
    if only:
        listing += '<p><a href="?format=html">All documents in the archive</a></p>'
    page = _plain_public_page(
        "Document archive",
        f"<p>The files listed here may not work with screen readers or other assistive technology. To get one in a "
        f"form you can use, {how_to_ask}.</p>"
        f'{listing}<p><a href="/">Back to the city portal</a></p>',
    )
    page.headers.update({k: v for k, v in response.headers.items() if k.startswith("x-")})
    return page


@router.get("/public/archive/{source_type}/{source_id}/file", response_class=Response)
def archived_file(source_type: str, source_id: int):
    """The file of one archived document."""
    st = validate_source_type(source_type)
    with pool.connection() as conn:
        if not archive_entry(conn, st, source_id):
            raise HTTPException(status_code=404, detail="This document is not in the archive")
        page = web_only_url(conn, st, source_id)
        key = resolve_single_target(conn, st, source_id)["object_key"]
        filename = stored_pdf_kind(st).stored_in.filename(conn, source_id)
    if page:
        return RedirectResponse(page, status_code=303, headers={"Cache-Control": "no-store"})
    stored = open_stored_file(key, None, missing="File not found")
    media_type, disposition = safe_inline_media_type(stored.head, "application/pdf")
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", os.path.basename(filename or "")).strip("._") or f"document-{source_id}.pdf"
    return StoredFileResponse(stored, media_type=media_type, headers={
        "Content-Disposition": f'{disposition}; filename="{name}"',
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "no-store",
    })
