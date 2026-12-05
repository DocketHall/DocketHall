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
from datetime import date, datetime, timedelta, timezone
import csv
import hashlib
import io
import json
import logging
import os
import re
from typing import Any, Literal
import uuid
from xml.sax.saxutils import escape as _xml_escape

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..agendas import _bucket, _remove_storage_objects, _storage
from ..audit import record_audit
from ..auth import has_permission, require_permission
from ..csv_utils import safe_csv_writer
from ..db import pool
from ..integrations import send_direct_email, send_notification_email
from ..registry import require_public_card_enabled
from ..tenancy import tenant_object_key
from .models import *  # noqa: F401,F403
from .models import (
    _clean_checklist,
    _clean_custom_data,
    _clean_custom_fields,
    _clean_required_fields,
    _default_checklist_for,
    _validate_custom_data,
)
from .schema import (
    INSPECTION_RESULTS,
    PAYMENT_STATUSES,
    PERMIT_STATUSES,
    WORKFLOW_STATUSES,
    _DEFAULT_PORTAL_SETTINGS,
)

MAX_PERMIT_DOC_BYTES = int(os.environ.get("MAX_PERMIT_DOC_BYTES", str(50 * 1024 * 1024)))
logger = logging.getLogger(__name__)
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
from .helpers import *  # noqa: F401,F403
from .helpers import (
    _CONTRACTOR_COLS,
    _PERMIT_COLS,
    _check_permit_access,
    _compute_statutory_clock,
    _get_permit_or_404,
    _hydrate_permits,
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


def _row_to_comp_program(r) -> dict:
    today = date.today()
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
            f"SELECT {_COMP_COLS} FROM recurring_compliance_programs "
            "WHERE (%s = '' OR program_type = %s) "
            "AND (%s = '' OR status = %s) "
            "AND (%s = '%%' OR property_address ILIKE %s OR owner_name ILIKE %s OR local_agent_name ILIKE %s OR parcel_id ILIKE %s OR certificate_number ILIKE %s) "
            "ORDER BY next_inspection_date ASC NULLS LAST, id DESC",
            (pt, pt, st, st, ql, ql, ql, ql, ql, ql),
        ).fetchall()
    return [_row_to_comp_program(r) for r in rows]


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
    record_audit(user["username"], "permits.compliance_create", f"{body.program_type}: {addr}")
    return _row_to_comp_program(row)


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
        cur = conn.execute(f"SELECT {_COMP_COLS} FROM recurring_compliance_programs WHERE id = %s", (prog_id,)).fetchone()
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
    record_audit(user["username"], "permits.compliance_update", f"Updated compliance program #{prog_id}")
    return _row_to_comp_program(row)


@router.post("/compliance-programs/{prog_id}/record-inspection")
def record_compliance_inspection(
    prog_id: int,
    body: ComplianceRecordInspectionIn,
    user: dict = Depends(require_permission("permits.manage")),
):
    res = body.result.strip().lower()
    if res not in ("passed", "failed", "conditional"):
        raise HTTPException(status_code=400, detail="Result must be passed, failed, or conditional")
    insp_d = _parse_optional_date(body.inspected_date, "Inspection date") or date.today()
    with pool.connection() as conn:
        cur = conn.execute(f"SELECT {_COMP_COLS} FROM recurring_compliance_programs WHERE id = %s", (prog_id,)).fetchone()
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
    record_audit(user["username"], "permits.compliance_inspect", f"Program #{prog_id} -> {res}")
    return _row_to_comp_program(row)


def _qr_verification_block(label: str, verify_url: str, styles) -> list:
    from reportlab.graphics.barcode import qr as _rl_qr
    from reportlab.graphics.shapes import Drawing
    w = _rl_qr.QrCodeWidget(verify_url)
    b = w.getBounds()
    bw = max(1.0, b[2] - b[0])
    bh = max(1.0, b[3] - b[1])
    d = Drawing(64, 64, transform=[64.0 / bw, 0, 0, 64.0 / bh, 0, 0])
    d.add(w)
    tbl = Table(
        [[
            Paragraph(
                f"<b>Official Verification</b><br/>{_xml_escape(label)}<br/>"
                f"Authorized Official: ___________________________<br/>"
                f"Verify: {_xml_escape(verify_url)}",
                styles["Normal"],
            ),
            d,
        ]],
        colWidths=[420, 80],
    )
    tbl.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 8),
    ]))
    return [Spacer(1, 16), tbl]


@router.get("/compliance-programs/{prog_id}/certificate")
def get_compliance_certificate_pdf(
    prog_id: int,
    _: dict = Depends(require_permission("permits.manage")),
):
    with pool.connection() as conn:
        row = conn.execute(f"SELECT {_COMP_COLS} FROM recurring_compliance_programs WHERE id = %s", (prog_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Compliance program not found")
    p = _row_to_comp_program(row)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=54, rightMargin=54, topMargin=54, bottomMargin=54)
    styles = getSampleStyleSheet()
    cert_num = p["certificate_number"] or f"PROG-{p['id']}"
    story = [
        Paragraph(f"<b>CERTIFICATE OF COMPLIANCE — {_xml_escape(p['program_type'].upper())}</b>", styles["Title"]),
        Paragraph(f"Certificate Number: <b>{_xml_escape(cert_num)}</b>", styles["Normal"]),
        Spacer(1, 12),
    ]
    tbl_rows = [
        ["Program Type", p["program_type"]],
        ["Property Address", p["property_address"]],
        ["Parcel ID / Units", f"{p['parcel_id'] or '—'} / {p['unit_count']} unit(s)"],
        ["Property Owner", p["owner_name"] or "—"],
        ["Local Agent", f"{p['local_agent_name'] or '—'} ({p['local_agent_phone'] or '—'})"],
        ["Last Inspection", f"{p['last_inspected_date'] or '—'} ({p['last_result'].title()})"],
        ["Inspector", p["inspector"] or "—"],
        ["Next Inspection Due", p["next_inspection_date"] or "—"],
        ["Status", p["status"].replace("_", " ").title()],
    ]
    tbl = Table(tbl_rows, colWidths=[150, 350])
    tbl.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eef2f6")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(tbl)
    base_url = (os.environ.get("APP_BASE_URL") or "").strip().rstrip("/")
    verify_url = f"{base_url}/app/compliance-programs" if base_url else "/app/compliance-programs"
    story.extend(_qr_verification_block(f"Compliance Certificate {cert_num} — {p['property_address']}", verify_url, styles))
    doc.build(story)
    return Response(
        content=buf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="compliance-{p["id"]}.pdf"'},
    )


@router.delete("/compliance-programs/{prog_id}")
def delete_compliance_program(prog_id: int, user: dict = Depends(require_permission("permits.manage"))):
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM recurring_compliance_programs WHERE id = %s RETURNING id, property_address",
            (prog_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Compliance program not found")
    record_audit(user["username"], "permits.compliance_delete", f"Deleted compliance program #{prog_id}: {row[1]}")
    return {"deleted": True, "id": prog_id}


def _parse_money_dollars(raw: str) -> float:
    cleaned = re.sub(r"[^0-9.]", "", str(raw or ""))
    if not cleaned:
        return 0.0
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def _build_operational_report(conn) -> dict:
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

    for pr in p_rows:
        st = pr[1] or "submitted"
        by_status[st] = by_status.get(st, 0) + 1
        pt = pr[2] or "Other"
        by_type[pt] = by_type.get(pt, 0) + 1
        val = _parse_money_dollars(pr[3])
        total_est_value += val
        if pr[4]:
            ym = pr[4].strftime("%Y-%m")
            bucket = by_month.setdefault(ym, {"month": ym, "count": 0, "estimated_value": 0.0})
            bucket["count"] += 1
            bucket["estimated_value"] += val
        if pr[4] and pr[5]:
            turnaround_days.append(max(0.0, (pr[5] - pr[4]).total_seconds() / 86400.0))
        sc = _compute_statutory_clock(pr[6] if isinstance(pr[6], dict) else {}, st)
        if sc["urgency"] == "overdue":
            stat_overdue += 1
        elif sc["urgency"] == "warning":
            stat_warning += 1

    fee_rows = conn.execute("SELECT entry_type, amount_cents FROM permit_fee_entries").fetchall()
    fees_assessed = sum(r[1] for r in fee_rows if r[0] == "fee")
    waivers = sum(r[1] for r in fee_rows if r[0] == "waiver")
    payments = sum(r[1] for r in fee_rows if r[0] == "payment")
    escrow_dep = sum(r[1] for r in fee_rows if r[0] == "escrow_deposit")
    escrow_ref = sum(r[1] for r in fee_rows if r[0] == "escrow_refund")

    insp_rows = conn.execute("SELECT result, COUNT(*) FROM permit_inspections GROUP BY result").fetchall()
    insp_by_result = {r[0]: int(r[1]) for r in insp_rows}

    ctr_rows = conn.execute(f"SELECT {_CONTRACTOR_COLS} FROM contractor_licenses").fetchall()
    ctrs = [_row_to_contractor(r) for r in ctr_rows]

    comp_rows = conn.execute(f"SELECT {_COMP_COLS} FROM recurring_compliance_programs").fetchall()
    comps = [_row_to_comp_program(r) for r in comp_rows]

    code_enf = {"total": 0, "open": 0, "overdue": 0}
    try:
        today_s = date.today().isoformat()
        ce_rows = conn.execute(
            "SELECT status, nov_compliance_deadline, reinspection_date FROM complaints"
        ).fetchall()
        code_enf["total"] = len(ce_rows)
        for cr in ce_rows:
            if cr[0] not in ("resolved", "dismissed"):
                code_enf["open"] += 1
                if (cr[1] and cr[1] < today_s) or (cr[2] and cr[2] < today_s):
                    code_enf["overdue"] += 1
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
        "revenue": {
            "fees_assessed_cents": fees_assessed,
            "waivers_cents": waivers,
            "payments_cents": payments,
            "balance_due_cents": max(0, fees_assessed - waivers - payments),
            "escrow_deposited_cents": escrow_dep,
            "escrow_refunded_cents": escrow_ref,
            "escrow_held_cents": max(0, escrow_dep - escrow_ref),
        },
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


@router.get("/reports/summary")
def get_operational_report(_: dict = Depends(require_permission("permits.manage"))):
    with pool.connection() as conn:
        return _build_operational_report(conn)


@router.get("/reports/summary.csv")
def export_operational_report_csv(_: dict = Depends(require_permission("permits.manage"))):
    with pool.connection() as conn:
        rep = _build_operational_report(conn)
    buf = io.StringIO()
    w = safe_csv_writer(buf)
    w.writerow(["Category", "Metric", "Value"])
    p = rep["permits"]
    w.writerow(["Permits", "Total Permits", p["total"]])
    w.writerow(["Permits", "Open Permits", p["open"]])
    w.writerow(["Permits", "Issued / Closed Permits", p["issued"]])
    w.writerow(["Permits", "Avg Turnaround (Days)", p["avg_turnaround_days"] if p["avg_turnaround_days"] is not None else ""])
    w.writerow(["Permits", "Total Estimated Valuation ($)", f"{p['total_estimated_value']:.2f}"])
    rv = rep["revenue"]
    w.writerow(["Revenue", "Fees Assessed ($)", f"{rv['fees_assessed_cents'] / 100:.2f}"])
    w.writerow(["Revenue", "Payments Collected ($)", f"{rv['payments_cents'] / 100:.2f}"])
    w.writerow(["Revenue", "Waivers ($)", f"{rv['waivers_cents'] / 100:.2f}"])
    w.writerow(["Revenue", "Balance Due ($)", f"{rv['balance_due_cents'] / 100:.2f}"])
    w.writerow(["Revenue", "Escrow Held ($)", f"{rv['escrow_held_cents'] / 100:.2f}"])
    ins = rep["inspections"]
    w.writerow(["Inspections", "Scheduled", ins["scheduled"]])
    w.writerow(["Inspections", "Passed", ins["passed"]])
    w.writerow(["Inspections", "Failed", ins["failed"]])
    ct = rep["contractors"]
    w.writerow(["Contractors", "Compliant", ct["compliant"]])
    w.writerow(["Contractors", "Blocked / Non-Compliant", ct["blocked"]])
    cp = rep["compliance_programs"]
    w.writerow(["Recurring Compliance", "Overdue", cp["overdue"]])
    w.writerow(["Recurring Compliance", "Due <= 30d", cp["due_soon"]])
    ce = rep["code_enforcement"]
    w.writerow(["Code Enforcement", "Open Cases", ce["open"]])
    w.writerow(["Code Enforcement", "Overdue Deadlines", ce["overdue"]])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="civicdesk-operational-report.csv"'},
    )


def _parse_money_val(raw: str | None) -> float:
    txt = str(raw or "").strip().replace("$", "").replace(",", "")
    if not txt or txt.upper() in ("N/A", "NA", "NONE", "-"):
        return 0.0
    m = re.search(r"-?\d+(?:\.\d+)?", txt)
    return float(m.group(0)) if m else 0.0


DEFAULT_LEDGER_CONFIG = {
    "city_fee_split": 0.75,
    "plan_check_split": 0.75,
    "surcharge_rate": 0.0005,
    "include_valuation": True,
    "include_city_fee_split": True,
    "include_plan_check": True,
    "include_plan_check_split": True,
    "include_surcharge": True,
    "include_paid": True,
}


class LedgerConfigIn(BaseModel):
    city_fee_split: float = 0.75
    plan_check_split: float = 0.75
    surcharge_rate: float = 0.0005
    include_valuation: bool = True
    include_city_fee_split: bool = True
    include_plan_check: bool = True
    include_plan_check_split: bool = True
    include_surcharge: bool = True
    include_paid: bool = True


def _normalize_ledger_config(raw: dict | None) -> dict:
    src = raw if isinstance(raw, dict) else {}
    def _clamp_float(key: str, default: float, hi: float) -> float:
        try:
            v = float(src.get(key, default))
        except (TypeError, ValueError):
            return default
        return max(0.0, min(hi, v))
    return {
        "city_fee_split": _clamp_float("city_fee_split", 0.75, 1.0),
        "plan_check_split": _clamp_float("plan_check_split", 0.75, 1.0),
        "surcharge_rate": _clamp_float("surcharge_rate", 0.0005, 0.1),
        "include_valuation": bool(src.get("include_valuation", True)),
        "include_city_fee_split": bool(src.get("include_city_fee_split", True)),
        "include_plan_check": bool(src.get("include_plan_check", True)),
        "include_plan_check_split": bool(src.get("include_plan_check_split", True)),
        "include_surcharge": bool(src.get("include_surcharge", True)),
        "include_paid": bool(src.get("include_paid", True)),
    }


def _load_ledger_config(conn) -> dict:
    try:
        row = conn.execute("SELECT ledger_config FROM permit_portal_settings WHERE id = 1").fetchone()
        return _normalize_ledger_config(row[0] if row else None)
    except Exception:
        return dict(DEFAULT_LEDGER_CONFIG)


def _build_doli_report(conn, year: int, quarter: int | None = None) -> dict:
    cfg = _load_ledger_config(conn)
    q = quarter if quarter in (1, 2, 3, 4) else None
    if q:
        start_month = (q - 1) * 3 + 1
        end_month = start_month + 3
        start_date = f"{year:04d}-{start_month:02d}-01"
        if end_month > 12:
            end_date = f"{year + 1:04d}-01-01"
        else:
            end_date = f"{year:04d}-{end_month:02d}-01"
        period_label = f"{year} Q{q}"
    else:
        start_date = f"{year:04d}-01-01"
        end_date = f"{year + 1:04d}-01-01"
        period_label = f"{year} Annual"

    city_title = "DocketHall"
    try:
        brow = conn.execute("SELECT city_title FROM agenda_preferences WHERE id = 1").fetchone()
        if brow and brow[0]:
            city_title = brow[0]
    except Exception:
        logger.debug("Using default city_title for DOLI report", exc_info=True)

    rows = conn.execute(
        """
        SELECT p.id, p.permit_number, p.permit_type_name, p.applicant_name,
               p.contractor_name, p.contractor_license, p.property_address,
               COALESCE(p.issued_at, p.created_at) AS eff_date,
               p.estimated_value, p.fee_amount, p.payment_status
        FROM permits p
        WHERE (p.status IN ('issued', 'closed') OR p.issued_at IS NOT NULL)
          AND COALESCE(p.issued_at, p.created_at) >= %s::timestamptz
          AND COALESCE(p.issued_at, p.created_at) < %s::timestamptz
        ORDER BY COALESCE(p.issued_at, p.created_at) ASC, p.id ASC
        """,
        (start_date, end_date),
    ).fetchall()

    permit_ids = [r[0] for r in rows]
    fees_by_permit: dict[int, list[tuple[str, str, int]]] = {}
    if permit_ids:
        f_rows = conn.execute(
            "SELECT permit_id, entry_type, description, amount_cents "
            "FROM permit_fee_entries WHERE permit_id = ANY(%s) ORDER BY id ASC",
            (permit_ids,),
        ).fetchall()
        for pid, etype, desc, cents in f_rows:
            fees_by_permit.setdefault(pid, []).append((etype or "", desc or "", int(cents or 0)))

    out_rows: list[dict] = []
    tot_val = 0.0
    tot_city_fee = 0.0
    tot_city_75 = 0.0
    tot_plan_ck = 0.0
    tot_plan_75 = 0.0
    tot_surcharge = 0.0
    tot_paid = 0.0

    for r in rows:
        pid, ref, ptype, app_name, cont_name, cont_lic, addr, eff_dt, est_val, fee_amt, pay_st = r
        valuation = round(_parse_money_val(est_val), 2)

        entries = fees_by_permit.get(pid, [])
        city_cents = 0
        plan_cents = 0
        surcharge_cents = 0
        paid_cents = 0
        has_fee_entries = False
        has_surcharge_entry = False

        for etype, desc, cents in entries:
            dl = desc.lower()
            if etype == "payment":
                paid_cents += cents
            elif etype == "fee":
                has_fee_entries = True
                if "plan" in dl and ("check" in dl or "ck" in dl or "review" in dl):
                    plan_cents += cents
                elif "surcharge" in dl or "doli" in dl:
                    surcharge_cents += cents
                    has_surcharge_entry = True
                else:
                    city_cents += cents

        city_fee = round(city_cents / 100.0, 2) if has_fee_entries else round(_parse_money_val(fee_amt), 2)
        plan_ck = round(plan_cents / 100.0, 2)
        if has_surcharge_entry:
            surcharge = round(surcharge_cents / 100.0, 2)
        elif valuation > 0:
            surcharge = round(valuation * cfg["surcharge_rate"], 2)
        else:
            surcharge = 0.0

        city_75 = round(city_fee * cfg["city_fee_split"], 2)
        plan_75 = round(plan_ck * cfg["plan_check_split"], 2)
        if paid_cents > 0:
            paid = round(paid_cents / 100.0, 2)
        elif (pay_st or "").lower() == "paid":
            paid = round(city_fee + plan_ck + surcharge, 2)
        else:
            paid = 0.0

        tot_val += valuation
        tot_city_fee += city_fee
        tot_city_75 += city_75
        tot_plan_ck += plan_ck
        tot_plan_75 += plan_75
        tot_surcharge += surcharge
        tot_paid += paid

        display_name = cont_name.strip() or app_name.strip()
        out_rows.append({
            "permit_number": ref,
            "permit_type": ptype,
            "name": display_name,
            "contractor_name": cont_name.strip(),
            "contractor_license": cont_lic.strip(),
            "project_address": addr.strip(),
            "date_issued": eff_dt.strftime("%Y-%m-%d") if eff_dt else "",
            "valuation": valuation,
            "city_fee": city_fee,
            "city_fee_75": city_75,
            "plan_check_fee": plan_ck,
            "plan_check_fee_75": plan_75,
            "surcharge": surcharge,
            "paid": paid,
        })

    return {
        "city_title": city_title,
        "year": year,
        "quarter": q,
        "period_label": period_label,
        "config": cfg,
        "rows": out_rows,
        "totals": {
            "valuation": round(tot_val, 2),
            "city_fee": round(tot_city_fee, 2),
            "city_fee_75": round(tot_city_75, 2),
            "plan_check_fee": round(tot_plan_ck, 2),
            "plan_check_fee_75": round(tot_plan_75, 2),
            "surcharge": round(tot_surcharge, 2),
            "paid": round(tot_paid, 2),
        },
    }


@router.get("/reports/doli")
def get_doli_report(
    year: int | None = Query(default=None, ge=2000, le=2100),
    quarter: int | None = Query(default=None, ge=0, le=4),
    _: dict = Depends(require_permission("permits.manage")),
):
    """Quarterly or annual MN DOLI permit & contractor ledger report."""
    target_year = year if year is not None else datetime.now(timezone.utc).year
    with pool.connection() as conn:
        return _build_doli_report(conn, target_year, quarter or None)


@router.put("/reports/doli/config")
def update_doli_report_config(
    body: LedgerConfigIn,
    user: dict = Depends(require_permission("permits.manage")),
):
    """Update configurable split ratios, surcharge rate, and columns for the Permit & Contractor ledger."""
    cfg = _normalize_ledger_config(body.model_dump())
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO permit_portal_settings (id, ledger_config, updated_at) "
            "VALUES (1, %s::jsonb, now()) "
            "ON CONFLICT (id) DO UPDATE SET ledger_config = EXCLUDED.ledger_config, updated_at = now()",
            (json.dumps(cfg),),
        )
    record_audit(
        user["username"],
        "permits.ledger_config_updated",
        "permits",
        "doli_config",
        f"Updated Permit & Contractor report config (city_split={cfg['city_fee_split']}, plan_split={cfg['plan_check_split']}, surcharge={cfg['surcharge_rate']})",
    )
    return cfg


@router.get("/reports/doli.csv")
def export_doli_report_csv(
    year: int | None = Query(default=None, ge=2000, le=2100),
    quarter: int | None = Query(default=None, ge=0, le=4),
    _: dict = Depends(require_permission("permits.manage")),
):
    """Export quarterly or annual permit & contractor ledger as CSV."""
    target_year = year if year is not None else datetime.now(timezone.utc).year
    with pool.connection() as conn:
        rep = _build_doli_report(conn, target_year, quarter or None)
    cfg = rep["config"]
    buf = io.StringIO()
    w = safe_csv_writer(buf)
    w.writerow([rep["city_title"], rep["period_label"]])
    headers = [
        "Permit #",
        "Permit Type",
        "Name",
        "Contractor License #",
        "Project Address",
        "Date Issued",
    ]
    if cfg["include_valuation"]:
        headers.append("Valuation")
    headers.append("City Fee")
    if cfg["include_city_fee_split"]:
        headers.append(f"City Fee ({cfg['city_fee_split']:g})")
    if cfg["include_plan_check"]:
        headers.append("Plan Ck.")
        if cfg["include_plan_check_split"]:
            headers.append(f"Plan Ck. ({cfg['plan_check_split']:g})")
    if cfg["include_surcharge"]:
        headers.append("Surcharge")
    if cfg["include_paid"]:
        headers.append("Paid")
    w.writerow(headers)

    for r in rep["rows"]:
        line = [
            r["permit_number"],
            r["permit_type"],
            r["name"],
            r["contractor_license"],
            r["project_address"],
            r["date_issued"],
        ]
        if cfg["include_valuation"]:
            line.append(f"{r['valuation']:.2f}")
        line.append(f"{r['city_fee']:.2f}")
        if cfg["include_city_fee_split"]:
            line.append(f"{r['city_fee_75']:.2f}")
        if cfg["include_plan_check"]:
            line.append(f"{r['plan_check_fee']:.2f}")
            if cfg["include_plan_check_split"]:
                line.append(f"{r['plan_check_fee_75']:.2f}")
        if cfg["include_surcharge"]:
            line.append(f"{r['surcharge']:.2f}")
        if cfg["include_paid"]:
            line.append(f"{r['paid']:.2f}")
        w.writerow(line)

    t = rep["totals"]
    tot_line = ["Totals", "", "", "", "", ""]
    if cfg["include_valuation"]:
        tot_line.append(f"{t['valuation']:.2f}")
    tot_line.append(f"{t['city_fee']:.2f}")
    if cfg["include_city_fee_split"]:
        tot_line.append(f"{t['city_fee_75']:.2f}")
    if cfg["include_plan_check"]:
        tot_line.append(f"{t['plan_check_fee']:.2f}")
        if cfg["include_plan_check_split"]:
            tot_line.append(f"{t['plan_check_fee_75']:.2f}")
    if cfg["include_surcharge"]:
        tot_line.append(f"{t['surcharge']:.2f}")
    if cfg["include_paid"]:
        tot_line.append(f"{t['paid']:.2f}")
    w.writerow(tot_line)
    q_suffix = f"Q{rep['quarter']}" if rep["quarter"] else "annual"
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="doli-permits-{year}-{q_suffix}.csv"'},
    )


@router.get("/parcels/profile")
def get_property_profile(
    parcel_id: str = "",
    address: str = "",
    _: dict = Depends(require_permission("permits.manage")),
):
    """Unified Property & Parcel Profile linking Permits, Inspections, Compliance Programs, and Code Enforcement."""
    pid = parcel_id.strip()
    addr = address.strip()
    if not pid and not addr:
        raise HTTPException(status_code=400, detail="Provide parcel_id or address")

    addr_like = f"%{addr}%" if addr else ""
    with pool.connection() as conn:
        parcel_row = None
        if pid:
            parcel_row = conn.execute(
                "SELECT id, parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes "
                "FROM permit_parcels WHERE LOWER(parcel_id) = LOWER(%s) LIMIT 1",
                (pid,),
            ).fetchone()
        if not parcel_row and addr:
            parcel_row = conn.execute(
                "SELECT id, parcel_id, address, building_name, suite_name, owner_name, lot, block, section, notes "
                "FROM permit_parcels WHERE address ILIKE %s ORDER BY id ASC LIMIT 1",
                (addr_like,),
            ).fetchone()

        eff_pid = pid or (parcel_row[1] if parcel_row else "")
        eff_addr = addr or (parcel_row[2] if parcel_row else "")
        eff_addr_like = f"%{eff_addr}%" if eff_addr else ""

        p_clauses = []
        p_params: list = []
        if eff_pid:
            p_clauses.append("LOWER(parcel_id) = LOWER(%s)")
            p_params.append(eff_pid)
        if eff_addr_like:
            p_clauses.append("property_address ILIKE %s")
            p_params.append(eff_addr_like)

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
            comp_clauses.append("LOWER(parcel_id) = LOWER(%s)")
            comp_params.append(eff_pid)
        if eff_addr_like:
            comp_clauses.append("property_address ILIKE %s")
            comp_params.append(eff_addr_like)
        comp_rows = conn.execute(
            f"SELECT {_COMP_COLS} FROM recurring_compliance_programs "
            f"WHERE ({' OR '.join(comp_clauses)}) ORDER BY id DESC",
            comp_params,
        ).fetchall() if comp_clauses else []

        code_cases: list[dict] = []
        if eff_addr_like:
            try:
                ce_rows = conn.execute(
                    "SELECT id, complaint_number, subject_property_address, ordinance_section, "
                    "       status, enforcement_stage, nov_compliance_deadline, reinspection_date, "
                    "       citation_amount, conduct_description, created_at "
                    "FROM complaints WHERE subject_property_address ILIKE %s ORDER BY id DESC",
                    (eff_addr_like,),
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
        "compliance_programs": [_row_to_comp_program(r) for r in comp_rows],
        "code_enforcement": code_cases,
    }


@router.post("/contractors/send-reminders")
def send_contractor_renewal_reminders(
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    """Send renewal reminder emails to contractors whose license, COI, or bond expires within 30 days or is expired."""
    with pool.connection() as conn:
        rows = conn.execute(f"SELECT {_CONTRACTOR_COLS} FROM contractor_licenses").fetchall()
    ctrs = [_row_to_contractor(r) for r in rows]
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
            link_path="/portal",
            request=request,
        )
        sent.append(email)
    record_audit(user["username"], "permits.contractor_reminders", f"Sent {len(sent)} contractor reminder(s)")
    return {"sent_count": len(sent), "skipped_count": skipped, "recipients": sent}


@router.post("/compliance-programs/send-reminders")
def send_compliance_program_reminders(
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    """Send inspection renewal reminders to property owners/agents due within 30 days or overdue."""
    with pool.connection() as conn:
        rows = conn.execute(f"SELECT {_COMP_COLS} FROM recurring_compliance_programs WHERE status = 'active'").fetchall()
    progs = [_row_to_comp_program(r) for r in rows]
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
            link_path="/portal",
            request=request,
        )
        sent.append(email)
    record_audit(user["username"], "permits.compliance_reminders", f"Sent {len(sent)} compliance reminder(s)")
    return {"sent_count": len(sent), "skipped_count": skipped, "recipients": sent}


def run_daily_compliance_digest(request: Request | None = None) -> dict:
    with pool.connection() as conn:
        rep = _build_operational_report(conn)
    lines = []
    if rep["permits"]["statutory_overdue"] or rep["permits"]["statutory_warning"]:
        lines.append(f"• Planning Statutory Clocks: {rep['permits']['statutory_overdue']} overdue, {rep['permits']['statutory_warning']} due <= 14 days")
    if rep["contractors"]["blocked"] or rep["contractors"]["expiring_soon"]:
        lines.append(f"• Contractor Licenses: {rep['contractors']['blocked']} blocked/expired, {rep['contractors']['expiring_soon']} expiring <= 30 days")
    if rep["compliance_programs"]["overdue"] or rep["compliance_programs"]["due_soon"]:
        lines.append(f"• Rental & Fire Compliance: {rep['compliance_programs']['overdue']} overdue, {rep['compliance_programs']['due_soon']} due <= 30 days")
    if rep["code_enforcement"]["overdue"]:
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
    res = run_daily_compliance_digest(request=request)
    record_audit(user["username"], "permits.daily_digest", f"Sent={res['sent']}, items={res['items']}")
    return res


@router.get("/parcels/map")
def get_parcels_map(_: dict = Depends(require_permission("permits.manage"))):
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


@router.get("/{permit_id}")
def get_permit(
    permit_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        permit = _get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
    _check_permit_access(permit, user)
    return permit


@router.post("/{permit_id}/documents", status_code=201)
async def upload_permit_document(
    permit_id: int,
    request: Request,
    file: UploadFile = File(...),
    doc_category: str = Form("Other"),
    title: str = Form(""),
    inspection_id: int | None = Form(None),
    revision_round: int = Form(1),
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        permit = _get_permit_or_404(conn, permit_id)
    _check_permit_access(permit, user)

    raw = await file.read(MAX_PERMIT_DOC_BYTES + 1)
    if len(raw) > MAX_PERMIT_DOC_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds 50 MB limit")
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    orig_name = (file.filename or "document").strip() or "document"
    safe_name = _SAFE_FILENAME_RE.sub("_", orig_name).strip("._") or "document"
    obj_key = tenant_object_key(f"permits/{permit_id}/{uuid.uuid4().hex[:12]}_{safe_name}")
    sha = hashlib.sha256(raw).hexdigest()
    ctype = file.content_type or "application/octet-stream"
    clean_title = title.strip() or orig_name
    clean_cat = doc_category.strip() or "Other"

    _storage().put_object(
        _bucket(),
        obj_key,
        io.BytesIO(raw),
        length=len(raw),
        content_type=ctype,
    )

    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO permit_documents "
            "(permit_id, doc_category, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by, inspection_id, revision_round) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (permit_id, clean_cat, clean_title, orig_name, ctype, len(raw), sha, obj_key, user["username"], inspection_id, max(1, revision_round)),
        )
        conn.execute("UPDATE permits SET updated_at = now() WHERE id = %s", (permit_id,))
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Document Uploaded', %s, %s)",
            (permit_id, user["username"], f"{clean_cat}: {orig_name}"),
        )
        updated = _get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
    _notify_permit_staff(
        "permits_documents",
        updated,
        "Document Uploaded",
        f"Category: {clean_cat}\nFile: {clean_title} ({orig_name}, Round {max(1, revision_round)})",
        user["username"],
        request=request,
    )
    return updated


@router.get("/{permit_id}/documents/{doc_id}/download")
def download_permit_document(
    permit_id: int,
    doc_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        permit = _get_permit_or_404(conn, permit_id)
        _check_permit_access(permit, user)
        row = conn.execute(
            "SELECT filename, content_type, object_key FROM permit_documents "
            "WHERE id = %s AND permit_id = %s",
            (doc_id, permit_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")

    from ..storage import get_object_or_404
    obj = get_object_or_404(_bucket(), row[2], detail="Document file not found in storage")
    try:
        data = obj.read()
    finally:
        obj.close()
        obj.release_conn()

    safe_fn = _SAFE_FILENAME_RE.sub("_", row[0] or "document").strip("._") or "document"
    raw_ctype = (row[1] or "application/octet-stream").split(";")[0].strip().lower()
    safe_inline = raw_ctype in {"application/pdf", "image/png", "image/jpeg", "image/webp", "image/gif", "text/plain"}
    disp = "inline" if safe_inline else "attachment"
    return Response(
        content=data,
        media_type=raw_ctype if safe_inline else "application/octet-stream",
        headers={
            "Content-Disposition": f'{disp}; filename="{safe_fn}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.patch("/{permit_id}/documents/{doc_id}/supersede")
def toggle_supersede_document(
    permit_id: int,
    doc_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE permit_documents SET is_superseded = NOT is_superseded "
            "WHERE id = %s AND permit_id = %s RETURNING id, title, filename, is_superseded",
            (doc_id, permit_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")
        updated = _get_permit_or_404(conn, permit_id, include_internal=True)
    state_label = "Marked Superseded" if row[3] else "Restored from Superseded"
    _notify_permit_staff(
        "permits_documents",
        updated,
        f"Document {state_label}",
        f"File: {row[1]} ({row[2]})",
        user["username"],
        request=request,
    )
    return updated


@router.delete("/{permit_id}/documents/{doc_id}")
def delete_permit_document(
    permit_id: int,
    doc_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        permit = _get_permit_or_404(conn, permit_id)
        _check_permit_access(permit, user)
        if not has_permission(user, "permits.manage") and permit["status"] not in ("submitted", "needs_info"):
            raise HTTPException(status_code=400, detail="Documents cannot be removed after review approval")
        row = conn.execute(
            "DELETE FROM permit_documents WHERE id = %s AND permit_id = %s "
            "RETURNING object_key, doc_category, title, filename",
            (doc_id, permit_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")
        _remove_storage_objects([row[0]])
        updated = _get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
    _notify_permit_staff(
        "permits_documents",
        updated,
        "Document Removed",
        f"Category: {row[1]}\nFile: {row[2]} ({row[3]})",
        user["username"],
        request=request,
    )
    return updated


@router.get("/{permit_id}/pdf")
def get_permit_pdf(
    permit_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        permit = _get_permit_or_404(conn, permit_id)
    _check_permit_access(permit, user)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=54, rightMargin=54, topMargin=54, bottomMargin=54)
    styles = getSampleStyleSheet()
    story = [
        Paragraph(f"<b>PERMIT {_xml_escape(str(permit['permit_number'] or ''))}</b>", styles["Title"]),
        Paragraph(f"Status: <b>{_xml_escape(str(permit['status'] or '').replace('_', ' ').title())}</b>", styles["Normal"]),
        Spacer(1, 12),
    ]
    rows = [
        ["Permit Type", permit["permit_type_name"]],
        ["Permit Use", permit["permit_use_name"]],
        ["Project Name", permit.get("project_name") or "—"],
        ["Applicant", permit["applicant_name"]],
        ["Email / Phone", f"{permit['applicant_email'] or '—'} / {permit['applicant_phone'] or '—'}"],
        ["Property Address", permit["property_address"]],
        ["Building / Suite", f"{permit['building_name'] or '—'} / {permit['suite_name'] or '—'}"],
        ["Parcel ID / Owner", f"{permit['parcel_id'] or '—'} / {permit['owner_name'] or '—'}"],
        ["Contractor", f"{permit['contractor_name'] or '—'} (Lic: {permit['contractor_license'] or '—'})"],
        ["Estimated Value", permit["estimated_value"] or "—"],
        ["Fee / Payment", f"{permit['fee_amount'] or 'TBD'} ({permit['payment_status']})"],
        ["Submitted", permit["created_at"] or "—"],
        ["Issued / Closed", f"{permit['issued_at'] or '—'} / {permit['closed_at'] or '—'}"],
    ]
    tbl = Table(rows, colWidths=[140, 360])
    tbl.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(tbl)
    if permit["project_description"]:
        story.extend([Spacer(1, 12), Paragraph("<b>Project Description</b>", styles["Heading3"]), Paragraph(_xml_escape(str(permit["project_description"])), styles["Normal"])])
    custom_data = permit.get("custom_data") or {}
    if custom_data:
        with pool.connection() as conn:
            cf_row = conn.execute("SELECT custom_fields FROM permit_types WHERE id = %s", (permit["permit_type_id"],)).fetchone()
        cf_defs = list(cf_row[0]) if cf_row and isinstance(cf_row[0], list) else []
        cf_by_key = {f.get("key"): f for f in cf_defs if isinstance(f, dict) and f.get("key")}
        ordered_keys = [f["key"] for f in cf_defs if isinstance(f, dict) and f.get("key") in custom_data]
        for k in custom_data:
            if k not in ordered_keys:
                ordered_keys.append(k)
        if ordered_keys:
            story.extend([Spacer(1, 12), Paragraph("<b>Supplemental Application Details</b>", styles["Heading3"])])
            for k in ordered_keys:
                fdef = cf_by_key.get(k, {})
                lbl = fdef.get("label") or k.replace("_", " ").title()
                ftype = fdef.get("type") or "text"
                val = custom_data.get(k)
                if ftype == "yes_no_explain" and isinstance(val, dict):
                    ans = str(val.get("answer") or "—").upper()
                    exp = str(val.get("explanation") or "").strip()
                    story.append(Paragraph(f"<b>{_xml_escape(lbl)}:</b> {_xml_escape(ans)}", styles["Normal"]))
                    if exp:
                        story.append(Paragraph(_xml_escape(exp), styles["Normal"]))
                    story.append(Spacer(1, 4))
                elif ftype == "impervious_table" and isinstance(val, dict):
                    story.append(Paragraph(f"<b>{_xml_escape(lbl)}</b>", styles["Normal"]))
                    row_names = fdef.get("rows") or list(val.keys())
                    t_rows = [["Surface", "Existing (sq ft)", "Proposed (sq ft)", "Change (sq ft)"]]
                    for rname in row_names:
                        rv = val.get(rname) if isinstance(val.get(rname), dict) else {}
                        t_rows.append([
                            str(rname),
                            str(rv.get("existing") or "—"),
                            str(rv.get("proposed") or "—"),
                            str(rv.get("change") or "—"),
                        ])
                    ct = Table(t_rows, colWidths=[200, 100, 100, 100])
                    ct.setStyle(TableStyle([
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("PADDING", (0, 0), (-1, -1), 4),
                    ]))
                    story.append(ct)
                    story.append(Spacer(1, 6))
                else:
                    story.append(Paragraph(f"<b>{_xml_escape(lbl)}:</b> {_xml_escape(str(val or '—'))}", styles["Normal"]))
                    story.append(Spacer(1, 4))
    if permit.get("linked_permits"):
        story.extend([Spacer(1, 12), Paragraph("<b>Linked / Project Permits</b>", styles["Heading3"])])
        for lp in permit["linked_permits"]:
            rel_lbl = "Prerequisite" if lp["direction"] == "prerequisite" else ("Enables" if lp["direction"] == "enables" else "Related")
            story.append(Paragraph(
                f"• [{rel_lbl}] {_xml_escape(str(lp['permit_number']))} — {_xml_escape(str(lp['permit_type_name']))} ({_xml_escape(str(lp['status']))})",
                styles["Normal"],
            ))
    if permit["review_notes"]:
        story.extend([Spacer(1, 12), Paragraph("<b>Staff Review Notes</b>", styles["Heading3"]), Paragraph(_xml_escape(str(permit["review_notes"])), styles["Normal"])])
    if permit.get("workflow_steps"):
        story.extend([Spacer(1, 12), Paragraph("<b>Workflow Reviews</b>", styles["Heading3"])])
        for w in permit["workflow_steps"]:
            notes_part = f" — {_xml_escape(str(w['notes']))}" if w["notes"] else ""
            story.append(Paragraph(
                f"• {_xml_escape(str(w['step_name'] or ''))} ({_xml_escape(str(w['department'] or 'General'))}): {_xml_escape(str(w['status'] or ''))}{notes_part}",
                styles["Normal"],
            ))
    if permit.get("inspections"):
        story.extend([Spacer(1, 12), Paragraph("<b>Inspections</b>", styles["Heading3"])])
        for ins in permit["inspections"]:
            notes_part = f" — {_xml_escape(str(ins['notes']))}" if ins["notes"] else ""
            story.append(Paragraph(
                f"• {_xml_escape(str(ins['inspection_type'] or ''))} ({_xml_escape(str(ins['scheduled_date'] or 'unscheduled'))}): {_xml_escape(str(ins['result'] or ''))}{notes_part}",
                styles["Normal"],
            ))
    base_url = (os.environ.get("APP_BASE_URL") or "").strip().rstrip("/")
    verify_url = f"{base_url}/app/my-permits/{permit['id']}" if base_url else f"/app/my-permits/{permit['id']}"
    story.extend(_qr_verification_block(f"Permit {permit['permit_number']} ({permit['status'].replace('_', ' ').title()})", verify_url, styles))
    doc.build(story)
    return Response(
        content=buf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{permit["permit_number"]}.pdf"'},
    )


@router.get("/{permit_id}/certificate-of-occupancy")
def get_certificate_of_occupancy(
    permit_id: int,
    force: bool = False,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        permit = _get_permit_or_404(conn, permit_id)
    _check_permit_access(permit, user)
    if permit["status"] not in ("issued", "closed"):
        raise HTTPException(
            status_code=400,
            detail="Certificate of Occupancy / Completion is only available after a permit is Issued or Closed.",
        )
    insps = permit.get("inspections") or []
    is_mgr = has_permission(user, "permits.manage")
    latest_by_type: dict[str, dict] = {}
    for idx, i in enumerate(insps):
        if i.get("result") == "cancelled":
            continue
        key = (i.get("inspection_type") or "").strip().lower() or f"__row_{idx}"
        latest_by_type[key] = i
    open_or_failed = [
        i for i in latest_by_type.values()
        if i.get("result") in ("failed", "scheduled", "partial")
    ]
    if open_or_failed and not (is_mgr and force):
        raise HTTPException(
            status_code=400,
            detail="All active inspections must pass before issuing Certificate of Occupancy / Completion.",
        )

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=54, rightMargin=54, topMargin=54, bottomMargin=54)
    styles = getSampleStyleSheet()
    story = [
        Paragraph("<b>CERTIFICATE OF OCCUPANCY &amp; COMPLETION</b>", styles["Title"]),
        Paragraph(f"Permit Number: <b>{_xml_escape(str(permit['permit_number'] or ''))}</b>", styles["Normal"]),
        Spacer(1, 10),
        Paragraph(
            "This certifies that the work described under the permit below has been inspected and found to be in "
            "substantial compliance with applicable municipal ordinances and building codes.",
            styles["Normal"],
        ),
        Spacer(1, 12),
    ]
    rows = [
        ["Property Address", permit["property_address"] or "—"],
        ["Parcel ID / Owner", f"{permit['parcel_id'] or '—'} / {permit['owner_name'] or '—'}"],
        ["Applicant", permit["applicant_name"] or "—"],
        ["Permit Type / Use", f"{permit['permit_type_name']} — {permit['permit_use_name']}"],
        ["Contractor", f"{permit['contractor_name'] or '—'} (Lic: {permit['contractor_license'] or '—'})"],
        ["Permit Issued", (permit["issued_at"] or "")[:10] or "—"],
        ["Certificate Date", date.today().isoformat()],
    ]
    tbl = Table(rows, colWidths=[145, 355])
    tbl.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eef2f6")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.extend([tbl, Spacer(1, 14)])

    passed = [i for i in insps if i["result"] == "passed"]
    if passed:
        story.append(Paragraph("<b>Completed &amp; Passed Inspections</b>", styles["Heading2"]))
        insp_tbl_rows = [["Inspection Type", "Date", "Inspector", "Notes"]]
        for i in passed:
            insp_tbl_rows.append([
                i["inspection_type"],
                (i["completed_at"] or i["scheduled_date"] or "—")[:10],
                i["inspector"] or "—",
                i["notes"] or "Passed",
            ])
        itbl = Table(insp_tbl_rows, colWidths=[150, 85, 110, 155])
        itbl.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a5f")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("PADDING", (0, 0), (-1, -1), 5),
        ]))
        story.extend([itbl, Spacer(1, 18)])

    story.append(Paragraph("Authorized Municipal Official: _______________________________   Date: _______________", styles["Normal"]))
    doc.build(story)
    return Response(
        content=buf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{permit["permit_number"]}-certificate.pdf"'},
    )


