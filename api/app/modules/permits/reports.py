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
import io

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from ...auth.roles import has_permission
from ...auth.sessions import require_permission
from ...csv_utils import safe_csv_writer
from ...db import pool
from . import assessor_reports, doli_reports, inspector_reports
from .operational_report import build_operational_report

router = APIRouter()

@router.get("/reports/summary")
def get_operational_report(user: dict = Depends(require_permission("permits.manage"))):
    can_ce = has_permission(user, "complaints.manage")
    with pool.connection() as conn:
        return build_operational_report(conn, include_code_enforcement=can_ce)


@router.get("/reports/summary.csv")
def export_operational_report_csv(user: dict = Depends(require_permission("permits.manage"))):
    can_ce = has_permission(user, "complaints.manage")
    with pool.connection() as conn:
        rep = build_operational_report(conn, include_code_enforcement=can_ce)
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
    w.writerow(["Revenue", "Not Collected ($)", f"{rv['not_collected_cents'] / 100:.2f}"])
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
    w.writerow(["Code Enforcement", "Open Cases", "Unavailable" if ce["open"] is None else ce["open"]])
    w.writerow(["Code Enforcement", "Overdue Deadlines", "Unavailable" if ce["overdue"] is None else ce["overdue"]])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="dockethall-operational-report.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


router.include_router(doli_reports.router)
router.include_router(assessor_reports.router)
router.include_router(inspector_reports.router)
