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
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from ..audit import record_audit
from ..auth.roles import has_permission
from ..auth.sessions import require_permission
from ..civic_time import city_today
from ..db import pool
from ..registry import is_module_enabled
from .loading import get_permit_or_404
from ..pdf.ua import data_table_html, esc, render_pdf_ua
from ..rows import returned_row

logger = logging.getLogger(__name__)
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
router = APIRouter()


@router.get("/{permit_id}/neighbor-notices-pdf")
def get_neighbor_notices_pdf(
    permit_id: int,
    _: dict = Depends(require_permission("permits.manage")),
):
    """Generate printable abutting neighbor Public Hearing Notice letters & mailing roster PDF."""

    with pool.connection() as conn:
        permit = get_permit_or_404(conn, permit_id)
    pd = permit.get("planning_data") or {}
    owners = pd.get("abutting_owners") or []
    if not owners:
        raise HTTPException(status_code=400, detail="Add at least one abutting neighbor in Planning & Zoning before generating notice letters.")

    hearing_dt = pd.get("public_hearing_date") or pd.get("planning_commission_date") or pd.get("council_hearing_date") or "TBD"
    notice_date = city_today().isoformat()
    sections = []
    for idx, ow in enumerate(owners):
        pb = ' class="page-break"' if idx > 0 else ""
        parcel_txt = f" (Parcel: {esc(ow['parcel_id'])})" if ow.get("parcel_id") else ""
        sections.append(
            f"<section{pb}>"
            "<h1>Notice of Public Hearing — Zoning &amp; Land Use</h1>"
            f'<p class="meta">Date: {notice_date}</p>'
            f"<p><strong>To:</strong> {esc(ow.get('name') or 'Property Owner')}<br/>"
            f"{esc(ow.get('address') or '')}{parcel_txt}</p>"
            f"<p>Dear {esc(ow.get('name') or 'Neighbor')},</p>"
            f"<p>Please take notice that an application (<strong>{esc(permit['permit_number'])}</strong> — "
            f"{esc(permit['permit_type_name'])}: {esc(permit['permit_use_name'])}) has been filed for the property located at "
            f"<strong>{esc(permit['property_address'] or '—')}</strong> "
            f"(Zoning District: {esc(pd.get('zoning_district') or '—')}).</p>"
            f"<p><strong>Public Hearing Date:</strong> {esc(hearing_dt)}<br/>"
            f"<strong>Applicant:</strong> {esc(permit['applicant_name'] or '—')}</p>"
            "<p>All interested residents and abutting property owners are invited to attend and be heard, "
            "or submit written comments to City Hall prior to the hearing date.</p>"
            "<p>Sincerely,<br/><strong>Planning &amp; Zoning Administration</strong></p>"
            "</section>"
        )

    r_rows = [[ow.get("name") or "—", ow.get("address") or "—", ow.get("parcel_id") or "—"] for ow in owners]
    roster = (
        '<section class="page-break">'
        "<h2>Abutting Property Owners Mailing Roster</h2>"
        + data_table_html(["Owner Name", "Mailing / Property Address", "Parcel ID"], r_rows)
        + "</section>"
    )
    pdf_bytes = render_pdf_ua(f"Public Hearing Notices — {permit['permit_number'] or permit_id}", "".join(sections) + roster)
    safe_pnum = _SAFE_FILENAME_RE.sub("_", str(permit["permit_number"] or "")).strip("._") or f"permit-{permit_id}"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{safe_pnum}-neighbor-notices.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/{permit_id}/push-to-agenda")
def push_permit_to_agenda_backlog(
    permit_id: int,
    user: dict = Depends(require_permission("permits.manage")),
):
    """Create a Council/Commission Agenda Backlog item for a Planning & Zoning hearing."""
    if not is_module_enabled("agendas"):
        raise HTTPException(status_code=404, detail='Module "agendas" is disabled')
    if not has_permission(user, "agendas.manage"):
        raise HTTPException(status_code=403, detail="Insufficient permissions: agendas.manage required")
    with pool.connection() as conn:
        permit = get_permit_or_404(conn, permit_id)
        pd = dict(permit.get("planning_data") or {})
        title = f"Public Hearing: {permit['permit_number']} — {permit['permit_type_name']} ({permit['property_address'] or permit['applicant_name']})"
        desc_parts = [
            f"Applicant: {permit['applicant_name']}",
            f"Property: {permit['property_address'] or '—'} (Parcel: {permit['parcel_id'] or '—'})",
            f"Zoning District: {pd.get('zoning_district') or '—'}",
            f"Request: {permit['permit_use_name']}",
        ]
        if pd.get("conditions_of_approval"):
            desc_parts.append(f"Proposed Conditions: {pd['conditions_of_approval']}")
        target_date = pd.get("council_hearing_date") or pd.get("public_hearing_date") or pd.get("planning_commission_date") or None
        target_body = "City Council" if pd.get("council_hearing_date") else "Planning Commission"
        try:
            row = returned_row(conn.execute(
                "INSERT INTO agenda_items (agenda_id, position, title, description, section, target_body, target_date) "
                "VALUES (NULL, COALESCE((SELECT MAX(position) FROM agenda_items WHERE agenda_id IS NULL), 0) + 1, %s, %s, 'Public Hearings', %s, %s) "
                "RETURNING id",
                (title, "\n".join(desc_parts), target_body, target_date),
            ))
        except Exception as exc:
            logger.warning("Agenda backlog unavailable when pushing permit %s", permit_id, exc_info=True)
            raise HTTPException(status_code=400, detail="Agenda backlog unavailable") from exc
        pd["agenda_backlog_id"] = row["id"]
        conn.execute(
            "UPDATE permits SET planning_data = %s::jsonb, updated_at = now() WHERE id = %s",
            (json.dumps(pd), permit_id),
        )
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Pushed to Agenda Backlog', %s, %s)",
            (permit_id, user["username"], f"Backlog item #{row['id']} ({target_body})"),
        )
        record_audit(
            user["username"],
            "permits.pushed_to_agenda",
            "permits",
            str(permit_id),
            f"Backlog item #{row['id']} ({target_body})",
            conn=conn,
        )
        return get_permit_or_404(conn, permit_id, include_internal=True)
