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
from datetime import date, datetime, timezone
import io
import json
import logging
import os
import re
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from psycopg import sql
from pydantic import BaseModel

from ..audit import record_audit
from ..auth import require_permission
from ..csv_utils import safe_csv_writer
from ..db import pool
from .models import *  # noqa: F401,F403

MAX_PERMIT_DOC_BYTES = int(os.environ.get("MAX_PERMIT_DOC_BYTES", str(50 * 1024 * 1024)))
logger = logging.getLogger(__name__)
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
from .helpers import *  # noqa: F401,F403
from .helpers import (
    _CONTRACTOR_COLS,
    _compute_statutory_clock,
    _row_to_contractor,
)

from .compliance import _COMP_COLS, _row_to_comp_program

router = APIRouter()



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

    ctr_rows = conn.execute(
        sql.SQL("SELECT {} FROM contractor_licenses").format(sql.SQL(_CONTRACTOR_COLS))
    ).fetchall()
    ctrs = [_row_to_contractor(r) for r in ctr_rows]

    comp_rows = conn.execute(
        sql.SQL("SELECT {} FROM recurring_compliance_programs").format(sql.SQL(_COMP_COLS))
    ).fetchall()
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


