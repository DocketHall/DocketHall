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

"""The operational report over permits, fees and compliance, and the daily digest drawn from it."""
import logging
from collections import Counter
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from psycopg import sql

from ....saving.ask_first import ask_first
from ....audit import record_event
from ....auth.config import is_demo_mode, require_not_demo_mode
from ....auth.roles import has_permission
from ....auth.sessions import require_permission
from ....values.civic_time import city_date_text, city_timezone, city_today
from ....db import pool
from ....messages.mail import send_notification_email
from ....registry.offers import CodeCases
from ....registry import find_offer, is_feature_enabled, is_module_enabled
from ....db.rows import Conn, Row
from ..compliance.rows import row_to_comp_program
from ..contractors.licenses import _CONTRACTOR_COLS, row_to_contractor
from ..fees.totals import fee_totals_by_permit, permit_fee_totals
from ..catalog.decision_deadline import DecisionDays, compute_statutory_clock
from ..access import SUBMITTED_AT
from ..notices import refuse_repeat
from ..queries import _COMP_COLS
from ..schema import FINISHED_PERMIT_STATUSES
from ....text.words import counted
from ..staff_answers import DigestSentOut

logger = logging.getLogger(__name__)
router = APIRouter()

def _permit_summary(rows: list[Row], today: date, tz: ZoneInfo) -> dict:
    by_status: dict[str, int] = {}
    by_type: dict[str, int] = {}
    by_month: dict[str, dict[str, Any]] = {}
    turnaround_days: list[float] = []
    total_value_cents = 0
    stat_overdue = 0
    stat_warning = 0

    for pr in rows:
        st = pr["status"] or "submitted"
        by_status[st] = by_status.get(st, 0) + 1
        pt = pr["permit_type_name"] or "Other"
        by_type[pt] = by_type.get(pt, 0) + 1
        value_cents = pr["estimated_value_cents"] or 0
        total_value_cents += value_cents
        if pr["created_at"]:
            ym = pr["created_at"].astimezone(tz).strftime("%Y-%m")
            bucket = by_month.setdefault(ym, {"count": 0, "value_cents": 0})
            bucket["count"] += 1
            bucket["value_cents"] += value_cents
        if pr["created_at"] and pr["issued_at"]:
            turnaround_days.append(max(0.0, (pr["issued_at"] - pr["created_at"]).total_seconds() / 86400.0))
        sc = compute_statutory_clock(
            pr["planning_data"], st, today, DecisionDays(pr["decision_days"], pr["decision_days_extended"]),
            city_date_text(pr["submitted_at"].isoformat() if pr["submitted_at"] else "", tz),
        )
        if sc["urgency"] == "overdue":
            stat_overdue += 1
        elif sc["urgency"] == "warning":
            stat_warning += 1

    return {
        "total": len(rows),
        "open": sum(v for k, v in by_status.items() if k != "issued" and k not in FINISHED_PERMIT_STATUSES),
        "issued": by_status.get("issued", 0) + by_status.get("closed", 0),
        "avg_turnaround_days": round(sum(turnaround_days) / len(turnaround_days), 1) if turnaround_days else None,
        "total_estimated_value": total_value_cents / 100,
        "by_status": [{"status": k, "count": v} for k, v in sorted(by_status.items())],
        "by_type": [{"type": k, "count": v} for k, v in sorted(by_type.items(), key=lambda x: -x[1])],
        "by_month": [
            {"month": k, "count": by_month[k]["count"], "estimated_value": by_month[k]["value_cents"] / 100} for k in sorted(by_month)[-12:]
        ],
        "statutory_overdue": stat_overdue,
        "statutory_warning": stat_warning,
    }


def _revenue(conn: Conn) -> dict[str, int]:
    """The same money as the permit queue shows: of every permit the city has received, added up permit by permit."""
    revenue = Counter(permit_fee_totals({"status": "", "fee_amount_cents": None, "payment_status": ""}, []))
    received = conn.execute("SELECT id, status, fee_amount_cents, payment_status FROM permits WHERE status <> 'draft'").fetchall()
    for totals in fee_totals_by_permit(conn, received).values():
        revenue.update(totals)
    return dict(revenue)


def _inspection_counts(conn: Conn) -> dict:
    insp_rows = conn.execute("SELECT result, COUNT(*) AS n FROM permit_inspections GROUP BY result").fetchall()
    insp_by_result = {r["result"]: int(r["n"]) for r in insp_rows}
    return {
        "scheduled": insp_by_result.get("scheduled", 0),
        "passed": insp_by_result.get("passed", 0),
        "failed": insp_by_result.get("failed", 0),
        "partial": insp_by_result.get("partial", 0),
    }


def _contractor_counts(conn: Conn, today: date) -> dict:
    ctr_rows = conn.execute(
        sql.SQL("SELECT {} FROM contractor_licenses").format(sql.SQL(_CONTRACTOR_COLS))
    ).fetchall()
    ctrs = [row_to_contractor(r, today) for r in ctr_rows]
    return {
        "total": len(ctrs),
        "compliant": sum(1 for c in ctrs if c["compliant"]),
        "blocked": sum(1 for c in ctrs if not c["compliant"]),
        "expiring_soon": sum(1 for c in ctrs if c["expiring_soon"]),
    }


def _program_counts(conn: Conn, today: date) -> dict:
    comp_rows = conn.execute(
        sql.SQL("SELECT {} FROM recurring_compliance_programs").format(sql.SQL(_COMP_COLS))
    ).fetchall()
    comps = [row_to_comp_program(r, today) for r in comp_rows]
    return {
        "total": len(comps),
        "overdue": sum(1 for c in comps if c["due_status"] == "overdue"),
        "due_soon": sum(1 for c in comps if c["due_status"] == "due_soon"),
        "ok": sum(1 for c in comps if c["due_status"] == "ok"),
    }


def _code_enforcement_totals(conn: Conn, today: date, include: bool) -> dict:
    """Counts of code cases. Each is None, not zero, when they could not be counted."""
    code_enf: dict[str, int | None] = {"total": 0, "open": 0, "overdue": 0}
    cases = find_offer(CodeCases) if include else None
    if cases:
        try:
            with conn.transaction():
                code_enf = cases.totals(conn, today)._asdict()
        except Exception:
            logger.warning("Could not count code cases for the operational report", exc_info=True)
            code_enf = {"total": None, "open": None, "overdue": None}
    return code_enf


def build_operational_report(conn: Conn, *, include_code_enforcement: bool = True) -> dict:
    p_rows = conn.execute(
        "SELECT permits.id, permits.status, permits.permit_type_name, permits.estimated_value_cents, permits.created_at, permits.issued_at, "
        f"permits.planning_data, t.decision_days, t.decision_days_extended, {SUBMITTED_AT} "
        "FROM permits LEFT JOIN permit_types t ON t.id = permits.permit_type_id ORDER BY permits.id ASC"
    ).fetchall()
    today = city_today(conn)
    tz = city_timezone(conn)
    return {
        "permits": _permit_summary(p_rows, today, tz),
        "revenue": _revenue(conn),
        "inspections": _inspection_counts(conn),
        "contractors": _contractor_counts(conn, today),
        "compliance_programs": _program_counts(conn, today),
        "code_enforcement": _code_enforcement_totals(conn, today, include_code_enforcement),
    }


def _digest_lines(rep: dict) -> list[str]:
    lines = []
    if rep["permits"]["statutory_overdue"] or rep["permits"]["statutory_warning"]:
        lines.append(f"• Permit Decision Deadlines: {rep['permits']['statutory_overdue']} overdue, {rep['permits']['statutory_warning']} due <= 14 days")
    if is_feature_enabled("permits", "contractors") and (rep["contractors"]["blocked"] or rep["contractors"]["expiring_soon"]):
        lines.append(f"• Contractor Licenses: {rep['contractors']['blocked']} non-compliant, {rep['contractors']['expiring_soon']} expiring <= 30 days")
    if is_feature_enabled("permits", "compliance_programs") and (rep["compliance_programs"]["overdue"] or rep["compliance_programs"]["due_soon"]):
        lines.append(f"• Rental & Fire Compliance: {rep['compliance_programs']['overdue']} overdue, {rep['compliance_programs']['due_soon']} due <= 30 days")
    if is_feature_enabled("complaints", "nov_enforcement") and rep["code_enforcement"]["overdue"] is None:
        lines.append("• Code Enforcement Deadlines: unavailable, so check the cases in DocketHall")
    elif is_feature_enabled("complaints", "nov_enforcement") and rep["code_enforcement"]["overdue"]:
        lines.append(f"• Code Enforcement Deadlines: {counted(rep['code_enforcement']['overdue'], 'overdue NOV/reinspection case')}")
    return lines


def run_daily_compliance_digest(
    *,
    include_code_enforcement: bool = True,
    ask: bool = False,
) -> dict:
    """Email what needs attention to the staff who follow permits.

    With `ask`, whoever started it is told how many they are before anything is sent. The daily job has nobody to ask.
    """
    if is_demo_mode() or not is_module_enabled("permits"):
        return {"sent": False, "items": 0}
    with pool.connection() as conn, conn.transaction():
        rep = build_operational_report(conn, include_code_enforcement=include_code_enforcement)
        lines = _digest_lines(rep)
        queued = send_notification_email(
            "permits_updated",
            "Daily Municipal Compliance & Deadline Digest",
            "Daily operational summary of items needing attention:\n\n" + "\n".join(lines),
            link_path="/app#permits-reports",
            actor="",
            conn=conn,
        ) if lines else 0
        if ask and queued:
            ask_first(
                "permits.digest", f"Email the daily digest to {counted(queued, 'staff member')} now?",
                because=[f"It lists {counted(len(lines), 'item')}.", "They also get it every day by themselves."], button="Send Digest",
            )
            refuse_repeat("permits_daily_digest", "The daily digest was")
    return {"sent": bool(queued), "items": len(lines), **({"summary": lines} if lines else {})}


@router.post("/reports/send-daily-digest", response_model=DigestSentOut, response_model_exclude_unset=True)
def trigger_daily_digest(
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Sending daily compliance digest")

    can_ce = has_permission(user, "complaints.manage")
    res = run_daily_compliance_digest(include_code_enforcement=can_ce, ask=True)
    record_event(user["username"], "permits.daily_digest", "permits", "digest", f"Sent={res['sent']}, items={res['items']}")
    return res
