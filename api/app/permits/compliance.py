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

"""City Permitting module: public catalog, applications, documents, review, and Permit PDFs."""
"""Recurring compliance programs, operational/DOLI reports, digests, and reminders."""
from datetime import date, timedelta
import logging
import os
import re

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from psycopg import sql

from ..civic_time import CITY_TIMEZONE_SQL, city_today
from ..audit import record_audit
from ..auth import has_permission, is_demo_mode, require_not_demo_mode, require_permission
from ..db import pool
from ..integrations import send_direct_email, send_notification_email
from ..registry import is_feature_enabled, is_module_enabled
from .models import *  # noqa: F401,F403

MAX_PERMIT_DOC_BYTES = int(os.environ.get("MAX_PERMIT_DOC_BYTES", str(50 * 1024 * 1024)))
logger = logging.getLogger(__name__)
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
from .helpers import *  # noqa: F401,F403
from .helpers import (
    _CONTRACTOR_COLS,
    _parse_optional_date,
    _row_to_contractor,
)

router = APIRouter()

# ------------------------------------------------------------------ recurring compliance / rental & fire programs

_COMP_COLS = (
    "id, program_type, property_address, parcel_id, unit_count, owner_name, "
    "local_agent_name, local_agent_phone, local_agent_email, cycle_months, "
    "last_inspected_date, next_inspection_date, last_result, inspector, "
    "certificate_number, status, notes, created_at, updated_at"
)



def _add_months(d: date, months: int) -> date:
    m_idx = (d.month - 1) + max(1, months)
    yr = d.year + (m_idx // 12)
    mo = (m_idx % 12) + 1
    day = min(d.day, [31, 29 if yr % 4 == 0 and (yr % 100 != 0 or yr % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mo - 1])
    return date(yr, mo, day)


def _row_to_comp_program(r, today: date) -> dict:
    next_d = r[11]
    days_until = (next_d - today).days if next_d else None
    if r[15] != "active":
        due_status = r[15]
    elif days_until is None:
        due_status = "unscheduled"
    elif days_until < 0:
        due_status = "overdue"
    elif days_until <= 30:
        due_status = "due_soon"
    else:
        due_status = "ok"
    return {
        "id": r[0],
        "program_type": r[1],
        "property_address": r[2],
        "parcel_id": r[3],
        "unit_count": r[4],
        "owner_name": r[5],
        "local_agent_name": r[6],
        "local_agent_phone": r[7],
        "local_agent_email": r[8],
        "cycle_months": r[9],
        "last_inspected_date": r[10].isoformat() if r[10] else "",
        "next_inspection_date": next_d.isoformat() if next_d else "",
        "last_result": r[12],
        "inspector": r[13],
        "certificate_number": r[14],
        "status": r[15],
        "notes": r[16],
        "due_status": due_status,
        "days_until_due": days_until,
        "created_at": r[17].isoformat() if r[17] else None,
        "updated_at": r[18].isoformat() if r[18] else None,
    }


@router.get("/compliance-programs")
def list_compliance_programs(
    q: str = "",
    program_type: str = "",
    status: str = "",
    _: dict = Depends(require_permission("permits.manage")),
):
    ql = f"%{q.strip()}%"
    pt = program_type.strip()
    st = status.strip().lower()
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM recurring_compliance_programs "
                "WHERE (%s = '' OR program_type = %s) "
                "AND (%s = '' OR status = %s) "
                "AND (%s = '%%' OR property_address ILIKE %s OR owner_name ILIKE %s OR local_agent_name ILIKE %s OR parcel_id ILIKE %s OR certificate_number ILIKE %s) "
                "ORDER BY next_inspection_date ASC NULLS LAST, id DESC"
            ).format(sql.SQL(_COMP_COLS)),
            (pt, pt, st, st, ql, ql, ql, ql, ql, ql),
        ).fetchall()
    today = city_today()
    return [_row_to_comp_program(r, today) for r in rows]


@router.post("/compliance-programs", status_code=201)
def create_compliance_program(body: ComplianceProgramIn, user: dict = Depends(require_permission("permits.manage"))):
    addr = body.property_address.strip()
    if not addr:
        raise HTTPException(status_code=400, detail="Property address is required")
    st = body.status.strip().lower()
    if st not in COMPLIANCE_PROGRAM_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status")
    res = body.last_result.strip().lower()
    if res not in COMPLIANCE_RESULTS:
        raise HTTPException(status_code=400, detail="Invalid inspection result")
    last_d = _parse_optional_date(body.last_inspected_date, "Last inspected date")
    next_d = _parse_optional_date(body.next_inspection_date, "Next inspection date")
    with pool.connection() as conn:
        row = conn.execute(
            "INSERT INTO recurring_compliance_programs "
            "(program_type, property_address, parcel_id, unit_count, owner_name, "
            " local_agent_name, local_agent_phone, local_agent_email, cycle_months, "
            " last_inspected_date, next_inspection_date, last_result, inspector, "
            " certificate_number, status, notes) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            f"RETURNING {_COMP_COLS}",
            (
                body.program_type.strip() or "Rental Housing",
                addr,
                body.parcel_id.strip(),
                max(1, body.unit_count),
                body.owner_name.strip(),
                body.local_agent_name.strip(),
                body.local_agent_phone.strip(),
                body.local_agent_email.strip(),
                max(1, body.cycle_months),
                last_d,
                next_d,
                res,
                body.inspector.strip(),
                body.certificate_number.strip(),
                st,
                body.notes.strip(),
            ),
        ).fetchone()
    record_audit(user["username"], "permits.compliance_create", "recurring_compliance_programs", str(row[0]), f"{body.program_type}: {addr}")
    return _row_to_comp_program(row, city_today())


@router.patch("/compliance-programs/{prog_id}")
def update_compliance_program(
    prog_id: int,
    body: ComplianceProgramPatch,
    user: dict = Depends(require_permission("permits.manage")),
):
    if body.status is not None and body.status.strip().lower() not in COMPLIANCE_PROGRAM_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status")
    if body.last_result is not None and body.last_result.strip().lower() not in COMPLIANCE_RESULTS:
        raise HTTPException(status_code=400, detail="Invalid inspection result")
    with pool.connection() as conn:
        cur = conn.execute(
            sql.SQL("SELECT {} FROM recurring_compliance_programs WHERE id = %s").format(sql.SQL(_COMP_COLS)),
            (prog_id,),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Compliance program not found")
        last_d = _parse_optional_date(body.last_inspected_date, "Last inspected date") if body.last_inspected_date is not None else cur[10]
        next_d = _parse_optional_date(body.next_inspection_date, "Next inspection date") if body.next_inspection_date is not None else cur[11]
        row = conn.execute(
            "UPDATE recurring_compliance_programs SET "
            "program_type = COALESCE(%s, program_type), "
            "property_address = COALESCE(%s, property_address), "
            "parcel_id = COALESCE(%s, parcel_id), "
            "unit_count = COALESCE(%s, unit_count), "
            "owner_name = COALESCE(%s, owner_name), "
            "local_agent_name = COALESCE(%s, local_agent_name), "
            "local_agent_phone = COALESCE(%s, local_agent_phone), "
            "local_agent_email = COALESCE(%s, local_agent_email), "
            "cycle_months = COALESCE(%s, cycle_months), "
            "last_inspected_date = %s, "
            "next_inspection_date = %s, "
            "last_result = COALESCE(%s, last_result), "
            "inspector = COALESCE(%s, inspector), "
            "certificate_number = COALESCE(%s, certificate_number), "
            "status = COALESCE(%s, status), "
            "notes = COALESCE(%s, notes), "
            "updated_at = now() "
            f"WHERE id = %s RETURNING {_COMP_COLS}",
            (
                body.program_type.strip() if body.program_type is not None else None,
                body.property_address.strip() if body.property_address is not None else None,
                body.parcel_id.strip() if body.parcel_id is not None else None,
                max(1, body.unit_count) if body.unit_count is not None else None,
                body.owner_name.strip() if body.owner_name is not None else None,
                body.local_agent_name.strip() if body.local_agent_name is not None else None,
                body.local_agent_phone.strip() if body.local_agent_phone is not None else None,
                body.local_agent_email.strip() if body.local_agent_email is not None else None,
                max(1, body.cycle_months) if body.cycle_months is not None else None,
                last_d,
                next_d,
                body.last_result.strip().lower() if body.last_result is not None else None,
                body.inspector.strip() if body.inspector is not None else None,
                body.certificate_number.strip() if body.certificate_number is not None else None,
                body.status.strip().lower() if body.status is not None else None,
                body.notes.strip() if body.notes is not None else None,
                prog_id,
            ),
        ).fetchone()
    record_audit(user["username"], "permits.compliance_update", "recurring_compliance_programs", str(prog_id), f"Updated compliance program #{prog_id}")
    return _row_to_comp_program(row, city_today())


@router.post("/compliance-programs/{prog_id}/record-inspection")
def record_compliance_inspection(
    prog_id: int,
    body: ComplianceRecordInspectionIn,
    user: dict = Depends(require_permission("permits.manage")),
):
    res = body.result.strip().lower()
    if res not in ("passed", "failed", "conditional"):
        raise HTTPException(status_code=400, detail="Result must be passed, failed, or conditional")
    given_d = _parse_optional_date(body.inspected_date, "Inspection date")
    with pool.connection() as conn:
        insp_d = given_d or city_today(conn)
        cur = conn.execute(
            sql.SQL("SELECT {} FROM recurring_compliance_programs WHERE id = %s").format(sql.SQL(_COMP_COLS)),
            (prog_id,),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Compliance program not found")
        cycle_months = cur[9] or 12
        next_d = _add_months(insp_d, cycle_months) if res == "passed" else (insp_d + timedelta(days=30))
        next_status = "active" if res == "passed" else ("non_compliant" if res == "failed" else cur[15])
        cert_no = cur[14] or (f"CMP-{insp_d.year}-{prog_id:04d}" if res == "passed" else "")
        notes_val = body.notes.strip() if body.notes.strip() else cur[16]
        row = conn.execute(
            "UPDATE recurring_compliance_programs SET "
            "last_inspected_date = %s, next_inspection_date = %s, last_result = %s, "
            "inspector = %s, status = %s, certificate_number = %s, notes = %s, updated_at = now() "
            f"WHERE id = %s RETURNING {_COMP_COLS}",
            (insp_d, next_d, res, body.inspector.strip() or user["username"], next_status, cert_no, notes_val, prog_id),
        ).fetchone()
    record_audit(user["username"], "permits.compliance_inspect", "recurring_compliance_programs", str(prog_id), f"Program #{prog_id} -> {res}")
    return _row_to_comp_program(row, city_today())


def _qr_verification_html(label: str, verify_url: str) -> str:
    """Attestation box with a QR code. Flex, not a table, so it is not announced as a data table."""
    from ..pdf_ua import esc, qr_img_html

    qr_img = qr_img_html(verify_url, f"QR code: verify {label} at {verify_url}")
    return (
        '<div style="margin-top:16pt;background:#f8fafc;border:0.5pt solid #cbd5e1;padding:6pt 8pt;'
        'display:flex;justify-content:space-between;align-items:center;gap:12pt;">'
        '<div style="font-size:8.5pt;">'
        "<strong>Official Verification</strong><br/>"
        f"{esc(label)}<br/>"
        "Authorized Official: ___________________________<br/>"
        f"Verify: {esc(verify_url)}"
        "</div>"
        f"{qr_img}"
        "</div>"
    )


def _render_certificate_pdf(p: dict, base_url: str) -> bytes:
    """Build the tagged PDF certificate for one compliance program row."""
    from ..pdf_ua import esc, kv_table_html, render_pdf_ua

    cert_num = p["certificate_number"] or f"PROG-{p['id']}"
    tbl_rows = [
        ("Program Type", p["program_type"]),
        ("Property Address", p["property_address"]),
        ("Parcel ID / Units", f"{p['parcel_id'] or '—'} / {p['unit_count']} unit(s)"),
        ("Property Owner", p["owner_name"] or "—"),
        ("Local Agent", f"{p['local_agent_name'] or '—'} ({p['local_agent_phone'] or '—'})"),
        ("Last Inspection", f"{p['last_inspected_date'] or '—'} ({p['last_result'].title()})"),
        ("Inspector", p["inspector"] or "—"),
        ("Next Inspection Due", p["next_inspection_date"] or "—"),
        ("Status", p["status"].replace("_", " ").title()),
    ]
    verify_url = f"{base_url}/app/compliance-programs" if base_url else "/app/compliance-programs"
    verify_label = f"Compliance Certificate {cert_num} — {p['property_address']}"
    body = (
        f"<h1>Certificate of Compliance — {esc(p['program_type'].upper())}</h1>"
        f'<p class="meta">Certificate Number: <strong>{esc(cert_num)}</strong></p>'
        f"{kv_table_html(tbl_rows, caption='Compliance Program Details')}"
        f"{_qr_verification_html(verify_label, verify_url)}"
    )
    return render_pdf_ua(f"Compliance Certificate {cert_num}", body)


@router.get("/compliance-programs/{prog_id}/certificate")
def get_compliance_certificate_pdf(
    prog_id: int,
    _: dict = Depends(require_permission("permits.manage")),
):
    from ..tenancy import resolve_tenant_base_url

    with pool.connection() as conn:
        row = conn.execute(
            sql.SQL("SELECT {} FROM recurring_compliance_programs WHERE id = %s").format(sql.SQL(_COMP_COLS)),
            (prog_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Compliance program not found")
    pdf_bytes = _render_certificate_pdf(_row_to_comp_program(row, city_today()), resolve_tenant_base_url())
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="compliance-{prog_id}.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/compliance-programs/{prog_id}")
def delete_compliance_program(prog_id: int, user: dict = Depends(require_permission("permits.manage"))):
    require_not_demo_mode("Deleting compliance programs")
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM recurring_compliance_programs WHERE id = %s RETURNING id, property_address",
            (prog_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Compliance program not found")
    record_audit(user["username"], "permits.compliance_delete", "recurring_compliance_programs", str(prog_id), f"Deleted compliance program #{prog_id}: {row[1]}")
    return {"deleted": True, "id": prog_id}




def _address_match_pattern(address: str) -> str:
    """Case-insensitive regex for one address, with or without a unit or city after it.

    "12 Cedar Lane" matches "12 Cedar Lane, Unit 2" but not "312 Cedar Lane" or "12 Cedar Lane North".
    """
    words = r"\s+".join(re.escape(w) for w in address.split())
    return rf"^\s*{words}\.?\s*($|[,#(;]|(apt|apartment|unit|suite|ste|bldg|building|lot|fl|floor|rm|room)[.\s])"


@router.get("/parcels/profile")
def get_property_profile(  # noqa: C901
    parcel_id: str = "",
    address: str = "",
    user: dict = Depends(require_permission("permits.manage")),
):
    """Unified Property & Parcel Profile linking Permits, Inspections, Compliance Programs, and Code Enforcement."""
    pid = parcel_id.strip()
    addr = address.strip()
    if not pid and not addr:
        raise HTTPException(status_code=400, detail="Provide parcel_id or address")

    with pool.connection() as conn:
        today = city_today(conn)
        parcel_row = None
        if pid:
            parcel_row = conn.execute(
                "SELECT id, parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, "
                "zoning_district, latitude, longitude "
                "FROM permit_parcels WHERE LOWER(parcel_id) = LOWER(%s) LIMIT 1",
                (pid,),
            ).fetchone()
        if not parcel_row and addr:
            parcel_row = conn.execute(
                "SELECT id, parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes, "
                "zoning_district, latitude, longitude "
                "FROM permit_parcels WHERE address ~* %s ORDER BY (LOWER(TRIM(address)) = LOWER(%s)) DESC, id ASC LIMIT 1",
                (_address_match_pattern(addr), addr),
            ).fetchone()

        eff_pid = pid or (parcel_row[1] if parcel_row else "")
        eff_addr = addr or (parcel_row[2] if parcel_row else "")
        eff_addr_re = _address_match_pattern(eff_addr) if eff_addr.strip() else ""

        p_clauses = []
        p_params: list = []
        if eff_pid:
            p_clauses.append("LOWER(parcel_id) = LOWER(%s)")
            p_params.append(eff_pid)
        if eff_addr_re:
            p_clauses.append("property_address ~* %s")
            p_params.append(eff_addr_re)

        permits_rows = conn.execute(
            "SELECT id, permit_number, permit_type_name, permit_use_name, status, "
            "       applicant_name, contractor_name, contractor_license, property_address, "
            "       parcel_id, estimated_value, fee_amount, payment_status, created_at, issued_at "
            f"FROM permits WHERE ({' OR '.join(p_clauses)}) ORDER BY id DESC",
            p_params,
        ).fetchall() if p_clauses else []

        permit_ids = [r[0] for r in permits_rows]
        insp_rows = conn.execute(
            "SELECT i.id, i.permit_id, p.permit_number, i.inspection_type, i.scheduled_date, "
            "       i.inspector, i.result, i.notes, i.completed_at "
            "FROM permit_inspections i JOIN permits p ON p.id = i.permit_id "
            "WHERE i.permit_id = ANY(%s) ORDER BY i.id DESC",
            (permit_ids,),
        ).fetchall() if permit_ids else []

        comp_clauses = []
        comp_params: list = []
        if eff_pid:
            comp_clauses.append(sql.SQL("LOWER(parcel_id) = LOWER(%s)"))
            comp_params.append(eff_pid)
        if eff_addr_re:
            comp_clauses.append(sql.SQL("property_address ~* %s"))
            comp_params.append(eff_addr_re)
        comp_rows = conn.execute(
            sql.SQL("SELECT {} FROM recurring_compliance_programs WHERE ({}) ORDER BY id DESC").format(
                sql.SQL(_COMP_COLS), sql.SQL(" OR ").join(comp_clauses)
            ),
            comp_params,
        ).fetchall() if comp_clauses else []

        code_cases: list[dict] = []
        if eff_addr_re and is_module_enabled("complaints") and has_permission(user, "complaints.manage"):
            try:
                ce_rows = conn.execute(
                    "SELECT id, complaint_number, subject_property_address, ordinance_section, "
                    "       status, enforcement_stage, nov_compliance_deadline, reinspection_date, "
                    "       citation_amount, conduct_description, created_at "
                    "FROM complaints WHERE subject_property_address ~* %s ORDER BY id DESC",
                    (eff_addr_re,),
                ).fetchall()
                for cr in ce_rows:
                    code_cases.append({
                        "id": cr[0],
                        "complaint_number": cr[1],
                        "subject_property_address": cr[2],
                        "ordinance_section": cr[3],
                        "status": cr[4],
                        "enforcement_stage": cr[5] or "intake",
                        "nov_compliance_deadline": cr[6] or "",
                        "reinspection_date": cr[7] or "",
                        "citation_amount": cr[8] or "",
                        "conduct_description": cr[9] or "",
                        "created_at": cr[10].isoformat() if cr[10] else None,
                    })
            except Exception:
                pass

        surveys_list: list[dict] = []
        if parcel_row:
            s_rows = conn.execute(
                "SELECT ps.id, ps.property_id, ps.permit_id, p.permit_number, ps.survey_type, "
                "       ps.survey_date, ps.surveyor_name, ps.filename, ps.notes, ps.uploaded_by, ps.created_at "
                "FROM property_surveys ps "
                "LEFT JOIN permits p ON p.id = ps.permit_id "
                "WHERE ps.property_id = %s "
                f"ORDER BY COALESCE(ps.survey_date, (ps.created_at AT TIME ZONE {CITY_TIMEZONE_SQL})::date) DESC, ps.id DESC",
                (parcel_row[0],),
            ).fetchall()
            for sr in s_rows:
                surveys_list.append({
                    "id": sr[0],
                    "property_id": sr[1],
                    "permit_id": sr[2],
                    "permit_number": sr[3] or "",
                    "survey_type": sr[4] or "other",
                    "survey_date": sr[5].isoformat() if sr[5] else None,
                    "surveyor_name": sr[6] or "",
                    "filename": sr[7] or "",
                    "notes": sr[8] or "",
                    "uploaded_by": sr[9] or "",
                    "created_at": sr[10].isoformat() if sr[10] else None,
                })

    return {
        "parcel": (
            {
                "id": parcel_row[0],
                "parcel_id": parcel_row[1],
                "address": parcel_row[2],
                "building_name": parcel_row[3],
                "suite_name": parcel_row[4],
                "owner_name": parcel_row[5],
                "lot": parcel_row[6],
                "block": parcel_row[7],
                "section": parcel_row[8],
                "notes": parcel_row[9],
                "zoning_district": parcel_row[10] or "",
                "latitude": parcel_row[11],
                "longitude": parcel_row[12],
            }
            if parcel_row
            else {
                "id": None,
                "parcel_id": eff_pid,
                "address": eff_addr,
                "building_name": "",
                "suite_name": "",
                "owner_name": "",
                "lot": "",
                "block": "",
                "section": "",
                "notes": "",
                "zoning_district": "",
                "latitude": None,
                "longitude": None,
            }
        ),
        "permits": [
            {
                "id": r[0],
                "permit_number": r[1],
                "permit_type_name": r[2],
                "permit_use_name": r[3],
                "status": r[4],
                "applicant_name": r[5],
                "contractor_name": r[6],
                "contractor_license": r[7],
                "property_address": r[8],
                "parcel_id": r[9],
                "estimated_value": r[10],
                "fee_amount": r[11],
                "payment_status": r[12],
                "created_at": r[13].isoformat() if r[13] else None,
                "issued_at": r[14].isoformat() if r[14] else None,
            }
            for r in permits_rows
        ],
        "surveys": surveys_list,
        "inspections": [
            {
                "id": r[0],
                "permit_id": r[1],
                "permit_number": r[2],
                "inspection_type": r[3],
                "scheduled_date": r[4],
                "inspector": r[5],
                "result": r[6],
                "notes": r[7],
                "completed_at": r[8].isoformat() if r[8] else None,
            }
            for r in insp_rows
        ],
        "compliance_programs": [_row_to_comp_program(r, today) for r in comp_rows],
        "code_enforcement": code_cases,
    }


@router.post("/contractors/send-reminders")
def send_contractor_renewal_reminders(
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    """Send renewal reminder emails to contractors whose license, COI, or bond expires within 30 days or is expired."""
    require_not_demo_mode("Sending contractor renewal reminders")
    from ..rate_limit import is_rate_limiting_enabled, rate_limiter
    from ..tenancy import get_current_tenant_slug

    if is_rate_limiting_enabled():
        tenant = (get_current_tenant_slug() or "default").lower().strip()
        allowed, _, _ = rate_limiter.check("permits_contractor_reminders", tenant, 1, 300)
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail="Contractor renewal reminders were recently sent. Please wait a few minutes before retrying.",
            )
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL("SELECT {} FROM contractor_licenses").format(sql.SQL(_CONTRACTOR_COLS))
        ).fetchall()
    today = city_today()
    ctrs = [_row_to_contractor(r, today) for r in rows]
    sent: list[str] = []
    skipped = 0
    for c in ctrs:
        if c["compliant"] and not c["expiring_soon"]:
            continue
        email = (c.get("email") or "").strip()
        if not email:
            skipped += 1
            continue
        issues_txt = "; ".join(c["compliance_issues"]) if c["compliance_issues"] else "Credential expiring within 30 days"
        send_direct_email(
            [email],
            f"[DocketHall] Contractor License / COI Renewal Reminder ({c['license_number']})",
            f"Hello {c['contact_name'] or c['business_name']},\n\n"
            f"Our municipal licensing records show an upcoming or expired credential for {c['business_name']} ({c['license_number']}):\n"
            f"- Status: {issues_txt}\n"
            f"- License Expiration: {c['license_expires_at'] or '—'}\n"
            f"- Insurance Expiration: {c['insurance_expires_at'] or '—'}\n\n"
            "Please submit updated documentation to City Hall to maintain permit eligibility.",
            link_path="/app/my-account/contractor",
            request=request,
        )
        sent.append(email)
    record_audit(user["username"], "permits.contractor_reminders", "contractor_licenses", "bulk", f"Sent {len(sent)} contractor reminder(s)")
    return {"sent_count": len(sent), "skipped_count": skipped, "recipients": sent}


@router.post("/compliance-programs/send-reminders")
def send_compliance_program_reminders(
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    """Send inspection renewal reminders to property owners/agents due within 30 days or overdue."""
    require_not_demo_mode("Sending compliance program reminders")
    from ..rate_limit import is_rate_limiting_enabled, rate_limiter
    from ..tenancy import get_current_tenant_slug

    if is_rate_limiting_enabled():
        tenant = (get_current_tenant_slug() or "default").lower().strip()
        allowed, _, _ = rate_limiter.check("permits_compliance_reminders", tenant, 1, 300)
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail="Compliance program reminders were recently sent. Please wait a few minutes before retrying.",
            )
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL("SELECT {} FROM recurring_compliance_programs WHERE status = 'active'").format(
                sql.SQL(_COMP_COLS)
            )
        ).fetchall()
    today = city_today()
    progs = [_row_to_comp_program(r, today) for r in rows]
    sent: list[str] = []
    skipped = 0
    for p in progs:
        if p["due_status"] not in ("overdue", "due_soon"):
            continue
        email = (p.get("local_agent_email") or "").strip()
        if not email:
            skipped += 1
            continue
        send_direct_email(
            [email],
            f"[DocketHall] {p['program_type']} Inspection Due — {p['property_address']}",
            f"Hello {p['local_agent_name'] or p['owner_name'] or 'Property Representative'},\n\n"
            f"This is a reminder that your {p['program_type']} compliance inspection for {p['property_address']} "
            f"is {p['due_status'].replace('_', ' ')} (Due Date: {p['next_inspection_date'] or 'TBD'}).\n\n"
            "Please contact City Hall to schedule your inspection.",
            link_path="/directory",
            request=request,
        )
        sent.append(email)
    record_audit(user["username"], "permits.compliance_reminders", "recurring_compliance_programs", "bulk", f"Sent {len(sent)} compliance reminder(s)")
    return {"sent_count": len(sent), "skipped_count": skipped, "recipients": sent}


def run_daily_compliance_digest(
    request: Request | None = None,
    *,
    include_code_enforcement: bool | None = None,
) -> dict:
    if is_demo_mode() or not is_module_enabled("permits"):
        return {"sent": False, "items": 0}
    from .reports import _build_operational_report

    with pool.connection() as conn:
        rep = _build_operational_report(conn, include_code_enforcement=include_code_enforcement)
    lines = []
    if rep["permits"]["statutory_overdue"] or rep["permits"]["statutory_warning"]:
        lines.append(f"• Planning Statutory Clocks: {rep['permits']['statutory_overdue']} overdue, {rep['permits']['statutory_warning']} due <= 14 days")
    if is_feature_enabled("licensing", "contractors") and (rep["contractors"]["blocked"] or rep["contractors"]["expiring_soon"]):
        lines.append(f"• Contractor Licenses: {rep['contractors']['blocked']} blocked/expired, {rep['contractors']['expiring_soon']} expiring <= 30 days")
    if is_feature_enabled("licensing", "compliance_programs") and (rep["compliance_programs"]["overdue"] or rep["compliance_programs"]["due_soon"]):
        lines.append(f"• Rental & Fire Compliance: {rep['compliance_programs']['overdue']} overdue, {rep['compliance_programs']['due_soon']} due <= 30 days")
    if is_feature_enabled("complaints", "nov_enforcement") and rep["code_enforcement"]["overdue"]:
        lines.append(f"• Code Enforcement Deadlines: {rep['code_enforcement']['overdue']} overdue NOV/reinspection case(s)")
    if not lines:
        return {"sent": False, "items": 0}
    send_notification_email(
        "permits_updated",
        "[DocketHall] Daily Municipal Compliance & Deadline Digest",
        "Daily operational summary of items needing attention:\n\n" + "\n".join(lines),
        link_path="/app#permits-reports",
        request=request,
    )
    return {"sent": True, "items": len(lines), "summary": lines}


@router.post("/reports/send-daily-digest")
def trigger_daily_digest(
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Sending daily compliance digest")
    from ..rate_limit import is_rate_limiting_enabled, rate_limiter
    from ..tenancy import get_current_tenant_slug

    if is_rate_limiting_enabled():
        tenant = (get_current_tenant_slug() or "default").lower().strip()
        allowed, _, _ = rate_limiter.check("permits_daily_digest", tenant, 1, 300)
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail="Daily compliance digest was recently sent. Please wait a few minutes before retrying.",
            )
    can_ce = is_module_enabled("complaints") and has_permission(user, "complaints.manage")
    res = run_daily_compliance_digest(request=request, include_code_enforcement=can_ce)
    record_audit(user["username"], "permits.daily_digest", "permits", "digest", f"Sent={res['sent']}, items={res['items']}")
    return res


@router.get("/parcels/map")
def get_parcels_map(user: dict = Depends(require_permission("permits.manage"))):
    """Return registered parcels with coordinates, zoning, and permit/code counts for the interactive SVG GIS viewer."""
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, parcel_id, address, owner_name, zoning_district, latitude, longitude "
            "FROM permit_parcels ORDER BY id ASC"
        ).fetchall()
        p_counts: dict[str, int] = {}
        for pr in conn.execute("SELECT parcel_id, property_address FROM permits WHERE status NOT IN ('closed','denied')").fetchall():
            if pr[0]:
                p_counts[pr[0].lower()] = p_counts.get(pr[0].lower(), 0) + 1
            if pr[1]:
                p_counts[pr[1].lower()] = p_counts.get(pr[1].lower(), 0) + 1
        ce_counts: dict[str, int] = {}
        if is_module_enabled("complaints") and has_permission(user, "complaints.manage"):
            try:
                for cr in conn.execute("SELECT subject_property_address FROM complaints WHERE status NOT IN ('resolved','dismissed')").fetchall():
                    if cr[0]:
                        ce_counts[cr[0].lower()] = ce_counts.get(cr[0].lower(), 0) + 1
            except Exception:
                pass
    out = []
    for r in rows:
        pid = r[1] or ""
        addr = r[2] or ""
        out.append({
            "id": r[0],
            "parcel_id": pid,
            "address": addr,
            "owner_name": r[3] or "",
            "zoning_district": r[4] or "",
            "latitude": r[5],
            "longitude": r[6],
            "active_permits": p_counts.get(pid.lower(), 0) or p_counts.get(addr.lower(), 0),
            "open_code_cases": ce_counts.get(addr.lower(), 0),
        })
    return out


@router.get("/link-candidates")
def list_link_candidates(
    q: str = "",
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    is_mgr = has_permission(user, "permits.manage")
    ql = f"%{q.strip()}%"
    with pool.connection() as conn:
        if is_mgr:
            if q.strip():
                rows = conn.execute(
                    "SELECT id, permit_number, permit_type_name, permit_use_name, property_address, project_name, status "
                    "FROM permits WHERE permit_number ILIKE %s OR property_address ILIKE %s OR project_name ILIKE %s OR permit_type_name ILIKE %s "
                    "ORDER BY id DESC LIMIT 50",
                    (ql, ql, ql, ql),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, permit_number, permit_type_name, permit_use_name, property_address, project_name, status "
                    "FROM permits ORDER BY id DESC LIMIT 50"
                ).fetchall()
        else:
            if q.strip():
                rows = conn.execute(
                    "SELECT id, permit_number, permit_type_name, permit_use_name, property_address, project_name, status "
                    "FROM permits WHERE applicant_user_id = %s AND (permit_number ILIKE %s OR property_address ILIKE %s OR project_name ILIKE %s OR permit_type_name ILIKE %s) "
                    "ORDER BY id DESC LIMIT 50",
                    (user["id"], ql, ql, ql, ql),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, permit_number, permit_type_name, permit_use_name, property_address, project_name, status "
                    "FROM permits WHERE applicant_user_id = %s ORDER BY id DESC LIMIT 50",
                    (user["id"],),
                ).fetchall()
    return [
        {
            "id": r[0],
            "permit_number": r[1],
            "permit_type_name": r[2],
            "permit_use_name": r[3],
            "property_address": r[4],
            "project_name": r[5],
            "status": r[6],
        }
        for r in rows
    ]


