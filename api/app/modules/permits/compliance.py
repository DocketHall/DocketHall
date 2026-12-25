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
from typing import Annotated, Any
import logging
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from psycopg import sql

from ...env import settings as env_settings
from ...dates import add_months, parse_optional_date
from ...civic_time import CITY_TIMEZONE_SQL, city_timezone, city_today
from ...money import format_cents, parse_estimate_dollars
from ...audit import record_audit
from ...auth.roles import has_permission
from ...auth.config import is_demo_mode, require_not_demo_mode
from ...auth.sessions import require_admin, require_permission
from ...db import pool
from ...rows import Conn, Row, returned_row
from ...mail import send_direct_email, send_notification_email
from ...offers import CodeCases
from ...registry import find_offer, is_feature_enabled, is_module_enabled
from .models import (
    COMPLIANCE_PROGRAM_STATUSES,
    COMPLIANCE_RESULTS,
    CertificateOverrideIn,
    ComplianceProgramIn,
    ComplianceProgramPatch,
    ComplianceRecordInspectionIn,
)

MAX_PERMIT_DOC_BYTES = env_settings.max_permit_doc_bytes
logger = logging.getLogger(__name__)
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
from . import queries
from .contractors import _CONTRACTOR_COLS, row_to_contractor
from .loading import compute_statutory_clock
from .fees import compute_permit_ledger_cents
from .queries import _COMP_COLS
from .certificates import verify_url
from .printed import agent_text, day_text, last_inspection_text
from ...pdf.letterhead import letterhead_html
from ...pdf.ua import blank, esc, kv_table_html, qr_img_html, render_pdf_ua
from ...pdf_accessibility.status import other_format_html
from ... import rate_limit, tenancy
from ...pdf.file_names import named_for_title

router = APIRouter()

# ------------------------------------------------------------------ recurring compliance / rental & fire programs


def _row_to_comp_program(r, today: date) -> dict:
    next_d = r["next_inspection_date"]
    days_until = (next_d - today).days if next_d else None
    if r["status"] != "active":
        due_status = r["status"]
    elif days_until is None:
        due_status = "unscheduled"
    elif days_until < 0:
        due_status = "overdue"
    elif days_until <= 30:
        due_status = "due_soon"
    else:
        due_status = "ok"
    return {
        "id": r["id"],
        "program_type": r["program_type"],
        "property_address": r["property_address"],
        "parcel_id": r["parcel_id"],
        "unit_count": r["unit_count"],
        "owner_name": r["owner_name"],
        "local_agent_name": r["local_agent_name"],
        "local_agent_phone": r["local_agent_phone"],
        "local_agent_email": r["local_agent_email"],
        "cycle_months": r["cycle_months"],
        "last_inspected_date": r["last_inspected_date"].isoformat() if r["last_inspected_date"] else "",
        "next_inspection_date": next_d.isoformat() if next_d else "",
        "last_result": r["last_result"],
        "inspector": r["inspector"],
        "certificate_number": r["certificate_number"],
        "status": r["status"],
        "notes": r["notes"],
        "due_status": due_status,
        "days_until_due": days_until,
        "certificate_override_at": r["certificate_override_at"].isoformat() if r["certificate_override_at"] else None,
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
    }


@router.get("/compliance-programs")
def list_compliance_programs(
    q: Annotated[str, Query(max_length=200)] = "",
    program_type: Annotated[str, Query(max_length=1000)] = "",
    status: Annotated[str, Query(max_length=64)] = "",
    _: dict = Depends(require_permission("permits.manage")),
):
    pt = program_type.strip()
    st = status.strip().lower()
    with pool.connection() as conn:
        rows = queries.compliance_programs(conn, q.strip(), pt, st)
    today = city_today()
    return [_row_to_comp_program(r, today) for r in rows]


def add_compliance_program(body: ComplianceProgramIn, user: dict) -> dict:
    """Add a property to a recurring inspection program."""
    addr = body.property_address.strip()
    if not addr:
        raise HTTPException(status_code=400, detail="Property address is required")
    st = body.status.strip().lower()
    if st not in COMPLIANCE_PROGRAM_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status")
    res = body.last_result.strip().lower()
    if res not in COMPLIANCE_RESULTS:
        raise HTTPException(status_code=400, detail="Invalid inspection result")
    last_d = parse_optional_date(body.last_inspected_date, "Last inspected date must be YYYY-MM-DD")
    next_d = parse_optional_date(body.next_inspection_date, "Next inspection date must be YYYY-MM-DD")
    with pool.connection() as conn:
        row = returned_row(conn.execute(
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
        ))
    record_audit(user["username"], "permits.compliance_create", "recurring_compliance_programs", str(row["id"]), f"{body.program_type}: {addr}")
    return _row_to_comp_program(row, city_today())


@router.post("/compliance-programs", status_code=201)
def create_compliance_program(body: ComplianceProgramIn, user: dict = Depends(require_permission("permits.manage"))):
    return add_compliance_program(body, user)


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
        last_d = parse_optional_date(body.last_inspected_date, "Last inspected date must be YYYY-MM-DD") if body.last_inspected_date is not None else cur["last_inspected_date"]
        next_d = parse_optional_date(body.next_inspection_date, "Next inspection date must be YYYY-MM-DD") if body.next_inspection_date is not None else cur["next_inspection_date"]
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
            # A new result needs a new decision about the certificate.
            "certificate_override_at = CASE WHEN COALESCE(%s, last_result) = last_result THEN certificate_override_at END, "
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
                body.last_result.strip().lower() if body.last_result is not None else None,
                prog_id,
            ),
        ).fetchone()
    record_audit(user["username"], "permits.compliance_update", "recurring_compliance_programs", str(prog_id), f"Updated compliance program #{prog_id}")
    return _row_to_comp_program(row, city_today())


def save_compliance_inspection(prog_id: int, body: ComplianceRecordInspectionIn, user: dict) -> dict:
    """Record an inspection result and set the next date."""
    res = body.result.strip().lower()
    if res not in ("passed", "failed", "conditional"):
        raise HTTPException(status_code=400, detail="Result must be passed, failed, or conditional")
    given_d = parse_optional_date(body.inspected_date, "Inspection date must be YYYY-MM-DD")
    with pool.connection() as conn:
        insp_d = given_d or city_today(conn)
        cur = conn.execute(
            sql.SQL("SELECT {} FROM recurring_compliance_programs WHERE id = %s").format(sql.SQL(_COMP_COLS)),
            (prog_id,),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Compliance program not found")
        cycle_months = cur["cycle_months"] or 12
        next_d = add_months(insp_d, max(1, cycle_months)) if res == "passed" else (insp_d + timedelta(days=30))
        next_status = "active" if res == "passed" else ("non_compliant" if res == "failed" else cur["status"])
        cert_no = cur["certificate_number"] or (f"CMP-{insp_d.year}-{prog_id:04d}" if res == "passed" else "")
        notes_val = body.notes.strip() if body.notes.strip() else cur["notes"]
        row = conn.execute(
            "UPDATE recurring_compliance_programs SET "
            "last_inspected_date = %s, next_inspection_date = %s, last_result = %s, "
            "inspector = %s, status = %s, certificate_number = %s, notes = %s, "
            "certificate_override_at = NULL, updated_at = now() "
            f"WHERE id = %s RETURNING {_COMP_COLS}",
            (insp_d, next_d, res, body.inspector.strip() or user["username"], next_status, cert_no, notes_val, prog_id),
        ).fetchone()
    record_audit(user["username"], "permits.compliance_inspect", "recurring_compliance_programs", str(prog_id), f"Program #{prog_id} -> {res}")
    return _row_to_comp_program(row, city_today())


@router.post("/compliance-programs/{prog_id}/record-inspection")
def record_compliance_inspection(
    prog_id: int,
    body: ComplianceRecordInspectionIn,
    user: dict = Depends(require_permission("permits.manage")),
):
    return save_compliance_inspection(prog_id, body, user)


def qr_verification_html(label: str, verify_url: str, *, alt: str = "") -> str:
    """Box with a QR code that opens the public page about this record. Flex, not a table, so it is not announced as a data table."""

    qr_img = qr_img_html(verify_url, alt or f"QR code: verify {label} at {verify_url}")
    return (
        '<div style="margin:16pt 0 8pt;background:#f8fafc;border:0.5pt solid #cbd5e1;padding:6pt 8pt;'
        'display:flex;justify-content:space-between;align-items:center;gap:12pt;">'
        '<div style="font-size:8.5pt;min-width:0;overflow-wrap:anywhere;">'
        '<h2 style="margin:0;border:none;padding:0;font-size:8.5pt;color:inherit;">Official Verification</h2>'
        f"{esc(label)}<br/>"
        f"Authorized Official: {blank('14em')}<br/>"
        f"Verify: {esc(verify_url)}"
        "</div>"
        f"{qr_img}"
        "</div>"
    )


_NOT_PASSED_TEXT = (
    "The city issued this certificate although the property does not have a passing result from its latest inspection. "
    "It does not say that the property passed inspection or meets municipal ordinances."
)


def _has_passed(p: dict | Row) -> bool:
    return p["last_result"] == "passed" and p["status"] != "non_compliant"


def _render_certificate_pdf(p: dict, letterhead: str, check_url: str, other_format: str = "") -> bytes:
    """Build the tagged PDF certificate for one compliance program row."""
    cert_num = p["certificate_number"] or f"PROG-{p['id']}"
    tbl_rows = [
        ("Program Type", p["program_type"]),
        ("Property Address", p["property_address"]),
        ("Parcel ID / Units", f"{p['parcel_id'] or 'Not recorded'} / {p['unit_count']} unit(s)"),
        ("Property Owner", p["owner_name"] or "Not recorded"),
        ("Local Agent", agent_text(p["local_agent_name"], p["local_agent_phone"])),
        ("Last Inspection", last_inspection_text(day_text(p["last_inspected_date"]), p["last_result"])),
        ("Inspector", p["inspector"] or "Not recorded"),
        ("Next Inspection Due", day_text(p["next_inspection_date"]) or "No date set"),
        ("Status", p["status"].replace("_", " ").title()),
    ]
    verify_label = f"Compliance Certificate {cert_num} — {p['property_address']}"
    body = (
        f"{letterhead}<h1>Certificate of Compliance — {esc(p['program_type'].upper())}</h1>"
        f'<p class="meta">Certificate Number: <strong>{esc(cert_num)}</strong></p>'
        f"{'' if _has_passed(p) else f'<p>{esc(_NOT_PASSED_TEXT)}</p>'}"
        f"{kv_table_html(tbl_rows, caption='Compliance Program Details')}"
        f"{qr_verification_html(verify_label, check_url) if check_url else ''}{other_format}"
    )
    return render_pdf_ua(f"Compliance Certificate {cert_num}", body)


@router.post("/compliance-programs/{prog_id}/certificate")
def issue_compliance_certificate_without_passing(
    prog_id: int, body: CertificateOverrideIn, admin: dict = Depends(require_admin),
):
    """Let the certificate be printed although the property has not passed. The reason goes in the audit log."""
    with pool.connection() as conn:
        cur = conn.execute(
            sql.SQL("SELECT {} FROM recurring_compliance_programs WHERE id = %s FOR UPDATE").format(sql.SQL(_COMP_COLS)),
            (prog_id,),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Compliance program not found")
        if _has_passed(cur):
            raise HTTPException(status_code=409, detail="This property has passed. Open the certificate; no reason is needed.")
        number = cur["certificate_number"] or f"CMP-{city_today(conn).year}-{prog_id:04d}"
        row = conn.execute(
            "UPDATE recurring_compliance_programs SET certificate_number = %s, certificate_override_reason = %s, "
            "certificate_override_by = %s, certificate_override_at = now(), updated_at = now() "
            f"WHERE id = %s RETURNING {_COMP_COLS}",
            (number, body.reason, admin["username"], prog_id),
        ).fetchone()
        record_audit(
            admin["username"], "permits.compliance_certificate_override", "recurring_compliance_programs", str(prog_id),
            f"Issued compliance certificate {number} for {cur['property_address']} without a passed inspection. Reason: {body.reason}",
            conn=conn,
        )
        return _row_to_comp_program(row, city_today(conn))


@router.get("/compliance-programs/{prog_id}/certificate")
def get_compliance_certificate_pdf(
    prog_id: int,
    _: dict = Depends(require_permission("permits.manage")),
):

    with pool.connection() as conn:
        row = conn.execute(
            sql.SQL("SELECT {} FROM recurring_compliance_programs WHERE id = %s").format(sql.SQL(_COMP_COLS)),
            (prog_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Compliance program not found")
        if not _has_passed(row) and not row["certificate_override_at"]:
            raise HTTPException(
                status_code=400,
                detail="The property must pass its inspection before it gets a Certificate of Compliance. An administrator can issue one with a reason.",
            )
        letterhead, other_format = letterhead_html(conn), other_format_html(conn)
        check_url = verify_url(conn, "recurring_compliance_programs", prog_id, tenancy.resolve_tenant_base_url())
    pdf_bytes = _render_certificate_pdf(_row_to_comp_program(row, city_today()), letterhead, check_url, other_format)
    return Response(
        content=pdf_bytes, media_type="application/pdf",
        headers={
            "Content-Disposition": named_for_title(pdf_bytes, f"compliance-{prog_id}"),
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
    record_audit(user["username"], "permits.compliance_delete", "recurring_compliance_programs", str(prog_id), f"Deleted compliance program #{prog_id}: {row['property_address']}")
    return {"deleted": True, "id": prog_id}




def _address_match_pattern(address: str) -> str:
    """Case-insensitive regex for one address, with or without a unit or city after it.

    "12 Cedar Lane" matches "12 Cedar Lane, Unit 2" but not "312 Cedar Lane" or "12 Cedar Lane North".
    """
    words = r"\s+".join(re.escape(w) for w in address.split())
    return rf"^\s*{words}\.?\s*($|[,#(;]|(apt|apartment|unit|suite|ste|bldg|building|lot|fl|floor|rm|room)[.\s])"


@router.get("/parcels/profile")
def get_property_profile(  # noqa: C901
    parcel_id: Annotated[str, Query(max_length=500)] = "",
    address: Annotated[str, Query(max_length=500)] = "",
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

        eff_pid = pid or (parcel_row["parcel_id"] if parcel_row else "")
        eff_addr = addr or (parcel_row["address"] if parcel_row else "")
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

        permit_ids = [r["id"] for r in permits_rows]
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
        ).fetchall() if comp_clauses and is_feature_enabled("licensing", "compliance_programs") else []

        code_cases: list[dict] = []
        cases = find_offer(CodeCases) if eff_addr_re and has_permission(user, "complaints.manage") else None
        if cases:
            try:
                for case in cases.at_address(conn, eff_addr_re):
                    code_cases.append({
                        "id": case.id,
                        "complaint_number": case.complaint_number,
                        "subject_property_address": case.subject_property_address,
                        "ordinance_section": case.ordinance_section,
                        "status": case.status,
                        "enforcement_stage": case.enforcement_stage or "intake",
                        "nov_compliance_deadline": case.nov_compliance_deadline,
                        "reinspection_date": case.reinspection_date,
                        "citation_amount": format_cents(case.citation_amount_cents),
                        "conduct_description": case.conduct_description,
                        "created_at": case.created_at.isoformat(),
                    })
            except Exception:
                logger.warning("Could not read related complaints", exc_info=True)

        surveys_list: list[dict] = []
        if parcel_row:
            s_rows = conn.execute(
                "SELECT ps.id, ps.property_id, ps.permit_id, p.permit_number, ps.survey_type, "
                "       ps.survey_date, ps.surveyor_name, ps.filename, ps.notes, ps.uploaded_by, ps.created_at "
                "FROM property_surveys ps "
                "LEFT JOIN permits p ON p.id = ps.permit_id "
                "WHERE ps.property_id = %s "
                f"ORDER BY COALESCE(ps.survey_date, (ps.created_at AT TIME ZONE {CITY_TIMEZONE_SQL})::date) DESC, ps.id DESC",
                (parcel_row["id"],),
            ).fetchall()
            for sr in s_rows:
                surveys_list.append({
                    "id": sr["id"],
                    "property_id": sr["property_id"],
                    "permit_id": sr["permit_id"],
                    "permit_number": sr["permit_number"] or "",
                    "survey_type": sr["survey_type"] or "other",
                    "survey_date": sr["survey_date"].isoformat() if sr["survey_date"] else None,
                    "surveyor_name": sr["surveyor_name"] or "",
                    "filename": sr["filename"] or "",
                    "notes": sr["notes"] or "",
                    "uploaded_by": sr["uploaded_by"] or "",
                    "created_at": sr["created_at"].isoformat() if sr["created_at"] else None,
                })

    return {
        "parcel": (
            {
                "id": parcel_row["id"],
                "parcel_id": parcel_row["parcel_id"],
                "address": parcel_row["address"],
                "building_name": parcel_row["building_name"],
                "suite_name": parcel_row["suite_name"],
                "owner_name": parcel_row["owner_name"],
                "lot": parcel_row["lot"],
                "block": parcel_row["block"],
                "section": parcel_row["section"],
                "notes": parcel_row["notes"],
                "zoning_district": parcel_row["zoning_district"] or "",
                "latitude": parcel_row["latitude"],
                "longitude": parcel_row["longitude"],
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
                "id": r["id"],
                "permit_number": r["permit_number"],
                "permit_type_name": r["permit_type_name"],
                "permit_use_name": r["permit_use_name"],
                "status": r["status"],
                "applicant_name": r["applicant_name"],
                "contractor_name": r["contractor_name"],
                "contractor_license": r["contractor_license"],
                "property_address": r["property_address"],
                "parcel_id": r["parcel_id"],
                "estimated_value": r["estimated_value"],
                "fee_amount": r["fee_amount"],
                "payment_status": r["payment_status"],
                "created_at": r["created_at"].isoformat() if r["created_at"] else None,
                "issued_at": r["issued_at"].isoformat() if r["issued_at"] else None,
            }
            for r in permits_rows
        ],
        "surveys": surveys_list,
        "inspections": [
            {
                "id": r["id"],
                "permit_id": r["permit_id"],
                "permit_number": r["permit_number"],
                "inspection_type": r["inspection_type"],
                "scheduled_date": r["scheduled_date"],
                "inspector": r["inspector"],
                "result": r["result"],
                "notes": r["notes"],
                "completed_at": r["completed_at"].isoformat() if r["completed_at"] else None,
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
    """Send renewal reminder emails to contractors whose license, COI, or bond expires within 30 days or is expired.

    A registration that waits for review gets none: nobody at the city has looked at it yet.
    """
    require_not_demo_mode("Sending contractor renewal reminders")

    if rate_limit.is_rate_limiting_enabled():
        tenant = (tenancy.get_current_tenant_slug() or "default").lower().strip()
        allowed, _, _ = rate_limit.rate_limiter.check("permits_contractor_reminders", tenant, 1, 300)
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail="Contractor renewal reminders were recently sent. Please wait a few minutes before retrying.",
            )
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL("SELECT {} FROM contractor_licenses WHERE status <> 'pending'").format(sql.SQL(_CONTRACTOR_COLS))
        ).fetchall()
    today = city_today()
    ctrs = [row_to_contractor(r, today) for r in rows]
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
    """Remind agents of inspections, and of reinspections after a failed one, that are overdue or due within 30 days."""
    require_not_demo_mode("Sending compliance program reminders")

    if rate_limit.is_rate_limiting_enabled():
        tenant = (tenancy.get_current_tenant_slug() or "default").lower().strip()
        allowed, _, _ = rate_limit.rate_limiter.check("permits_compliance_reminders", tenant, 1, 300)
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail="Compliance program reminders were recently sent. Please wait a few minutes before retrying.",
            )
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL("SELECT {} FROM recurring_compliance_programs WHERE status IN ('active', 'non_compliant')").format(
                sql.SQL(_COMP_COLS)
            )
        ).fetchall()
    today = city_today()
    progs = [_row_to_comp_program(r, today) for r in rows]
    sent: list[str] = []
    skipped = 0
    for p in progs:
        days = p["days_until_due"]
        if days is None or days > 30:
            continue
        kind = "reinspection" if p["status"] == "non_compliant" else "inspection"
        email = (p.get("local_agent_email") or "").strip()
        if not email:
            skipped += 1
            continue
        send_direct_email(
            [email],
            f"[DocketHall] {p['program_type']} {kind.capitalize()} Due — {p['property_address']}",
            f"Hello {p['local_agent_name'] or p['owner_name'] or 'Property Representative'},\n\n"
            f"This is a reminder that your {p['program_type']} compliance {kind} for {p['property_address']} "
            f"is {'overdue' if days < 0 else 'due soon'} (Due Date: {p['next_inspection_date'] or 'TBD'}).\n\n"
            f"Please contact City Hall to schedule your {kind}.",
            link_path="/directory",
            request=request,
        )
        sent.append(email)
    record_audit(user["username"], "permits.compliance_reminders", "recurring_compliance_programs", "bulk", f"Sent {len(sent)} compliance reminder(s)")
    return {"sent_count": len(sent), "skipped_count": skipped, "recipients": sent}


def build_operational_report(conn: Conn, *, include_code_enforcement: bool = True) -> dict:  # noqa: C901, PLR0912, PLR0915
    p_rows = conn.execute(
        "SELECT id, status, permit_type_name, estimated_value, created_at, issued_at, planning_data "
        "FROM permits ORDER BY id ASC"
    ).fetchall()
    by_status: dict[str, int] = {}
    by_type: dict[str, int] = {}
    by_month: dict[str, dict[str, Any]] = {}
    turnaround_days: list[float] = []
    total_est_value = 0.0
    stat_overdue = 0
    stat_warning = 0
    today = city_today(conn)
    tz = city_timezone(conn)

    for pr in p_rows:
        st = pr["status"] or "submitted"
        by_status[st] = by_status.get(st, 0) + 1
        pt = pr["permit_type_name"] or "Other"
        by_type[pt] = by_type.get(pt, 0) + 1
        val = parse_estimate_dollars(pr["estimated_value"])
        total_est_value += val
        if pr["created_at"]:
            ym = pr["created_at"].astimezone(tz).strftime("%Y-%m")
            bucket = by_month.setdefault(ym, {"month": ym, "count": 0, "estimated_value": 0.0})
            bucket["count"] += 1
            bucket["estimated_value"] += val
        if pr["created_at"] and pr["issued_at"]:
            turnaround_days.append(max(0.0, (pr["issued_at"] - pr["created_at"]).total_seconds() / 86400.0))
        sc = compute_statutory_clock(pr["planning_data"] if isinstance(pr["planning_data"], dict) else {}, st, today)
        if sc["urgency"] == "overdue":
            stat_overdue += 1
        elif sc["urgency"] == "warning":
            stat_warning += 1

    # Per permit, so that a waived fee is not outstanding and an overpayment does not hide another balance.
    ledgers: dict[int, list[Row]] = {}
    for entry in conn.execute(
        "SELECT permit_id, entry_type, amount_cents, status FROM permit_fee_entries ORDER BY id"
    ).fetchall():
        ledgers.setdefault(entry["permit_id"], []).append(entry)
    revenue: dict[str, int] = dict.fromkeys(compute_permit_ledger_cents([]), 0)
    for entries in ledgers.values():
        for key, cents in compute_permit_ledger_cents(entries).items():
            revenue[key] += cents

    insp_rows = conn.execute("SELECT result, COUNT(*) AS n FROM permit_inspections GROUP BY result").fetchall()
    insp_by_result = {r["result"]: int(r["n"]) for r in insp_rows}

    ctr_rows = conn.execute(
        sql.SQL("SELECT {} FROM contractor_licenses").format(sql.SQL(_CONTRACTOR_COLS))
    ).fetchall()
    ctrs = [row_to_contractor(r, today) for r in ctr_rows]

    comp_rows = conn.execute(
        sql.SQL("SELECT {} FROM recurring_compliance_programs").format(sql.SQL(_COMP_COLS))
    ).fetchall()
    comps = [_row_to_comp_program(r, today) for r in comp_rows]

    code_enf = {"total": 0, "open": 0, "overdue": 0}
    cases = find_offer(CodeCases) if include_code_enforcement else None
    if cases:
        try:
            code_enf = cases.totals(conn, today)._asdict()
        except Exception:
            logger.debug("Code enforcement summary skipped in operational report", exc_info=True)

    return {
        "permits": {
            "total": len(p_rows),
            "open": sum(v for k, v in by_status.items() if k not in ("issued", "denied", "closed")),
            "issued": by_status.get("issued", 0) + by_status.get("closed", 0),
            "avg_turnaround_days": round(sum(turnaround_days) / len(turnaround_days), 1) if turnaround_days else None,
            "total_estimated_value": round(total_est_value, 2),
            "by_status": [{"status": k, "count": v} for k, v in sorted(by_status.items())],
            "by_type": [{"type": k, "count": v} for k, v in sorted(by_type.items(), key=lambda x: -x[1])],
            "by_month": [by_month[k] for k in sorted(by_month.keys())[-12:]],
            "statutory_overdue": stat_overdue,
            "statutory_warning": stat_warning,
        },
        "revenue": revenue,
        "inspections": {
            "scheduled": insp_by_result.get("scheduled", 0),
            "passed": insp_by_result.get("passed", 0),
            "failed": insp_by_result.get("failed", 0),
            "partial": insp_by_result.get("partial", 0),
        },
        "contractors": {
            "total": len(ctrs),
            "compliant": sum(1 for c in ctrs if c["compliant"]),
            "blocked": sum(1 for c in ctrs if not c["compliant"]),
            "expiring_soon": sum(1 for c in ctrs if c["expiring_soon"]),
        },
        "compliance_programs": {
            "total": len(comps),
            "overdue": sum(1 for c in comps if c["due_status"] == "overdue"),
            "due_soon": sum(1 for c in comps if c["due_status"] == "due_soon"),
            "ok": sum(1 for c in comps if c["due_status"] == "ok"),
        },
        "code_enforcement": code_enf,
    }


def run_daily_compliance_digest(
    request: Request | None = None,
    *,
    include_code_enforcement: bool = True,
) -> dict:
    if is_demo_mode() or not is_module_enabled("permits"):
        return {"sent": False, "items": 0}
    with pool.connection() as conn:
        rep = build_operational_report(conn, include_code_enforcement=include_code_enforcement)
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

    if rate_limit.is_rate_limiting_enabled():
        tenant = (tenancy.get_current_tenant_slug() or "default").lower().strip()
        allowed, _, _ = rate_limit.rate_limiter.check("permits_daily_digest", tenant, 1, 300)
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail="Daily compliance digest was recently sent. Please wait a few minutes before retrying.",
            )
    can_ce = has_permission(user, "complaints.manage")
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
            if pr["parcel_id"]:
                p_counts[pr["parcel_id"].lower()] = p_counts.get(pr["parcel_id"].lower(), 0) + 1
            if pr["property_address"]:
                p_counts[pr["property_address"].lower()] = p_counts.get(pr["property_address"].lower(), 0) + 1
        ce_counts: dict[str, int] = {}
        cases = find_offer(CodeCases) if has_permission(user, "complaints.manage") else None
        if cases:
            try:
                ce_counts = cases.open_by_address(conn)
            except Exception:
                logger.warning("Could not count open complaints by address", exc_info=True)
    out = []
    for r in rows:
        pid = r["parcel_id"] or ""
        addr = r["address"] or ""
        out.append({
            "id": r["id"],
            "parcel_id": pid,
            "address": addr,
            "owner_name": r["owner_name"] or "",
            "zoning_district": r["zoning_district"] or "",
            "latitude": r["latitude"],
            "longitude": r["longitude"],
            "active_permits": p_counts.get(pid.lower(), 0) or p_counts.get(addr.lower(), 0),
            "open_code_cases": ce_counts.get(addr.lower(), 0),
        })
    return out


@router.get("/link-candidates")
def list_link_candidates(
    q: Annotated[str, Query(max_length=200)] = "",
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
            "id": r["id"],
            "permit_number": r["permit_number"],
            "permit_type_name": r["permit_type_name"],
            "permit_use_name": r["permit_use_name"],
            "property_address": r["property_address"],
            "project_name": r["project_name"],
            "status": r["status"],
        }
        for r in rows
    ]
