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
from datetime import date, datetime
import io
import json
import logging
import os
import re
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from psycopg import sql
from pydantic import BaseModel, Field

from ..audit import record_audit
from ..auth import has_permission, require_permission
from ..civic_time import city_now, city_timezone, city_today
from ..csv_utils import safe_csv_writer
from ..db import pool
from ..registry import is_module_enabled
from .models import *  # noqa: F401,F403

MAX_PERMIT_DOC_BYTES = int(os.environ.get("MAX_PERMIT_DOC_BYTES", str(50 * 1024 * 1024)))
logger = logging.getLogger(__name__)
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
from .helpers import *  # noqa: F401,F403
from .helpers import (
    _CONTRACTOR_COLS,
    _compute_statutory_clock,
    _row_to_contractor,
    _with_quoted_fee,
    compute_permit_ledger_cents,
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


def _build_operational_report(conn, *, include_code_enforcement: bool | None = None) -> dict:  # noqa: C901, PLR0912, PLR0915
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
        st = pr[1] or "submitted"
        by_status[st] = by_status.get(st, 0) + 1
        pt = pr[2] or "Other"
        by_type[pt] = by_type.get(pt, 0) + 1
        val = _parse_money_dollars(pr[3])
        total_est_value += val
        if pr[4]:
            ym = pr[4].astimezone(tz).strftime("%Y-%m")
            bucket = by_month.setdefault(ym, {"month": ym, "count": 0, "estimated_value": 0.0})
            bucket["count"] += 1
            bucket["estimated_value"] += val
        if pr[4] and pr[5]:
            turnaround_days.append(max(0.0, (pr[5] - pr[4]).total_seconds() / 86400.0))
        sc = _compute_statutory_clock(pr[6] if isinstance(pr[6], dict) else {}, st, today)
        if sc["urgency"] == "overdue":
            stat_overdue += 1
        elif sc["urgency"] == "warning":
            stat_warning += 1

    # Per permit, so that a waived fee is not outstanding and an overpayment does not hide another balance.
    ledgers: dict[int, list[tuple]] = {}
    for pid, *entry in conn.execute(
        "SELECT permit_id, entry_type, amount_cents, status FROM permit_fee_entries ORDER BY id"
    ).fetchall():
        ledgers.setdefault(pid, []).append(tuple(entry))
    revenue: dict[str, int] = dict.fromkeys(compute_permit_ledger_cents([]), 0)
    for entries in ledgers.values():
        for key, cents in compute_permit_ledger_cents(entries).items():
            revenue[key] += cents

    insp_rows = conn.execute("SELECT result, COUNT(*) FROM permit_inspections GROUP BY result").fetchall()
    insp_by_result = {r[0]: int(r[1]) for r in insp_rows}

    ctr_rows = conn.execute(
        sql.SQL("SELECT {} FROM contractor_licenses").format(sql.SQL(_CONTRACTOR_COLS))
    ).fetchall()
    ctrs = [_row_to_contractor(r, today) for r in ctr_rows]

    comp_rows = conn.execute(
        sql.SQL("SELECT {} FROM recurring_compliance_programs").format(sql.SQL(_COMP_COLS))
    ).fetchall()
    comps = [_row_to_comp_program(r, today) for r in comp_rows]

    code_enf = {"total": 0, "open": 0, "overdue": 0}
    if include_code_enforcement is None:
        include_code_enforcement = is_module_enabled("complaints")
    if include_code_enforcement:
        try:
            today_s = today.isoformat()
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


@router.get("/reports/summary")
def get_operational_report(user: dict = Depends(require_permission("permits.manage"))):
    can_ce = is_module_enabled("complaints") and has_permission(user, "complaints.manage")
    with pool.connection() as conn:
        return _build_operational_report(conn, include_code_enforcement=can_ce)


@router.get("/reports/summary.csv")
def export_operational_report_csv(user: dict = Depends(require_permission("permits.manage"))):
    can_ce = is_module_enabled("complaints") and has_permission(user, "complaints.manage")
    with pool.connection() as conn:
        rep = _build_operational_report(conn, include_code_enforcement=can_ce)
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
        headers={
            "Content-Disposition": 'attachment; filename="dockethall-operational-report.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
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
    "min_surcharge": 1.0,
    "include_contractor_license": False,
    "include_valuation": True,
    "include_city_fee_split": True,
    "include_plan_check": True,
    "include_plan_check_split": True,
    "include_surcharge": True,
    "include_paid": True,
    "include_date_finaled": True,
}


class LedgerConfigIn(BaseModel):
    city_fee_split: float = Field(default=0.75, ge=0.0, le=1.0, allow_inf_nan=False)
    plan_check_split: float = Field(default=0.75, ge=0.0, le=1.0, allow_inf_nan=False)
    surcharge_rate: float = Field(default=0.0005, ge=0.0, le=0.1, allow_inf_nan=False)
    min_surcharge: float = Field(default=1.0, ge=0.0, le=500.0, allow_inf_nan=False)
    include_contractor_license: bool = False
    include_valuation: bool = True
    include_city_fee_split: bool = True
    include_plan_check: bool = True
    include_plan_check_split: bool = True
    include_surcharge: bool = True
    include_paid: bool = True
    include_date_finaled: bool = True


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
        "min_surcharge": _clamp_float("min_surcharge", 1.0, 500.0),
        "include_contractor_license": bool(src.get("include_contractor_license", False)),
        "include_valuation": bool(src.get("include_valuation", True)),
        "include_city_fee_split": bool(src.get("include_city_fee_split", True)),
        "include_plan_check": bool(src.get("include_plan_check", True)),
        "include_plan_check_split": bool(src.get("include_plan_check_split", True)),
        "include_surcharge": bool(src.get("include_surcharge", True)),
        "include_paid": bool(src.get("include_paid", True)),
        "include_date_finaled": bool(src.get("include_date_finaled", True)),
    }


def _fmt_mdy(val: Any) -> str:
    if val is None:
        return ""
    if hasattr(val, "strftime"):
        return val.strftime("%m/%d/%Y")
    s = str(val).strip()
    if len(s) >= 10:
        try:
            return date.fromisoformat(s[:10]).strftime("%m/%d/%Y")
        except ValueError:
            return s
    return s


def _load_ledger_config(conn) -> dict:
    try:
        row = conn.execute("SELECT ledger_config FROM permit_portal_settings WHERE id = 1").fetchone()
        return _normalize_ledger_config(row[0] if row else None)
    except Exception:
        return dict(DEFAULT_LEDGER_CONFIG)


def _build_doli_report(conn, year: int, quarter: int | None = None) -> dict:  # noqa: C901, PLR0912, PLR0915
    cfg = _load_ledger_config(conn)
    tz = city_timezone(conn)
    q = quarter if quarter in (1, 2, 3, 4) else None
    if q:
        start_month = (q - 1) * 3 + 1
        end_month = start_month + 3
        start_date = datetime(year, start_month, 1, tzinfo=tz)
        end_date = datetime(year + 1, 1, 1, tzinfo=tz) if end_month > 12 else datetime(year, end_month, 1, tzinfo=tz)
        period_label = f"{year} Q{q}"
    else:
        start_date = datetime(year, 1, 1, tzinfo=tz)
        end_date = datetime(year + 1, 1, 1, tzinfo=tz)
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
               p.estimated_value, p.fee_amount, p.payment_status,
               p.closed_at
        FROM permits p
        WHERE (p.status IN ('issued', 'closed') OR p.issued_at IS NOT NULL)
          AND COALESCE(p.issued_at, p.created_at) >= %s
          AND COALESCE(p.issued_at, p.created_at) < %s
        ORDER BY COALESCE(p.issued_at, p.created_at) ASC, p.id ASC
        """,
        (start_date, end_date),
    ).fetchall()

    permit_ids = [r[0] for r in rows]
    fees_by_permit: dict[int, list[tuple[str, str, int, str, str]]] = {}
    if permit_ids:
        f_rows = conn.execute(
            "SELECT permit_id, entry_type, description, amount_cents, category, status "
            "FROM permit_fee_entries WHERE permit_id = ANY(%s) ORDER BY id ASC",
            (permit_ids,),
        ).fetchall()
        for pid, etype, desc, cents, category, status in f_rows:
            fees_by_permit.setdefault(pid, []).append((etype or "", desc or "", int(cents or 0), category or "other", status or ""))

    out_rows: list[dict] = []
    tot_val = 0.0
    tot_city_fee = 0.0
    tot_city_75 = 0.0
    tot_plan_ck = 0.0
    tot_plan_75 = 0.0
    tot_surcharge = 0.0
    tot_paid = 0.0

    for r in rows:
        pid, ref, ptype, app_name, cont_name, cont_lic, addr, eff_dt, est_val, fee_amt, pay_st, closed_dt = r
        valuation = round(_parse_money_val(est_val), 2)

        entries = fees_by_permit.get(pid, [])
        city_cents = 0
        plan_cents = 0
        surcharge_cents = 0
        paid_cents = 0
        has_fee_entries = False
        has_surcharge_entry = False

        for etype, desc, cents, category, _status in entries:
            dl = desc.lower()
            if etype == "payment":
                paid_cents += cents
            elif etype == "refund":
                paid_cents -= cents
            elif etype == "adjustment":
                city_cents += cents
            elif etype == "fee":
                has_fee_entries = True
                # The category decides. The description is only a fallback for entries saved under the
                # entry form's default categories.
                if category not in ("state_surcharge", "base_permit") and "plan" in dl and ("check" in dl or "ck" in dl or "review" in dl):
                    plan_cents += cents
                elif category == "state_surcharge" or (category in ("other", "consultant") and ("surcharge" in dl or "doli" in dl)):
                    surcharge_cents += cents
                    has_surcharge_entry = True
                else:
                    city_cents += cents

        city_fee = round(city_cents / 100.0, 2) if has_fee_entries else round(_parse_money_val(fee_amt), 2)
        plan_ck = round(plan_cents / 100.0, 2)
        if has_surcharge_entry:
            surcharge = round(surcharge_cents / 100.0, 2)
        elif cfg["surcharge_rate"] > 0 and valuation > 0:
            surcharge = max(cfg["min_surcharge"], round(valuation * cfg["surcharge_rate"], 2))
        elif cfg["surcharge_rate"] > 0 and (city_fee > 0 or plan_ck > 0):
            surcharge = round(cfg["min_surcharge"], 2)
        else:
            surcharge = 0.0

        city_75 = round(city_fee * cfg["city_fee_split"], 2)
        plan_75 = round(plan_ck * cfg["plan_check_split"], 2)
        ledger = compute_permit_ledger_cents(_with_quoted_fee(
            [{"entry_type": e[0], "amount_cents": e[2], "status": e[4]} for e in entries], fee_amt, pay_st,
        ))
        # Staff can mark a permit paid without recording a payment entry.
        marked_paid = (pay_st or "").lower() == "paid" and not any(e[0] in ("payment", "refund") for e in entries)
        is_paid = marked_paid or (ledger["payments_cents"] > 0 and ledger["balance_due_cents"] == 0)
        if paid_cents > 0:
            paid = round(paid_cents / 100.0, 2)
        elif marked_paid:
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
            "date_issued": eff_dt.astimezone(tz).strftime("%Y-%m-%d") if eff_dt else "",
            "date_finaled": closed_dt.astimezone(tz).strftime("%Y-%m-%d") if closed_dt else "",
            "valuation": valuation,
            "city_fee": city_fee,
            "city_fee_75": city_75,
            "plan_check_fee": plan_ck,
            "plan_check_fee_75": plan_75,
            "surcharge": surcharge,
            "paid": paid,
            "is_paid": is_paid,
            "paid_mark": "x" if is_paid else "",
        })

    total_inspector_fees = round(tot_city_75 + tot_plan_75, 2)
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
            "total_inspector_fees": total_inspector_fees,
        },
    }


@router.get("/reports/doli")
def get_doli_report(
    year: int | None = Query(default=None, ge=2000, le=2100),
    quarter: int | None = Query(default=None, ge=0, le=4),
    _: dict = Depends(require_permission("permits.manage")),
):
    """Quarterly or annual MN DOLI permit & contractor ledger report."""
    with pool.connection() as conn:
        target_year = year if year is not None else city_now(conn).year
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
def export_doli_report_csv(  # noqa: C901, PLR0912, PLR0915
    year: int | None = Query(default=None, ge=2000, le=2100),
    quarter: int | None = Query(default=None, ge=0, le=4),
    _: dict = Depends(require_permission("permits.manage")),
):
    """Export quarterly or annual building inspector fee & permit ledger as CSV."""
    with pool.connection() as conn:
        target_year = year if year is not None else city_now(conn).year
        rep = _build_doli_report(conn, target_year, quarter or None)
    cfg = rep["config"]
    buf = io.StringIO()
    w = safe_csv_writer(buf)
    w.writerow([rep["city_title"], rep["period_label"]])
    headers = [
        "Permit #",
        "Permit Type",
        "Name",
    ]
    if cfg["include_contractor_license"]:
        headers.append("Contractor License #")
    headers.extend([
        "Project Address",
        "Date Issued",
    ])
    if cfg["include_valuation"]:
        headers.append("Valuation")
    headers.append("City Fee")
    if cfg["include_city_fee_split"]:
        headers.append(f"City Fee ({cfg['city_fee_split'] * 100:g}%)")
    if cfg["include_plan_check"]:
        headers.append("Plan Ck.")
        if cfg["include_plan_check_split"]:
            headers.append(f"Plan Ck. ({cfg['plan_check_split'] * 100:g}%)")
    if cfg["include_surcharge"]:
        headers.append("Surcharge")
    if cfg["include_paid"]:
        headers.append("Paid")
    if cfg["include_date_finaled"]:
        headers.append("Date Finaled")
    w.writerow(headers)

    for r in rep["rows"]:
        line = [
            r["permit_number"],
            r["permit_type"],
            r["name"],
        ]
        if cfg["include_contractor_license"]:
            line.append(r["contractor_license"])
        line.extend([
            r["project_address"],
            _fmt_mdy(r["date_issued"]),
        ])
        if cfg["include_valuation"]:
            line.append(f"{r['valuation']:.2f}" if r["valuation"] > 0 else "N/A")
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
            line.append(r["paid_mark"])
        if cfg["include_date_finaled"]:
            line.append(_fmt_mdy(r["date_finaled"]))
        w.writerow(line)

    t = rep["totals"]
    lead_cols = 6 if cfg["include_contractor_license"] else 5
    tot_line = ["Totals"] + [""] * (lead_cols - 1)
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
    if cfg["include_date_finaled"]:
        tot_line.append("")
    w.writerow(tot_line)
    w.writerow(["Total Fees (Inspector Split)", f"{t['total_inspector_fees']:.2f}"])
    q_suffix = f"Q{rep['quarter']}" if rep["quarter"] else "annual"
    csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="inspector-fee-report-{target_year}-{q_suffix}.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/reports/doli.pdf")
def export_doli_report_pdf(  # noqa: C901, PLR0912, PLR0915
    year: int | None = Query(default=None, ge=2000, le=2100),
    quarter: int | None = Query(default=None, ge=0, le=4),
    _: dict = Depends(require_permission("permits.manage")),
):
    """Export quarterly or annual building inspector fee & permit ledger as landscape PDF."""
    with pool.connection() as conn:
        target_year = year if year is not None else city_now(conn).year
        rep = _build_doli_report(conn, target_year, quarter or None)
    cfg = rep["config"]
    headers = ["Permit #", "Permit Type", "Name"]
    weights = [58, 72, 72]
    if cfg["include_contractor_license"]:
        headers.append("License #")
        weights.append(52)
    headers.extend(["Project Address", "Issued"])
    weights.extend([95, 50])
    if cfg["include_valuation"]:
        headers.append("Valuation")
        weights.append(56)
    headers.append("City Fee")
    weights.append(48)
    if cfg["include_city_fee_split"]:
        headers.append(f"{cfg['city_fee_split'] * 100:g}%")
        weights.append(46)
    if cfg["include_plan_check"]:
        headers.append("Plan Ck.")
        weights.append(46)
        if cfg["include_plan_check_split"]:
            headers.append(f"{cfg['plan_check_split'] * 100:g}%")
            weights.append(46)
    if cfg["include_surcharge"]:
        headers.append("Surcharge")
        weights.append(46)
    if cfg["include_paid"]:
        headers.append("Paid")
        weights.append(28)
    if cfg["include_date_finaled"]:
        headers.append("Finaled")
        weights.append(50)

    total_w = sum(weights) or 1
    col_widths = [max(24, int(round(w / total_w * 736))) for w in weights]

    data_rows: list[list[str]] = []
    for r in rep["rows"]:
        line = [r["permit_number"], r["permit_type"], r["name"]]
        if cfg["include_contractor_license"]:
            line.append(r["contractor_license"])
        line.extend([r["project_address"], _fmt_mdy(r["date_issued"])])
        if cfg["include_valuation"]:
            line.append(f"${r['valuation']:,.2f}" if r["valuation"] > 0 else "N/A")
        line.append(f"${r['city_fee']:,.2f}")
        if cfg["include_city_fee_split"]:
            line.append(f"${r['city_fee_75']:,.2f}")
        if cfg["include_plan_check"]:
            line.append(f"${r['plan_check_fee']:,.2f}")
            if cfg["include_plan_check_split"]:
                line.append(f"${r['plan_check_fee_75']:,.2f}")
        if cfg["include_surcharge"]:
            line.append(f"${r['surcharge']:,.2f}")
        if cfg["include_paid"]:
            line.append(r["paid_mark"])
        if cfg["include_date_finaled"]:
            line.append(_fmt_mdy(r["date_finaled"]))
        data_rows.append(line)

    t = rep["totals"]
    lead_cols = 6 if cfg["include_contractor_license"] else 5
    tot_line = ["Totals"] + [""] * (lead_cols - 1)
    if cfg["include_valuation"]:
        tot_line.append(f"${t['valuation']:,.2f}")
    tot_line.append(f"${t['city_fee']:,.2f}")
    if cfg["include_city_fee_split"]:
        tot_line.append(f"${t['city_fee_75']:,.2f}")
    if cfg["include_plan_check"]:
        tot_line.append(f"${t['plan_check_fee']:,.2f}")
        if cfg["include_plan_check_split"]:
            tot_line.append(f"${t['plan_check_fee_75']:,.2f}")
    if cfg["include_surcharge"]:
        tot_line.append(f"${t['surcharge']:,.2f}")
    if cfg["include_paid"]:
        tot_line.append("")
    if cfg["include_date_finaled"]:
        tot_line.append("")
    data_rows.append(tot_line)

    subtitle = (
        f"{rep['period_label']} · Permits: {len(rep['rows'])} · "
        f"Total Inspector Fees: ${t['total_inspector_fees']:,.2f}"
    )
    pdf_bytes = _render_landscape_table_pdf(
        f"{rep['city_title']} — Building Inspector Permit & Fee Report",
        subtitle,
        headers,
        data_rows,
        col_widths,
    )
    q_suffix = f"Q{rep['quarter']}" if rep["quarter"] else "annual"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="inspector-fee-report-{target_year}-{q_suffix}.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


def _parse_optional_date(raw: str) -> date | None:
    s = (raw or "").strip()
    if not s:
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid date '{s}' (expected YYYY-MM-DD)") from None


def _get_city_title(conn) -> str:
    try:
        brow = conn.execute("SELECT city_title FROM agenda_preferences WHERE id = 1").fetchone()
        if brow and brow[0]:
            return brow[0]
    except Exception:
        logger.debug("Using default city_title for report", exc_info=True)
    return "DocketHall"


def _assessor_period_label(start_date: date | None, end_date: date | None) -> str:
    if start_date is None and end_date is None:
        return "All Dates"
    if start_date and end_date and start_date.year == end_date.year:
        return str(start_date.year)
    return f"{start_date or 'Start'} to {end_date or 'Present'}"


def _build_assessor_rows(
    conn,
    date_field: str,
    start_date: date | None,
    end_date: date | None,
    status: str,
) -> list[dict]:
    tz = city_timezone(conn)
    column = {"closed": "closed_at", "filed": "created_at"}.get(date_field, "issued_at")
    col_sql = sql.SQL("(p.{} AT TIME ZONE {})::date").format(sql.Identifier(column), sql.Literal(tz.key))
    clauses = []
    params: list = []
    if status in ("issued", "closed"):
        clauses.append(sql.SQL("p.status = %s"))
        params.append(status)
    elif status == "all_statuses":
        clauses.append(sql.SQL("p.status <> 'draft'"))
    else:
        clauses.append(sql.SQL("p.status IN ('issued', 'closed')"))
    if start_date is not None:
        clauses.append(sql.SQL("{} >= %s").format(col_sql))
        params.append(start_date)
    if end_date is not None:
        clauses.append(sql.SQL("{} <= %s").format(col_sql))
        params.append(end_date)
    where_sql = sql.SQL(" AND ").join(clauses)
    rows = conn.execute(
        sql.SQL(
            "SELECT p.permit_number, p.parcel_id, p.property_address, p.owner_name, "
            "       p.permit_type_name, p.permit_use_name, p.project_description, "
            "       p.estimated_value, p.created_at, p.issued_at, p.closed_at, "
            "       p.assessment_final_date, p.status "
            "FROM permits p WHERE {} "
            "ORDER BY COALESCE(p.issued_at, p.created_at) DESC, p.id DESC "
            "LIMIT 10000"
        ).format(where_sql),
        params,
    ).fetchall()
    return [
        {
            "permit_number": r[0],
            "file_date": r[8].astimezone(tz).date().isoformat() if r[8] else "",
            "status": r[12] or "",
            "closed_date": r[10].astimezone(tz).date().isoformat() if r[10] else "",
            "permit_type": r[4] or "",
            "permit_date": r[9].astimezone(tz).date().isoformat() if r[9] else "",
            "owner_name": r[3] or "",
            "owner_address": r[2] or "",
            "project_value": round(_parse_money_val(r[7]), 2),
            "project_description": r[6] or "",
            "assessment_final_date": r[11].isoformat() if r[11] else "",
            # Compatibility fields
            "parcel_id": r[1] or "",
            "property_address": r[2] or "",
            "work_type": " — ".join(x for x in (r[4], r[5]) if x),
            "estimated_value": r[7] or "",
            "issued_date": r[9].astimezone(tz).date().isoformat() if r[9] else "",
        }
        for r in rows
    ]


@router.get("/reports/assessor")
def get_assessor_report(
    date_field: Literal["issued", "closed", "filed"] = "issued",
    start_date: str = Query("", max_length=32),
    end_date: str = Query("", max_length=32),
    status: Literal["issued", "closed", "all", "all_statuses"] = "all",
    _: dict = Depends(require_permission("permits.manage")),
):
    sd = _parse_optional_date(start_date)
    ed = _parse_optional_date(end_date)
    with pool.connection() as conn:
        city_title = _get_city_title(conn)
        rows = _build_assessor_rows(conn, date_field, sd, ed, status)
    total_val = round(sum(r["project_value"] for r in rows), 2)
    return {
        "city_title": city_title,
        "rows": rows,
        "count": len(rows),
        "total_project_value": total_val,
    }


@router.get("/reports/assessor.csv")
def export_assessor_report_csv(
    date_field: Literal["issued", "closed", "filed"] = "issued",
    start_date: str = Query("", max_length=32),
    end_date: str = Query("", max_length=32),
    status: Literal["issued", "closed", "all", "all_statuses"] = "all",
    _: dict = Depends(require_permission("permits.manage")),
):
    sd = _parse_optional_date(start_date)
    ed = _parse_optional_date(end_date)
    with pool.connection() as conn:
        city_title = _get_city_title(conn)
        rows = _build_assessor_rows(conn, date_field, sd, ed, status)
    total_val = round(sum(r["project_value"] for r in rows), 2)
    period_label = _assessor_period_label(sd, ed)
    buf = io.StringIO()
    w = safe_csv_writer(buf)
    w.writerow([f"{city_title} Permit Log for {period_label}"])
    w.writerow([
        "Permit Number",
        "File Date",
        "Status",
        "Closed Date",
        "Permit Type",
        "Permit Date",
        "Owner Name",
        "Owner Address",
        "Project Value",
        "Current Use Proposed Changes",
        "Assessment Final Date",
    ])
    for r in rows:
        w.writerow([
            r["permit_number"],
            _fmt_mdy(r["file_date"]),
            r["status"],
            _fmt_mdy(r["closed_date"]),
            r["permit_type"],
            _fmt_mdy(r["permit_date"]),
            r["owner_name"],
            r["owner_address"],
            f"{r['project_value']:.2f}",
            r["project_description"],
            _fmt_mdy(r["assessment_final_date"]),
        ])
    w.writerow(["Total", "", "", "", "", "", "", "", f"{total_val:.2f}", "", ""])
    csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="assessor-permit-log.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


def _render_landscape_table_pdf(title: str, subtitle: str, headers: list[str], data_rows: list[list[str]], col_widths: list[int]) -> bytes:  # noqa: ARG001
    from ..pdf_ua import data_table_html, esc, render_pdf_ua

    rows = data_rows if data_rows else [["No matching permits."] + [""] * (len(headers) - 1)]
    body = (
        f"<h1>{esc(title)}</h1>"
        f'<p class="subtitle">{esc(subtitle)}</p>'
        f"{data_table_html(headers, rows)}"
    )
    return render_pdf_ua(title, body, landscape=True, margin="0.4in")


@router.get("/reports/assessor.pdf")
def export_assessor_report_pdf(
    date_field: Literal["issued", "closed", "filed"] = "issued",
    start_date: str = Query("", max_length=32),
    end_date: str = Query("", max_length=32),
    status: Literal["issued", "closed", "all", "all_statuses"] = "all",
    _: dict = Depends(require_permission("permits.manage")),
):
    sd = _parse_optional_date(start_date)
    ed = _parse_optional_date(end_date)
    with pool.connection() as conn:
        city_title = _get_city_title(conn)
        rows = _build_assessor_rows(conn, date_field, sd, ed, status)
    total_val = round(sum(r["project_value"] for r in rows), 2)
    period_label = _assessor_period_label(sd, ed)
    subtitle = (
        f"Filter: {date_field} date ({start_date or 'start'} to {end_date or 'present'}) · "
        f"Status: {status} · Total Permits: {len(rows)} · Total Project Value: ${total_val:,.2f}"
    )
    pdf_rows = [
        [
            r["permit_number"],
            _fmt_mdy(r["file_date"]),
            r["status"],
            _fmt_mdy(r["closed_date"]),
            r["permit_type"],
            _fmt_mdy(r["permit_date"]),
            r["owner_name"],
            r["owner_address"],
            f"${r['project_value']:,.2f}",
            r["project_description"][:140],
            _fmt_mdy(r["assessment_final_date"]),
        ]
        for r in rows
    ]
    if pdf_rows:
        pdf_rows.append(["Total", "", "", "", "", "", "", "", f"${total_val:,.2f}", "", ""])
    pdf_bytes = _render_landscape_table_pdf(
        f"{city_title} Permit Log for {period_label}",
        subtitle,
        [
            "Permit Number", "File Date", "Status", "Closed Date", "Permit Type",
            "Permit Date", "Owner Name", "Owner Address", "Project Value",
            "Current Use Proposed Changes", "Assessment Final Date",
        ],
        pdf_rows,
        [56, 48, 46, 48, 66, 48, 72, 86, 56, 160, 50],
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'inline; filename="assessor-permit-log.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


def _build_inspector_rows(  # noqa: C901
    conn,
    inspector: str,
    status: str,
    start_date: date | None,
    end_date: date | None,
) -> list[dict]:
    tz = city_timezone(conn)
    local_date = sql.SQL("(COALESCE(p.issued_at, p.created_at) AT TIME ZONE {})::date").format(sql.Literal(tz.key))
    insp_filter = inspector.strip()
    clauses = [sql.SQL("p.status IN ('submitted', 'under_review', 'approved', 'issued')")]
    params: list = []
    if status == "issued":
        clauses.append(sql.SQL("p.status = 'issued'"))
    elif status == "as_built_pending":
        clauses.append(sql.SQL("p.as_built_status IN ('pending_submission', 'under_review', 'revision_requested')"))
    elif status == "inspection_requested":
        clauses.append(sql.SQL("EXISTS (SELECT 1 FROM permit_inspections pi WHERE pi.permit_id = p.id AND pi.result = 'scheduled')"))
    if start_date is not None:
        clauses.append(sql.SQL("{} >= %s").format(local_date))
        params.append(start_date)
    if end_date is not None:
        clauses.append(sql.SQL("{} <= %s").format(local_date))
        params.append(end_date)
    where_sql = sql.SQL(" AND ").join(clauses)
    rows = conn.execute(
        sql.SQL(
            "SELECT p.id, p.permit_number, p.property_address, p.applicant_name, p.applicant_phone, "
            "       p.contractor_name, p.permit_type_name, p.permit_use_name, p.project_description, "
            "       p.issued_at, p.as_built_status, p.review_notes, p.status, p.assigned_to "
            "FROM permits p WHERE {} "
            "ORDER BY p.status ASC, p.property_address ASC, p.id DESC "
            "LIMIT 10000"
        ).format(where_sql),
        params,
    ).fetchall()
    pids = [r[0] for r in rows]
    pending_insp_by_permit: dict[int, list[str]] = {}
    if pids:
        i_rows = conn.execute(
            "SELECT permit_id, inspection_type, scheduled_date, inspector "
            "FROM permit_inspections WHERE permit_id = ANY(%s) AND result = 'scheduled' ORDER BY id ASC",
            (pids,),
        ).fetchall()
        for pid, itype, sdate, insp_name in i_rows:
            if insp_filter and insp_name and insp_filter.lower() not in insp_name.lower():
                continue
            lbl = itype + (f" ({sdate})" if sdate else "") + (f" [{insp_name}]" if insp_name else "")
            pending_insp_by_permit.setdefault(pid, []).append(lbl)

    out = []
    for r in rows:
        pid = r[0]
        if insp_filter:
            has_matching_insp = pid in pending_insp_by_permit
            assigned_match = insp_filter.lower() in (r[13] or "").lower()
            if not (has_matching_insp or assigned_match):
                continue
        contact_parts = [x for x in (r[3], r[5], r[4]) if x]
        out.append({
            "permit_number": r[1],
            "property_address": r[2] or "",
            "contact": " / ".join(contact_parts),
            "permit_type": " — ".join(x for x in (r[6], r[7]) if x),
            "scope_summary": r[8] or "",
            "issued_date": r[9].astimezone(tz).date().isoformat() if r[9] else "",
            "pending_inspections": "; ".join(pending_insp_by_permit.get(pid, [])),
            "as_built_status": (r[10] or "not_required").replace("_", " "),
            "latest_note": r[11] or "",
            "status": r[12] or "",
        })
    return out


@router.get("/reports/inspector")
def get_inspector_report(
    inspector: str = Query("", max_length=120),
    status: Literal["issued", "inspection_requested", "as_built_pending", "all"] = "all",
    start_date: str = Query("", max_length=32),
    end_date: str = Query("", max_length=32),
    _: dict = Depends(require_permission("permits.manage")),
):
    sd = _parse_optional_date(start_date)
    ed = _parse_optional_date(end_date)
    with pool.connection() as conn:
        rows = _build_inspector_rows(conn, inspector, status, sd, ed)
    return {"rows": rows, "count": len(rows)}


@router.get("/reports/inspector.csv")
def export_inspector_report_csv(
    inspector: str = Query("", max_length=120),
    status: Literal["issued", "inspection_requested", "as_built_pending", "all"] = "all",
    start_date: str = Query("", max_length=32),
    end_date: str = Query("", max_length=32),
    _: dict = Depends(require_permission("permits.manage")),
):
    sd = _parse_optional_date(start_date)
    ed = _parse_optional_date(end_date)
    with pool.connection() as conn:
        rows = _build_inspector_rows(conn, inspector, status, sd, ed)
    buf = io.StringIO()
    w = safe_csv_writer(buf)
    w.writerow([
        "Permit #",
        "Property Address",
        "Applicant / Contractor Name & Phone",
        "Permit Type",
        "Scope Summary",
        "Issued Date",
        "Open / Pending Inspections",
        "As-Built Status",
        "Latest Staff Note",
    ])
    for r in rows:
        w.writerow([
            r["permit_number"],
            r["property_address"],
            r["contact"],
            r["permit_type"],
            r["scope_summary"],
            r["issued_date"],
            r["pending_inspections"],
            r["as_built_status"],
            r["latest_note"],
        ])
    csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="building-inspection-summary.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/reports/inspector.pdf")
def export_inspector_report_pdf(
    inspector: str = Query("", max_length=120),
    status: Literal["issued", "inspection_requested", "as_built_pending", "all"] = "all",
    start_date: str = Query("", max_length=32),
    end_date: str = Query("", max_length=32),
    _: dict = Depends(require_permission("permits.manage")),
):
    sd = _parse_optional_date(start_date)
    ed = _parse_optional_date(end_date)
    with pool.connection() as conn:
        rows = _build_inspector_rows(conn, inspector, status, sd, ed)
    subtitle = f"Inspector: {inspector or 'All'} · Filter: {status} · Total: {len(rows)} (grouped by status & street)"
    pdf_bytes = _render_landscape_table_pdf(
        "Active Building Inspection Summary",
        subtitle,
        ["Permit #", "Address", "Applicant / Contractor", "Permit Type", "Scope", "Issued", "Pending Inspections", "As-Built", "Staff Note"],
        [
            [
                r["permit_number"], r["property_address"], r["contact"], r["permit_type"],
                r["scope_summary"][:100], r["issued_date"], r["pending_inspections"],
                r["as_built_status"], r["latest_note"][:100],
            ]
            for r in rows
        ],
        [62, 85, 85, 78, 100, 56, 105, 62, 91],
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'inline; filename="building-inspection-summary.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


