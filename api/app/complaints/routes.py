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
import logging
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from psycopg import sql

from ..paging import PAGE_SIZE, Limit, Offset, cut_page
from ..audit import record_audit
from ..auth.roles import has_permission
from ..auth.config import require_not_demo_mode
from ..auth.sessions import require_permission
from ..civic_time import city_timezone, city_today
from ..db import pool

logger = logging.getLogger(__name__)


from .helpers import (
    ComplaintPatchIn,
    ReinspectionIn,
    _SELECT_COLS,
    fetch_linked_code_section,
    load_staff_case,
    serialize_public,
)
from .schema import (
    VALID_ENFORCEMENT_STAGES,
    VALID_REINSPECTION_OUTCOMES,
    VALID_STATUSES,
)
import math
import re as _re
from ..payments import upsert_citation_bill
from .. import mail
from ..pdf.ua import esc, kv_table_html, render_pdf_ua
from ..rows import returned_row

router = APIRouter()


def _same_amount(old: str, new: str) -> bool:
    """True when two fines are equal however they are written ("50", "$50.00")."""
    def _num(v: str) -> float | None:
        try:
            return float((v or "").strip().lstrip("$").replace(",", ""))
        except ValueError:
            return None

    return _num(old) is not None and _num(old) == _num(new)


def edit_complaint(  # noqa: C901, PLR0912, PLR0915
    complaint_id: int,
    body: ComplaintPatchIn,
    user: dict,
    *,
    request: Request | None = None,
) -> dict:
    """Change a case, keep its history and citation bill in step, and tell the complainant of a new status."""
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

    if body.code_section_id is not None and body.code_section_id > 0:
        with pool.connection() as conn:
            if not conn.execute("SELECT 1 FROM code_sections WHERE id = %s", (body.code_section_id,)).fetchone():
                raise HTTPException(status_code=400, detail="Code section not found")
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
            cit_val = float(raw_cit)
            if not math.isfinite(cit_val) or cit_val < 0 or cit_val > 1_000_000.0:
                raise ValueError("out of range")
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail="Invalid citation_amount: must be a non-negative number") from None
        sets.append(sql.SQL("citation_issued_at = COALESCE(citation_issued_at, now())"))

    if body.hearing_requested:
        sets.append(sql.SQL("hearing_requested_at = COALESCE(hearing_requested_at, now())"))
        if body.status is None:
            sets.append(sql.SQL("status = 'hearing_requested'"))

    params.append(complaint_id)
    with pool.connection() as conn, conn.transaction():
        prev = conn.execute(
            "SELECT status, citation_amount, final_resolution, investigation_report FROM complaints WHERE id = %s FOR UPDATE",
            (complaint_id,),
        ).fetchone()
        if not prev:
            raise HTTPException(status_code=404, detail="Complaint not found")
        row = returned_row(conn.execute(
            sql.SQL("UPDATE complaints SET {} WHERE id = %s RETURNING {}").format(
                sql.SQL(", ").join(sets), sql.SQL(_SELECT_COLS)
            ),
            params,
        ))
        status_changed = body.status is not None and row["status"] != prev["status"]
        # Re-saving the same fine must not reset a bill that has since gained a late fee.
        if body.citation_amount and body.citation_amount.strip() and not _same_amount(prev["citation_amount"], body.citation_amount):
            try:
                with conn.transaction():
                    upsert_citation_bill(
                        conn,
                        complaint_number=row["complaint_number"],
                        property_address=row["subject_property_address"] or "",
                        ordinance_section=row["ordinance_section"] or "",
                        amount_due=body.citation_amount.strip(),
                        due_date=row["nov_compliance_deadline"] or "",
                        actor_username=user["username"],
                    )
            except Exception:
                logger.warning("Failed to upsert citation bill for complaint #%s", complaint_id, exc_info=True)
        note_parts = []
        if status_changed:
            note_parts.append(f"Status set to {row['status']}")
        if row["final_resolution"] and row["final_resolution"] != prev["final_resolution"]:
            note_parts.append("Final resolution updated")
        if row["investigation_report"] != prev["investigation_report"]:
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
            f"Updated complaint {row['complaint_number']}" + (f": {'; '.join(note_parts)}" if note_parts else ""),
            conn=conn,
        )
        result = load_staff_case(conn, complaint_id, has_permission(user, "complaints.view_private"), row=row)
        if status_changed and row["complainant_email"]:
            mail.send_direct_email(
                [row["complainant_email"]],
                f"[DocketHall] Code Complaint {row['complaint_number']} Status Updated: {row['status']}",
                f"Your complaint {row['complaint_number']} status has been updated to: {row['status']}.\n\n{row['final_resolution'] or ''}".strip(),
                link_path="/app#my-complaints" if row["complainant_user_id"] else "/#complaints",
                request=request,
                conn=conn,
            )
    return result


@router.patch("/{complaint_id}")
def update_complaint(
    complaint_id: int,
    body: ComplaintPatchIn,
    request: Request,
    user: dict = Depends(require_permission("complaints.manage")),
):
    return edit_complaint(complaint_id, body, user, request=request)


@router.get("/reinspections/queue")
def list_reinspection_queue(
    response: Response, limit: Limit = PAGE_SIZE, offset: Offset = 0,
    _: dict = Depends(require_permission("complaints.manage")),
):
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
            ") ASC NULLS LAST, id ASC "
            "LIMIT %s OFFSET %s",
            (limit + 1, offset),
        ).fetchall()
        today_str = city_today(conn).isoformat()
    rows = cut_page(response, rows, limit, offset)
    return [
        {
            "id": r["id"],
            "complaint_number": r["complaint_number"],
            "subject_property_address": r["subject_property_address"],
            "ordinance_section": r["ordinance_section"],
            "enforcement_stage": r["enforcement_stage"] or "intake",
            "reinspection_date": r["reinspection_date"] or "",
            "nov_compliance_deadline": r["nov_compliance_deadline"] or "",
            "assigned_to": r["assigned_to"] or "",
            "status": r["status"],
            "is_overdue": bool(
                (r["reinspection_date"] and r["reinspection_date"] < today_str) or (r["nov_compliance_deadline"] and r["nov_compliance_deadline"] < today_str)
            ),
        }
        for r in rows
    ]


def _check_extension(new_deadline: str, today: str, nov_deadline: str, reinspection_date: str) -> str:
    """Validate and normalize the new date for a "Deadline Extended" entry."""
    try:
        parsed = date.fromisoformat(new_deadline).isoformat()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Enter the new deadline (YYYY-MM-DD) to extend it") from exc
    current = nov_deadline or reinspection_date
    if not current:
        raise HTTPException(status_code=400, detail="This case has no deadline or reinspection date to extend")
    if parsed < today or parsed <= current:
        raise HTTPException(status_code=400, detail=f"The new deadline must be after the current one ({current})")
    return parsed


@router.post("/{complaint_id}/reinspections", status_code=201)
def add_reinspection(
    complaint_id: int,
    body: ReinspectionIn,
    user: dict = Depends(require_permission("complaints.manage")),
):
    outcome = body.outcome.strip().lower()
    if outcome not in VALID_REINSPECTION_OUTCOMES:
        raise HTTPException(status_code=400, detail="Invalid reinspection outcome")
    insp_date = body.inspect_date.strip()
    with pool.connection() as conn, conn.transaction():
        today = city_today(conn).isoformat()
        existing = conn.execute(
            "SELECT nov_compliance_deadline, reinspection_date FROM complaints WHERE id = %s FOR UPDATE",
            (complaint_id,),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Complaint not found")
        if outcome == "extended":
            insp_date = _check_extension(insp_date, today, existing["nov_compliance_deadline"], existing["reinspection_date"])
        insp_date = insp_date or today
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
        elif outcome == "extended":
            # Move whichever date the case is waiting on; leaving either behind keeps it overdue.
            conn.execute(
                "UPDATE complaints SET "
                "nov_compliance_deadline = CASE WHEN nov_compliance_deadline <> '' THEN %s ELSE '' END, "
                "reinspection_date = CASE WHEN reinspection_date <> '' AND reinspection_date < %s THEN %s ELSE reinspection_date END, "
                "updated_at = now() WHERE id = %s",
                (insp_date, insp_date, insp_date, complaint_id),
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
            (complaint_id, user["username"], f"Reinspection ({insp_date}): {outcome.replace('_', ' ')}"),
        )
        record_audit(
            user["username"],
            "complaint.reinspection_added",
            "complaints",
            str(complaint_id),
            f"Added reinspection ({outcome}) on {insp_date}",
            conn=conn,
        )
        return load_staff_case(conn, complaint_id, has_permission(user, "complaints.view_private"))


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
        if del_row:
            record_audit(
                user["username"],
                "complaints.reinspection_deleted",
                "complaint_reinspections",
                reinsp_id,
                f"Deleted reinspection #{reinsp_id} from complaint #{complaint_id}",
                conn=conn,
            )
        return load_staff_case(conn, complaint_id, has_permission(user, "complaints.view_private"))


@router.get("/{complaint_id}/nov-pdf")
def get_nov_pdf(
    complaint_id: int,
    _: dict = Depends(require_permission("complaints.manage")),
):

    with pool.connection() as conn:
        row = conn.execute(
            sql.SQL("SELECT {} FROM complaints WHERE id = %s").format(sql.SQL(_SELECT_COLS)),
            (complaint_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Complaint not found")
        code_sec = fetch_linked_code_section(conn, row["code_section_id"])
        # The day the notice was issued, however often it is printed: the time to ask for a hearing runs from it.
        issued = row["nov_issued_at"].astimezone(city_timezone(conn)).date().isoformat() if row["nov_issued_at"] else "Not issued"

    c = serialize_public(row, linked_code_section=code_sec)
    title_txt = "Administrative Citation & Notice of Violation" if c["citation_amount"] else "Notice of Municipal Code Violation"
    rows = [
        ("Property / Location", c["subject_property_address"] or "—"),
        ("Subject / Owner", c["subject_person_name"] or "—"),
        ("Ordinance Cited", c["ordinance_section"] or "—"),
        ("Date of Violation", c["nov_violation_datetime"].replace("T", " at ") or "Not recorded"),
        ("Enforcement Stage", c["enforcement_stage"].replace("_", " ").title()),
        ("Compliance Deadline", c["nov_compliance_deadline"] or "—"),
        ("Next Reinspection", c["reinspection_date"] or "—"),
        ("Administrative Citation", c["citation_amount"] or "None assessed"),
        ("Issuing Official", c["nov_issuing_official"] or "City Code Enforcement"),
    ]
    code_html = ""
    if code_sec:
        code_html = (
            f"<h2>Cited City Code — § {esc(code_sec['section_number'])} {esc(code_sec['title'])}</h2>"
            f"<p>{esc(code_sec['summary'] or 'See official Municipal Code for full section text.')}</p>"
        )
    body = (
        f"<h1>{esc(title_txt)}</h1>"
        f'<p class="meta">Case Number: <strong>{esc(c['complaint_number'])}</strong> · Date Issued: {issued}</p>'
        f"{kv_table_html(rows, caption='Case Summary')}"
        f"{code_html}"
        "<h2>Observed Violation / Conduct</h2>"
        f"<p>{esc(c['conduct_description'] or '—')}</p>"
        "<h2>Required Corrective Action</h2>"
        f"<p>{esc(c['nov_required_action'] or 'Bring property into full compliance with the cited municipal code section prior to the reinspection date.')}</p>"
        '<p class="meta" style="margin-top:16pt;">You have the right to request a public hearing before the City Council within 10 days of this Notice.</p>'
    )
    pdf_bytes = render_pdf_ua(f"{title_txt} — {c['complaint_number']}", body, extra_css=".kv-table th { background: #fef2f2; }")
    safe_cnum = _re.sub(r"[^A-Za-z0-9._-]+", "_", str(c["complaint_number"] or "")).strip("._") or f"complaint-{complaint_id}"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{safe_cnum}-nov.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
