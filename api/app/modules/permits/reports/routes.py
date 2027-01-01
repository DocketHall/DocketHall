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

"""The permit reports. The operational summary is here; each other report has a module of its own."""

from fastapi import APIRouter, Depends, Response

from ....auth.roles import has_permission
from ....auth.sessions import require_permission
from ....answers.csv_utils import csv_download
from ....db import pool
from . import assessor as assessor_reports, doli as doli_reports, inspector as inspector_reports
from .operational import build_operational_report
from ..staff_answers import PermitReportSummaryOut

router = APIRouter()

@router.get("/reports/summary", response_model=PermitReportSummaryOut, response_model_exclude_unset=True)
def get_operational_report(user: dict = Depends(require_permission("permits.manage"))):
    can_ce = has_permission(user, "complaints.manage")
    with pool.connection() as conn:
        return build_operational_report(conn, include_code_enforcement=can_ce)


@router.get("/reports/summary.csv", response_class=Response)
def export_operational_report_csv(user: dict = Depends(require_permission("permits.manage"))):
    can_ce = has_permission(user, "complaints.manage")
    with pool.connection() as conn:
        rep = build_operational_report(conn, include_code_enforcement=can_ce)
    lines: list[list] = [["Category", "Metric", "Value"]]
    p = rep["permits"]
    lines.append(["Permits", "Total Permits", p["total"]])
    lines.append(["Permits", "Open Permits", p["open"]])
    lines.append(["Permits", "Issued / Closed Permits", p["issued"]])
    lines.append(["Permits", "Avg Turnaround (Days)", p["avg_turnaround_days"]])
    lines.append(["Permits", "Total Estimated Valuation ($)", f"{p['total_estimated_value']:.2f}"])
    rv = rep["revenue"]
    lines.append(["Revenue", "Fees Assessed ($)", f"{rv['fees_assessed_cents'] / 100:.2f}"])
    lines.append(["Revenue", "Payments Collected ($)", f"{rv['payments_cents'] / 100:.2f}"])
    lines.append(["Revenue", "Waivers ($)", f"{rv['waivers_cents'] / 100:.2f}"])
    lines.append(["Revenue", "Balance Due ($)", f"{rv['balance_due_cents'] / 100:.2f}"])
    lines.append(["Revenue", "Not Collected ($)", f"{rv['not_collected_cents'] / 100:.2f}"])
    lines.append(["Revenue", "Consultant Costs Charged to Escrow ($)", f"{rv['escrow_charged_cents'] / 100:.2f}"])
    lines.append(["Revenue", "Consultant Costs Above Escrow ($)", f"{rv['escrow_shortfall_cents'] / 100:.2f}"])
    lines.append(["Revenue", "Escrow Held ($)", f"{rv['escrow_held_cents'] / 100:.2f}"])
    ins = rep["inspections"]
    lines.append(["Inspections", "Scheduled", ins["scheduled"]])
    lines.append(["Inspections", "Passed", ins["passed"]])
    lines.append(["Inspections", "Failed", ins["failed"]])
    ct = rep["contractors"]
    lines.append(["Contractors", "Compliant", ct["compliant"]])
    lines.append(["Contractors", "Blocked / Non-Compliant", ct["blocked"]])
    cp = rep["compliance_programs"]
    lines.append(["Recurring Compliance", "Overdue", cp["overdue"]])
    lines.append(["Recurring Compliance", "Due <= 30d", cp["due_soon"]])
    ce = rep["code_enforcement"]
    lines.append(["Code Enforcement", "Open Cases", "Unavailable" if ce["open"] is None else ce["open"]])
    lines.append(["Code Enforcement", "Overdue Deadlines", "Unavailable" if ce["overdue"] is None else ce["overdue"]])
    return csv_download("dockethall-operational-report.csv", lines, log=None)


router.include_router(doli_reports.router)
router.include_router(assessor_reports.router)
router.include_router(inspector_reports.router)
