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

"""Administrative Complaints module (City Code Section 618): intake, private complainant
data protection (MN Stat. 13.44), public complaint log book, investigation reports,
Notice of Violation (<=60-day deadline), Council referral, and final resolution.
"""
import io
import logging
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from psycopg import sql

from ..audit import record_audit
from ..auth import has_permission, require_not_demo_mode, require_permission
from ..db import pool

logger = logging.getLogger(__name__)


from .schema import *
from .helpers import *
from .helpers import _SELECT_COLS, _fetch_activity, _fetch_docs, _fetch_linked_code_section, _fetch_reinspections, _serialize_private, _serialize_public

router = APIRouter()

@router.patch("/{complaint_id}")
def update_complaint(
    complaint_id: int,
    body: ComplaintPatchIn,
    request: Request,
    user: dict = Depends(require_permission("complaints.manage")),
):
    sets: list[sql.Composable] = [sql.SQL("updated_at = now()")]
    params: list = []

    if body.status is not None:
        st = body.status.strip()
        if st not in VALID_STATUSES:
            raise HTTPException(status_code=400, detail="Invalid status")
        sets.append(sql.SQL("status = %s"))
        params.append(st)
        if st in ("resolved", "dismissed"):
            sets.append(sql.SQL("resolved_at = COALESCE(resolved_at, now())"))

    for field in (
        "assigned_to",
        "assisting_agency",
        "investigation_report",
        "internal_notes",
        "ordinance_section",
        "subject_property_address",
        "subject_person_name",
        "council_meeting_date",
        "final_resolution",
        "reinspection_date",
        "citation_amount",
    ):
        val = getattr(body, field)
        if val is not None:
            sets.append(sql.SQL("{} = %s").format(sql.Identifier(field)))
            params.append(val.strip())

    if body.code_section_id is not None:
        sets.append(sql.SQL("code_section_id = %s"))
        params.append(body.code_section_id if body.code_section_id > 0 else None)

    if body.enforcement_stage is not None:
        es = body.enforcement_stage.strip().lower()
        if es not in VALID_ENFORCEMENT_STAGES:
            raise HTTPException(status_code=400, detail="Invalid enforcement stage")
        sets.append(sql.SQL("enforcement_stage = %s"))
        params.append(es)
        if es == "citation":
            sets.append(sql.SQL("citation_issued_at = COALESCE(citation_issued_at, now())"))

    if body.citation_amount is not None and body.citation_amount.strip():
        raw_cit = body.citation_amount.strip().lstrip("$").replace(",", "")
        try:
            import math
            cit_val = float(raw_cit)
            if not math.isfinite(cit_val) or cit_val < 0 or cit_val > 1_000_000.0:
                raise ValueError("out of range")
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Invalid citation_amount: must be a non-negative number")
        sets.append(sql.SQL("citation_issued_at = COALESCE(citation_issued_at, now())"))

    if body.hearing_requested:
        sets.append(sql.SQL("hearing_requested_at = COALESCE(hearing_requested_at, now())"))
        if body.status is None:
            sets.append(sql.SQL("status = 'hearing_requested'"))

    params.append(complaint_id)
    with pool.connection() as conn:
        with conn.transaction():
            row = conn.execute(
                sql.SQL("UPDATE complaints SET {} WHERE id = %s RETURNING {}").format(
                    sql.SQL(", ").join(sets), sql.SQL(_SELECT_COLS)
                ),
                params,
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Complaint not found")
            if body.citation_amount is not None and body.citation_amount.strip():
                try:
                    with conn.transaction():
                        from ..payments import upsert_citation_bill
                        upsert_citation_bill(
                            conn,
                            complaint_number=row[1],
                            property_address=row[11] or "",
                            ordinance_section=row[13] or "",
                            amount_due=body.citation_amount.strip(),
                            due_date=row[25] or "",
                            actor_username=user["username"],
                        )
                except Exception:
                    logger.warning("Failed to upsert citation bill for complaint #%s", complaint_id, exc_info=True)
            note_parts = []
            if body.status is not None:
                note_parts.append(f"Status set to {body.status}")
            if body.final_resolution is not None and body.final_resolution.strip():
                note_parts.append("Final resolution updated")
            if body.investigation_report is not None:
                note_parts.append("Investigation report updated")
            if body.hearing_requested:
                note_parts.append("Public hearing requested")
            if note_parts:
                conn.execute(
                    """
                    INSERT INTO complaint_activity_log (complaint_id, action, actor_username, is_internal, note)
                    VALUES (%s, 'updated', %s, FALSE, %s)
                    """,
                    (complaint_id, user["username"], "; ".join(note_parts)),
                )
            record_audit(
                user["username"],
                "complaint.updated",
                "complaints",
                str(complaint_id),
                f"Updated complaint {row[1]}" + (f": {'; '.join(note_parts)}" if note_parts else ""),
                conn=conn,
            )
            can_view_private = bool(user and has_permission(user, "complaints.view_private"))
            docs = _fetch_docs(conn, complaint_id, include_confidential=can_view_private)
            act = _fetch_activity(
                conn,
                complaint_id,
                include_internal=True,
                include_complainant_private=can_view_private,
                complainant_username=row[6] or "",
            )
            reinsps = _fetch_reinspections(conn, complaint_id)
            code_sec = _fetch_linked_code_section(conn, row[32] if len(row) > 32 else None)
    if body.status is not None and row[8]:
        try:
            from ..integrations import send_direct_email
            send_direct_email(
                [row[8]],
                f"[DocketHall] Code Complaint {row[1]} Status Updated: {body.status}",
                f"Your complaint {row[1]} status has been updated to: {body.status}.\n\n{body.final_resolution or ''}".strip(),
                link_path="/app#my-complaints" if row[5] else "/#complaints",
                request=request,
            )
        except Exception:
            pass
    return _serialize_private(
        row,
        docs=docs,
        activity=act,
        include_internal=True,
        include_complainant_private=can_view_private,
        reinspections=reinsps,
        linked_code_section=code_sec,
    )


@router.get("/reinspections/queue")
def list_reinspection_queue(_: dict = Depends(require_permission("complaints.manage"))):
    """Open enforcement cases with a scheduled reinspection date or NOV compliance deadline."""
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, complaint_number, subject_property_address, ordinance_section, "
            "       enforcement_stage, reinspection_date, nov_compliance_deadline, assigned_to, status "
            "FROM complaints "
            "WHERE status NOT IN ('resolved', 'dismissed') "
            "AND (reinspection_date <> '' OR nov_compliance_deadline <> '') "
            "ORDER BY LEAST("
            "  NULLIF(reinspection_date, ''), "
            "  NULLIF(nov_compliance_deadline, '')"
            ") ASC NULLS LAST, id ASC"
        ).fetchall()
    today_str = date.today().isoformat()
    return [
        {
            "id": r[0],
            "complaint_number": r[1],
            "subject_property_address": r[2],
            "ordinance_section": r[3],
            "enforcement_stage": r[4] or "intake",
            "reinspection_date": r[5] or "",
            "nov_compliance_deadline": r[6] or "",
            "assigned_to": r[7] or "",
            "status": r[8],
            "is_overdue": bool(
                (r[5] and r[5] < today_str) or (r[6] and r[6] < today_str)
            ),
        }
        for r in rows
    ]


@router.post("/{complaint_id}/reinspections", status_code=201)
def add_reinspection(
    complaint_id: int,
    body: ReinspectionIn,
    user: dict = Depends(require_permission("complaints.manage")),
):
    outcome = body.outcome.strip().lower()
    if outcome not in VALID_REINSPECTION_OUTCOMES:
        raise HTTPException(status_code=400, detail="Invalid reinspection outcome")
    insp_date = body.inspect_date.strip() or date.today().isoformat()
    with pool.connection() as conn:
        with conn.transaction():
            exists = conn.execute("SELECT id FROM complaints WHERE id = %s", (complaint_id,)).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="Complaint not found")
            conn.execute(
                "INSERT INTO complaint_reinspections (complaint_id, inspect_date, inspector, outcome, notes) "
                "VALUES (%s, %s, %s, %s, %s)",
                (complaint_id, insp_date, body.inspector.strip() or user["username"], outcome, body.notes.strip()),
            )
            if outcome == "scheduled":
                conn.execute(
                    "UPDATE complaints SET reinspection_date = %s, enforcement_stage = 'reinspection', updated_at = now() WHERE id = %s",
                    (insp_date, complaint_id),
                )
            elif outcome == "in_compliance" and body.resolve_if_compliant:
                conn.execute(
                    "UPDATE complaints SET status = 'resolved', enforcement_stage = 'closed', resolved_at = COALESCE(resolved_at, now()), updated_at = now() WHERE id = %s",
                    (complaint_id,),
                )
            elif outcome == "non_compliant":
                conn.execute(
                    "UPDATE complaints SET enforcement_stage = 'reinspection', updated_at = now() WHERE id = %s",
                    (complaint_id,),
                )
            conn.execute(
                "INSERT INTO complaint_activity_log (complaint_id, action, actor_username, is_internal, note) "
                "VALUES (%s, 'reinspection', %s, FALSE, %s)",
                (complaint_id, user["username"], f"Reinspection ({insp_date}): {outcome.replace('_', ' ')} — {body.notes.strip()}".strip(" —")),
            )
            record_audit(
                user["username"],
                "complaint.reinspection_added",
                "complaints",
                str(complaint_id),
                f"Added reinspection ({outcome}) on {insp_date}",
                conn=conn,
            )
            row = conn.execute(
            sql.SQL("SELECT {} FROM complaints WHERE id = %s").format(sql.SQL(_SELECT_COLS)),
            (complaint_id,),
        ).fetchone()
            can_view_private = bool(user and has_permission(user, "complaints.view_private"))
            docs = _fetch_docs(conn, complaint_id, include_confidential=can_view_private)
            act = _fetch_activity(
                conn,
                complaint_id,
                include_internal=True,
                include_complainant_private=can_view_private,
                complainant_username=row[6] or "",
            )
            reinsps = _fetch_reinspections(conn, complaint_id)
            code_sec = _fetch_linked_code_section(conn, row[32] if len(row) > 32 else None)
    return _serialize_private(
        row,
        docs=docs,
        activity=act,
        include_internal=True,
        include_complainant_private=can_view_private,
        reinspections=reinsps,
        linked_code_section=code_sec,
    )


@router.delete("/{complaint_id}/reinspections/{reinsp_id}")
def delete_reinspection(
    complaint_id: int,
    reinsp_id: int,
    user: dict = Depends(require_permission("complaints.manage")),
):
    require_not_demo_mode("Deleting reinspections")
    with pool.connection() as conn:
        del_row = conn.execute(
            "DELETE FROM complaint_reinspections WHERE id = %s AND complaint_id = %s RETURNING id",
            (reinsp_id, complaint_id),
        ).fetchone()
        row = conn.execute(
            sql.SQL("SELECT {} FROM complaints WHERE id = %s").format(sql.SQL(_SELECT_COLS)),
            (complaint_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Complaint not found")
        if del_row:
            record_audit(
                user["username"],
                "complaints.reinspection_deleted",
                "complaint_reinspections",
                reinsp_id,
                f"Deleted reinspection #{reinsp_id} from complaint #{complaint_id}",
                conn=conn,
            )
        can_view_private = bool(user and has_permission(user, "complaints.view_private"))
        docs = _fetch_docs(conn, complaint_id, include_confidential=can_view_private)
        act = _fetch_activity(
            conn,
            complaint_id,
            include_internal=True,
            include_complainant_private=can_view_private,
            complainant_username=row[6] or "",
        )
        reinsps = _fetch_reinspections(conn, complaint_id)
        code_sec = _fetch_linked_code_section(conn, row[32] if len(row) > 32 else None)
    return _serialize_private(
        row,
        docs=docs,
        activity=act,
        include_internal=True,
        include_complainant_private=can_view_private,
        reinspections=reinsps,
        linked_code_section=code_sec,
    )


@router.get("/{complaint_id}/nov-pdf")
def get_nov_pdf(
    complaint_id: int,
    _: dict = Depends(require_permission("complaints.manage")),
):
    from xml.sax.saxutils import escape as _xml_escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    with pool.connection() as conn:
        row = conn.execute(
            sql.SQL("SELECT {} FROM complaints WHERE id = %s").format(sql.SQL(_SELECT_COLS)),
            (complaint_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Complaint not found")
        code_sec = _fetch_linked_code_section(conn, row[32] if len(row) > 32 else None)

    c = _serialize_public(row, linked_code_section=code_sec)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=54, rightMargin=54, topMargin=54, bottomMargin=54)
    styles = getSampleStyleSheet()
    title_txt = "ADMINISTRATIVE CITATION &amp; NOTICE OF VIOLATION" if c["citation_amount"] else "NOTICE OF MUNICIPAL CODE VIOLATION"
    story = [
        Paragraph(f"<b>{title_txt}</b>", styles["Title"]),
        Paragraph(f"Case Number: <b>{_xml_escape(str(c['complaint_number']))}</b> · Date Issued: {date.today().isoformat()}", styles["Normal"]),
        Spacer(1, 12),
    ]
    rows = [
        ["Property / Location", c["subject_property_address"] or "—"],
        ["Subject / Owner", c["subject_person_name"] or "—"],
        ["Ordinance Cited", c["ordinance_section"] or "—"],
        ["Enforcement Stage", c["enforcement_stage"].replace("_", " ").title()],
        ["Compliance Deadline", c["nov_compliance_deadline"] or "—"],
        ["Next Reinspection", c["reinspection_date"] or "—"],
        ["Administrative Citation", c["citation_amount"] or "None assessed"],
        ["Issuing Official", c["nov_issuing_official"] or "City Code Enforcement"],
    ]
    tbl = Table(rows, colWidths=[150, 350])
    tbl.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#fef2f2")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.extend([tbl, Spacer(1, 12)])
    if code_sec:
        story.extend([
            Paragraph(f"<b>Cited City Code — § {_xml_escape(code_sec['section_number'])} {_xml_escape(code_sec['title'])}</b>", styles["Heading3"]),
            Paragraph(_xml_escape(code_sec["summary"] or "See official Municipal Code for full section text."), styles["Normal"]),
            Spacer(1, 10),
        ])
    story.extend([
        Paragraph("<b>Observed Violation / Conduct</b>", styles["Heading3"]),
        Paragraph(_xml_escape(c["conduct_description"] or "—"), styles["Normal"]),
        Spacer(1, 10),
        Paragraph("<b>Required Corrective Action</b>", styles["Heading3"]),
        Paragraph(_xml_escape(c["nov_required_action"] or "Bring property into full compliance with the cited municipal code section prior to the reinspection date."), styles["Normal"]),
        Spacer(1, 18),
        Paragraph("You have the right to request a public hearing before the City Council within 10 days of this Notice.", styles["Normal"]),
    ])
    doc.build(story)
    import re as _re
    safe_cnum = _re.sub(r"[^A-Za-z0-9._-]+", "_", str(c["complaint_number"] or "")).strip("._") or f"complaint-{complaint_id}"
    return Response(
        content=buf.getvalue(),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{safe_cnum}-nov.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


