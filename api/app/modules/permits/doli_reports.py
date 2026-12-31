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

"""The routes of the building inspector's ledger: on screen, as CSV and as PDF, and its settings."""
import json
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from ...values.money import format_dollars
from ...audit import record_audit
from ...auth.sessions import require_permission
from ...values.civic_time import city_now
from ...answers.csv_utils import Downloaded, csv_download, log_download
from ...db import pool
from ...pdf.file_names import named_for_title
from .doli_ledger import LedgerConfigIn, build_doli_report, normalize_ledger_config
from .report_common import fmt_mdy
from .report_pdf import render_landscape_table_pdf
from ...text.words import counted
from .staff_answers import LedgerReportOut, LedgerSettingsOut

router = APIRouter()

@dataclass(frozen=True)
class _Style:
    """How the CSV file and the PDF differ: three headings, money, and the paid column."""

    license_header: str
    issued_header: str
    finaled_header: str
    money: Callable[[float], str]
    paid: Callable[[dict], str]
    paid_total: Callable[[float], str]


@dataclass(frozen=True)
class _Column:
    header: str
    cell: Callable[[dict], str]
    total: str = ""
    shown: bool = True


def _paid_word(r: dict) -> str:
    return "Yes" if r["is_paid"] else "Partly" if r["paid"] else "No" if r["city_fee"] + r["plan_check_fee"] + r["surcharge"] else "No charge"


_CSV = _Style(
    "Contractor License #", "Date Issued", "Date Finaled",
    money=lambda v: f"{v:.2f}", paid=lambda r: r["paid_mark"], paid_total=lambda v: f"{v:.2f}",
)
_PDF = _Style(
    "License #", "Issued", "Finaled",
    money=lambda v: format_dollars(v), paid=_paid_word, paid_total=lambda _v: "",
)


def _ledger_table(rep: dict, style: _Style, total_label: str) -> tuple[list[str], list[list[str]], list[str]]:
    """The ledger's headings, rows and totals line, with the columns that the city chose."""
    cfg = rep["config"]
    t = rep["totals"]
    money = style.money

    def amount(header: str, key: str, shown: bool = True) -> _Column:
        return _Column(header, lambda r: money(r[key]), money(t[key]), shown)

    every = [
        _Column("Permit #", lambda r: r["permit_number"]),
        _Column("Permit Type", lambda r: r["permit_type"]),
        _Column("Name", lambda r: r["name"]),
        _Column(style.license_header, lambda r: r["contractor_license"], shown=cfg["include_contractor_license"]),
        _Column("Project Address", lambda r: r["project_address"]),
        _Column(style.issued_header, lambda r: fmt_mdy(r["date_issued"])),
        _Column("Valuation", lambda r: money(r["valuation"]) if r["valuation"] > 0 else "N/A", money(t["valuation"]), cfg["include_valuation"]),
        amount("City Fee", "city_fee"),
        amount(f"City Fee ({cfg['city_fee_split'] * 100:g}%)", "city_fee_75", cfg["include_city_fee_split"]),
        amount("Plan Ck.", "plan_check_fee", cfg["include_plan_check"]),
        amount(f"Plan Ck. ({cfg['plan_check_split'] * 100:g}%)", "plan_check_fee_75", cfg["include_plan_check"] and cfg["include_plan_check_split"]),
        amount("Surcharge", "surcharge", cfg["include_surcharge"]),
        _Column("Paid", style.paid, style.paid_total(t["paid"]), cfg["include_paid"]),
        _Column(style.finaled_header, lambda r: fmt_mdy(r["date_finaled"]), shown=cfg["include_date_finaled"]),
    ]
    columns = [c for c in every if c.shown]
    return (
        [c.header for c in columns],
        [[c.cell(r) for c in columns] for r in rep["rows"]],
        [total_label] + [c.total for c in columns[1:]],
    )


@router.get("/reports/doli", response_model=LedgerReportOut, response_model_exclude_unset=True)
def get_doli_report(
    year: int | None = Query(default=None, ge=2000, le=2100),
    quarter: int | None = Query(default=None, ge=0, le=4),
    _: dict = Depends(require_permission("permits.manage")),
):
    """Quarterly or annual MN DOLI permit & contractor ledger report."""
    with pool.connection() as conn:
        target_year = year if year is not None else city_now(conn).year
        return build_doli_report(conn, target_year, quarter or None)


@router.put("/reports/doli/config", response_model=LedgerSettingsOut, response_model_exclude_unset=True)
def update_doli_report_config(
    body: LedgerConfigIn,
    user: dict = Depends(require_permission("permits.manage")),
):
    """Update configurable split ratios, surcharge rate, and columns for the Permit & Contractor ledger."""
    cfg = normalize_ledger_config(body.model_dump())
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
            conn=conn,
        )
    return cfg


def _downloaded(user: dict, rep: dict, kind: str) -> Downloaded:
    summary = f"Exported the permit and fee report for {rep['period_label']} as {kind} ({counted(len(rep['rows']), 'permit')})"
    return Downloaded(user["username"], "permits.report_export", "permits", "doli", summary)


@router.get("/reports/doli.csv", response_class=Response)
def export_doli_report_csv(
    year: int | None = Query(default=None, ge=2000, le=2100),
    quarter: int | None = Query(default=None, ge=0, le=4),
    user: dict = Depends(require_permission("permits.manage")),
):
    """Export quarterly or annual building inspector fee & permit ledger as CSV."""
    with pool.connection() as conn:
        target_year = year if year is not None else city_now(conn).year
        rep = build_doli_report(conn, target_year, quarter or None)
    headers, data_rows, tot_line = _ledger_table(rep, _CSV, "Totals")
    lines: list[list] = [[rep["city_title"], rep["period_label"]]]
    lines.append(headers)
    lines.extend(data_rows)
    lines.append(tot_line)
    lines.append(["Total Fees (Inspector Split)", f"{rep['totals']['total_inspector_fees']:.2f}"])
    q_suffix = f"Q{rep['quarter']}" if rep["quarter"] else "annual"
    return csv_download(f"inspector-fee-report-{target_year}-{q_suffix}.csv", lines, log=_downloaded(user, rep, "CSV"))


@router.get("/reports/doli.pdf", response_class=Response)
def export_doli_report_pdf(
    year: int | None = Query(default=None, ge=2000, le=2100),
    quarter: int | None = Query(default=None, ge=0, le=4),
    user: dict = Depends(require_permission("permits.manage")),
):
    """Export quarterly or annual building inspector fee & permit ledger as landscape PDF."""
    with pool.connection() as conn:
        target_year = year if year is not None else city_now(conn).year
        rep = build_doli_report(conn, target_year, quarter or None)
    headers, data_rows, tot_line = _ledger_table(rep, _PDF, "Total")
    t = rep["totals"]

    subtitle = (
        f"{rep['period_label']} · Permits: {len(rep['rows'])} · "
        f"Total Inspector Fees: {format_dollars(t['total_inspector_fees'])}"
    )
    pdf_bytes = render_landscape_table_pdf(
        f"{rep['city_title']} — Building Inspector Permit & Fee Report",
        subtitle,
        headers,
        data_rows,
        totals=tot_line,
        file_title=f"{rep['city_title']} — Building Inspector Permit & Fee Report, {rep['period_label']}",
    )
    log_download(_downloaded(user, rep, "PDF"))
    q_suffix = f"Q{rep['quarter']}" if rep["quarter"] else "annual"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": named_for_title(pdf_bytes, f"inspector-fee-report-{target_year}-{q_suffix}", suffix=rep["period_label"]),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
