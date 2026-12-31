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

"""Neighbor notices and sending a permit to an agenda."""
import json
import logging
import re
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from ....audit import record_audit
from ....auth.roles import has_permission
from ....auth.sessions import require_permission
from ....values.civic_time import city_today, clock_in_words
from ....db import pool
from ....registry.offers import AgendaBacklog, BacklogItem
from ....registry import find_offer, needs_permission
from ....db.rows import Conn
from ..activity import log_activity
from ..access import basic_permit
from ..loading import get_permit_or_404
from ....pdf.letterhead import letterhead_html
from ....pdf.ua import data_table_html, esc, esc_lines, render_pdf_ua
from ....pdf_accessibility.status import other_format_html
from ....site_settings.queries import load_site_settings
from ....pdf.file_names import named_for_title
from ....values.dates import in_words
from ..staff_answers import PermitDetailOut

logger = logging.getLogger(__name__)
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
router = APIRouter()


# Each letter is mailed on its own, so each counts its pages from 1.
_LETTER_PAGES = (
    '@page { @bottom-right { content: "Page " counter(page); font-size: 8pt; color: #334155; } } '
    "@page letter:nth(1 of letter) { counter-reset: page 1; } "
    ".new-numbering { page: letter; }"
)


def _property_words(address: object, district: object) -> str:
    """The end of the letter's first sentence, saying in words what is not recorded."""
    where = f"the property located at <strong>{esc(address)}</strong>" if address else "a property whose address is not recorded"
    return f"{where} (Zoning District: {esc(district)})." if district else f"{where}. The zoning district is not recorded."


def _hearing_letter(permit: dict, owner: dict, letterhead: str, comments_to: str, other_format: str, *, first: bool) -> str:
    pd = permit["planning_data"]
    parcel = f" (Parcel: {esc(owner['parcel_id'])})" if owner.get("parcel_id") else ""
    when = f"{in_words(pd['public_hearing_date'])}, {clock_in_words(pd['hearing_time'])}"
    return (
        f'<section class="{"" if first else "page-break "}new-numbering">'
        f"{letterhead}"
        "<h1>Notice of Public Hearing — Zoning &amp; Land Use</h1>"
        f'<p class="meta">Date: {in_words(city_today())}</p>'
        f"<p><strong>To:</strong> {esc(owner.get('name') or 'Property Owner')}<br/>"
        f"{esc(owner.get('address') or '')}{parcel}</p>"
        f"<p>Dear {esc(owner.get('name') or 'Neighbor')},</p>"
        f"<p>Please take notice that an application (<strong>{esc(permit['permit_number'])}</strong> — "
        f"{esc(permit['permit_type_name'])}: {esc(permit['permit_use_name'])}) has been filed for "
        f"{_property_words(permit['property_address'], pd.get('zoning_district'))}</p>"
        f"<p><strong>Hearing:</strong> {esc(when)}<br/>"
        f"<strong>Place:</strong> {esc_lines(pd['hearing_place'])}<br/>"
        f"<strong>Applicant:</strong> {esc(permit['applicant_name'] or 'Not recorded')}</p>"
        "<p>All interested residents and abutting property owners are invited to attend and be heard, "
        "or to send written comments before the hearing.</p>"
        f"<p><strong>Send written comments to:</strong><br/>{esc_lines(comments_to)}</p>"
        "<p>Sincerely,<br/><strong>Planning &amp; Zoning Administration</strong></p>"
        f"{other_format}"
        "</section>"
    )


@router.get("/{permit_id}/neighbor-notices-pdf", response_class=Response)
def get_neighbor_notices_pdf(
    permit_id: int,
    _: dict = Depends(require_permission("permits.manage")),
):
    """Generate printable abutting neighbor Public Hearing Notice letters & mailing roster PDF."""

    with pool.connection() as conn:
        permit = basic_permit(conn, permit_id)
        letterhead = letterhead_html(conn)
        other_format = other_format_html(conn)
        office_address = load_site_settings(conn)["office_address"]
    pd = permit.get("planning_data") or {}
    owners = pd.get("abutting_owners") or []
    if not owners:
        raise HTTPException(status_code=400, detail="Add at least one abutting neighbor in Planning & Zoning before generating notice letters.")

    missing = [
        label for key, label in (
            ("public_hearing_date", "Public Hearing Date"), ("hearing_time", "Hearing Time"), ("hearing_place", "Hearing Place"),
        ) if not pd.get(key)
    ]
    if missing:
        raise HTTPException(
            status_code=400, detail=f"Enter and save the {', '.join(missing)} in Planning & Zoning before printing notice letters.",
        )
    if date.fromisoformat(pd["public_hearing_date"]) < city_today():
        raise HTTPException(status_code=400, detail="The Public Hearing Date has passed. Enter and save a new one before printing notice letters.")
    comments_to = pd.get("hearing_comments_to") or office_address
    if not comments_to:
        raise HTTPException(
            status_code=400,
            detail="Enter and save where to send written comments in Planning & Zoning, or have an administrator enter the city's Office Address.",
        )
    letters = [_hearing_letter(permit, owner, letterhead, comments_to, other_format, first=idx == 0) for idx, owner in enumerate(owners)]

    r_rows = [[ow.get(key) or "Not recorded" for key in ("name", "address", "parcel_id")] for ow in owners]
    roster = (
        '<section class="page-break new-numbering">'
        "<h1>Abutting Property Owners Mailing Roster</h1>"
        + data_table_html(["Owner Name", "Mailing / Property Address", "Parcel ID"], r_rows)
        + "</section>"
    )
    pdf_bytes = render_pdf_ua(
        f"Public Hearing Notices — {permit['permit_number'] or permit_id}", "".join(letters) + roster,
        extra_css=_LETTER_PAGES, show_page_numbers=False,
    )
    safe_pnum = _SAFE_FILENAME_RE.sub("_", str(permit["permit_number"] or "")).strip("._") or f"permit-{permit_id}"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": named_for_title(pdf_bytes, f"{safe_pnum}-neighbor-notices"),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


def permit_for_agenda(conn: Conn, permit_id: int, user: dict) -> dict:
    """The permit, if this person may put it on an agenda and it has been submitted."""
    if not has_permission(user, "agendas.manage"):
        raise HTTPException(status_code=403, detail=needs_permission("agendas.manage"))
    permit = get_permit_or_404(conn, permit_id)
    if permit["status"] == "draft":
        raise HTTPException(status_code=409, detail="This application is a draft. It can go on an agenda once the applicant submits it.")
    return permit


def agenda_text(permit: dict) -> tuple[str, str]:
    """The title and description of an agenda item about this permit."""
    pd = permit.get("planning_data") or {}
    title = f"Public Hearing: {permit['permit_number']} — {permit['permit_type_name']} ({permit['property_address'] or permit['applicant_name']})"
    desc_parts = [
        f"Applicant: {permit['applicant_name']}",
        f"Property: {permit['property_address'] or 'Not recorded'} (Parcel: {permit['parcel_id'] or 'not recorded'})",
        f"Zoning District: {pd.get('zoning_district') or 'Not recorded'}",
        f"Request: {permit['permit_use_name']}",
    ]
    if pd.get("conditions_of_approval"):
        desc_parts.append(f"Proposed Conditions: {pd['conditions_of_approval']}")
    return title, "\n".join(desc_parts)


def record_agenda_push(conn: Conn, permit: dict, user: dict, action: str, note: str) -> None:
    conn.execute("UPDATE permits SET updated_at = now() WHERE id = %s", (permit["id"],))
    log_activity(conn, permit["id"], action, user["username"], note)
    record_audit(user["username"], "permits.pushed_to_agenda", "permits", str(permit["id"]), note, conn=conn)


@router.post("/{permit_id}/push-to-agenda", response_model=PermitDetailOut, response_model_exclude_unset=True)
def push_permit_to_agenda_backlog(
    permit_id: int,
    user: dict = Depends(require_permission("permits.manage")),
):
    """Create a Council/Commission Agenda Backlog item for a Planning & Zoning hearing."""
    # audit-exempt: record_agenda_push calls record_audit()
    backlog = find_offer(AgendaBacklog)
    if not backlog:
        raise HTTPException(status_code=404, detail='Module "agendas" is disabled')
    with pool.connection() as conn:
        permit = permit_for_agenda(conn, permit_id, user)
        pd = dict(permit.get("planning_data") or {})
        title, description = agenda_text(permit)
        target_date = pd.get("council_hearing_date") or pd.get("public_hearing_date") or pd.get("planning_commission_date") or None
        target_body = "City Council" if pd.get("council_hearing_date") else "Planning Commission"
        try:
            backlog_id = backlog.add(conn, BacklogItem(
                title=title,
                description=description,
                section="Public Hearings",
                target_body=target_body,
                target_date=target_date,
            ))
        except Exception as exc:
            logger.warning("Agenda backlog unavailable when pushing permit %s", permit_id, exc_info=True)
            raise HTTPException(status_code=400, detail="Agenda backlog unavailable") from exc
        pd["agenda_backlog_id"] = backlog_id
        conn.execute(
            "UPDATE permits SET planning_data = %s::jsonb WHERE id = %s",
            (json.dumps(pd), permit_id),
        )
        record_agenda_push(conn, permit, user, "Pushed to Agenda Backlog", f"Backlog item #{backlog_id} ({target_body})")
        return get_permit_or_404(conn, permit_id, include_internal=True)
