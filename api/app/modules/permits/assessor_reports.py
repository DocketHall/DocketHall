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

"""The assessor's permit log: on screen, as CSV and as PDF."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from psycopg import sql

from ...auth.sessions import require_permission
from ...values.civic_time import city_timezone
from ...answers.csv_utils import MOST_ROWS, Downloaded, csv_download, log_download, rows_that_fit
from ...values.dates import in_words, parse_optional_date, shown_date
from ...db import pool
from ...values.money import format_cents, format_dollars
from ...pdf.file_names import named_for_title
from ...db.rows import Conn
from .report_common import BAD_DATE, fmt_mdy, get_city_title
from .report_pdf import render_landscape_table_pdf
from ...text.words import counted
from .staff_answers import AssessorReportOut

router = APIRouter()

def _assessor_period_label(start_date: date | None, end_date: date | None) -> str:
    if start_date is None and end_date is None:
        return "All Dates"
    if start_date and end_date and start_date.year == end_date.year:
        return str(start_date.year)
    return f"{in_words(start_date) or 'Start'} to {in_words(end_date) or 'Present'}"


def _build_assessor_rows(
    conn: Conn,
    date_field: str,
    start_date: date | None,
    end_date: date | None,
    status: str,
) -> tuple[list[dict], bool]:
    tz = city_timezone(conn)
    column = {"closed": "closed_at", "filed": "created_at"}.get(date_field, "issued_at")
    col_sql = sql.SQL("(p.{} AT TIME ZONE {})::date").format(sql.Identifier(column), sql.Literal(tz.key))
    clauses: list[sql.Composable] = []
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
            "       p.estimated_value_cents, p.created_at, p.issued_at, p.closed_at, "
            "       p.assessment_final_date, p.status "
            "FROM permits p WHERE {} "
            "ORDER BY COALESCE(p.issued_at, p.created_at) DESC, p.id DESC "
            "LIMIT %s"
        ).format(where_sql),
        [*params, MOST_ROWS + 1],
    ).fetchall()
    rows, cut = rows_that_fit(rows)
    return [
        {
            "permit_number": r["permit_number"],
            "file_date": r["created_at"].astimezone(tz).date().isoformat() if r["created_at"] else "",
            "status": r["status"] or "",
            "closed_date": r["closed_at"].astimezone(tz).date().isoformat() if r["closed_at"] else "",
            "permit_type": r["permit_type_name"] or "",
            "permit_date": r["issued_at"].astimezone(tz).date().isoformat() if r["issued_at"] else "",
            "owner_name": r["owner_name"] or "",
            "owner_address": r["property_address"] or "",
            "project_value": (r["estimated_value_cents"] or 0) / 100,
            "project_description": r["project_description"] or "",
            "assessment_final_date": r["assessment_final_date"].isoformat() if r["assessment_final_date"] else "",
            # Compatibility fields
            "parcel_id": r["parcel_id"] or "",
            "property_address": r["property_address"] or "",
            "work_type": " — ".join(x for x in (r["permit_type_name"], r["permit_use_name"]) if x),
            "estimated_value": format_cents(r["estimated_value_cents"]),
            "issued_date": r["issued_at"].astimezone(tz).date().isoformat() if r["issued_at"] else "",
        }
        for r in rows
    ], cut


def _downloaded(user: dict, rows: list[dict], kind: str) -> Downloaded:
    return Downloaded(user["username"], "permits.report_export", "permits", "assessor", f"Exported the permit log as {kind} ({counted(len(rows), 'permit')})")


@router.get("/reports/assessor", response_model=AssessorReportOut, response_model_exclude_unset=True)
def get_assessor_report(
    date_field: Literal["issued", "closed", "filed"] = "issued",
    start_date: str = Query("", max_length=32),
    end_date: str = Query("", max_length=32),
    status: Literal["issued", "closed", "all", "all_statuses"] = "all",
    _: dict = Depends(require_permission("permits.manage")),
):
    sd = parse_optional_date(start_date, BAD_DATE)
    ed = parse_optional_date(end_date, BAD_DATE)
    with pool.connection() as conn:
        city_title = get_city_title(conn)
        rows, cut = _build_assessor_rows(conn, date_field, sd, ed, status)
    total_val = round(sum(r["project_value"] for r in rows), 2)
    return {
        "city_title": city_title,
        "rows": rows,
        "count": len(rows),
        "total_project_value": total_val,
        "cut_short": cut,
    }


@router.get("/reports/assessor.csv", response_class=Response)
def export_assessor_report_csv(
    date_field: Literal["issued", "closed", "filed"] = "issued",
    start_date: str = Query("", max_length=32),
    end_date: str = Query("", max_length=32),
    status: Literal["issued", "closed", "all", "all_statuses"] = "all",
    user: dict = Depends(require_permission("permits.manage")),
):
    sd = parse_optional_date(start_date, BAD_DATE)
    ed = parse_optional_date(end_date, BAD_DATE)
    with pool.connection() as conn:
        city_title = get_city_title(conn)
        rows, cut = _build_assessor_rows(conn, date_field, sd, ed, status)
    total_val = round(sum(r["project_value"] for r in rows), 2)
    period_label = _assessor_period_label(sd, ed)
    lines: list[list] = [[f"{city_title} Permit Log for {period_label}"]]
    lines.append([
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
        lines.append([
            r["permit_number"],
            fmt_mdy(r["file_date"]),
            r["status"],
            fmt_mdy(r["closed_date"]),
            r["permit_type"],
            fmt_mdy(r["permit_date"]),
            r["owner_name"],
            r["owner_address"],
            f"{r['project_value']:.2f}",
            r["project_description"],
            fmt_mdy(r["assessment_final_date"]),
        ])
    lines.append(["Total", "", "", "", "", "", "", "", f"{total_val:.2f}", "", ""])
    return csv_download("assessor-permit-log.csv", lines, cut_short=cut, log=_downloaded(user, rows, "CSV"))


@router.get("/reports/assessor.pdf", response_class=Response)
def export_assessor_report_pdf(
    date_field: Literal["issued", "closed", "filed"] = "issued",
    start_date: str = Query("", max_length=32),
    end_date: str = Query("", max_length=32),
    status: Literal["issued", "closed", "all", "all_statuses"] = "all",
    user: dict = Depends(require_permission("permits.manage")),
):
    sd = parse_optional_date(start_date, BAD_DATE)
    ed = parse_optional_date(end_date, BAD_DATE)
    with pool.connection() as conn:
        city_title = get_city_title(conn)
        rows, cut = _build_assessor_rows(conn, date_field, sd, ed, status)
    total_val = round(sum(r["project_value"] for r in rows), 2)
    period_label = _assessor_period_label(sd, ed)
    subtitle = (
        f"Filter: {date_field} date ({in_words(start_date) or 'start'} to {in_words(end_date) or 'present'}) · "
        f"Status: {status} · Total Permits: {len(rows)} · Total Project Value: {format_dollars(total_val)}"
    )
    pdf_rows = [
        [
            r["permit_number"],
            shown_date(r["file_date"]),
            r["status"],
            shown_date(r["closed_date"]),
            r["permit_type"],
            shown_date(r["permit_date"]),
            r["owner_name"],
            r["owner_address"],
            format_dollars(r['project_value']),
            r["project_description"],
            shown_date(r["assessment_final_date"]),
        ]
        for r in rows
    ]
    pdf_bytes = render_landscape_table_pdf(
        f"{city_title} Permit Log for {period_label}",
        subtitle,
        [
            "Permit Number", "File Date", "Status", "Closed Date", "Permit Type",
            "Permit Date", "Owner Name", "Owner Address", "Project Value",
            "Current Use Proposed Changes", "Assessment Final Date",
        ],
        pdf_rows,
        totals=["Total", "", "", "", "", "", "", "", format_dollars(total_val), "", ""],
        read_limit_reached=cut,
    )
    log_download(_downloaded(user, rows, "PDF"))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": named_for_title(pdf_bytes, "assessor-permit-log"),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
