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

"""The building inspection summary: on screen, as CSV and as PDF."""
from datetime import date
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from psycopg import sql

from ...auth.sessions import require_permission
from ...values.civic_time import city_timezone
from ...answers.csv_utils import MOST_ROWS, Downloaded, csv_download, log_download, rows_that_fit
from ...values.dates import long_date, parse_optional_date
from ...db import pool
from ...pdf.file_names import named_for_title
from ...db.rows import Conn, Row
from .report_common import BAD_DATE
from .report_pdf import render_landscape_table_pdf
from .schema import CITY_ACTION_PERMIT_STATUSES
from ...text.words import words_for, counted
from .staff_answers import InspectorReportOut

router = APIRouter()



def _inspector_clauses(tz: ZoneInfo, status: str, start_date: date | None, end_date: date | None) -> tuple[sql.Composable, list]:
    local_date = sql.SQL("(COALESCE(p.issued_at, p.created_at) AT TIME ZONE {})::date").format(sql.Literal(tz.key))
    clauses: list[sql.Composable] = [sql.SQL("p.status = ANY({})").format(sql.Literal([*CITY_ACTION_PERMIT_STATUSES, "issued"]))]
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
    return where_sql, params


def _scheduled_inspections(conn: Conn, permit_ids: list[int], insp_filter: str) -> dict[int, list[str]]:
    """What is still to be inspected on each permit, by the inspector asked for if one was."""
    pending: dict[int, list[str]] = {}
    if not permit_ids:
        return pending
    i_rows = conn.execute(
        "SELECT permit_id, inspection_type, scheduled_date, inspector "
        "FROM permit_inspections WHERE permit_id = ANY(%s) AND result = 'scheduled' ORDER BY id ASC",
        (permit_ids,),
    ).fetchall()
    for row in i_rows:
        sdate = row["scheduled_date"]
        insp_name = row["inspector"]
        if insp_filter and insp_name and insp_filter.lower() not in insp_name.lower():
            continue
        lbl = row["inspection_type"] + (f" ({long_date(sdate)})" if sdate else "") + (f" [{insp_name}]" if insp_name else "")
        pending.setdefault(row["permit_id"], []).append(lbl)
    return pending


def _inspector_row(r: Row, pending: list[str], tz: ZoneInfo) -> dict:
    contact_parts = [x for x in (r["applicant_name"], r["contractor_name"], r["applicant_phone"]) if x]
    return {
        "permit_number": r["permit_number"],
        "property_address": r["property_address"] or "",
        "contact": " / ".join(contact_parts),
        "permit_type": " — ".join(x for x in (r["permit_type_name"], r["permit_use_name"]) if x),
        "scope_summary": r["project_description"] or "",
        "issued_date": r["issued_at"].astimezone(tz).date().isoformat() if r["issued_at"] else "",
        "pending_inspections": "; ".join(pending),
        "as_built_status": words_for("as_built_status", r["as_built_status"] or "not_required"),
        "latest_note": r["review_notes"] or "",
        "status": r["status"] or "",
    }


def _build_inspector_rows(
    conn: Conn,
    inspector: str,
    status: str,
    start_date: date | None,
    end_date: date | None,
) -> tuple[list[dict], bool]:
    """The rows, and whether the read limit was reached, which the inspector filter would otherwise hide."""
    tz = city_timezone(conn)
    insp_filter = inspector.strip()
    where_sql, params = _inspector_clauses(tz, status, start_date, end_date)
    rows = conn.execute(
        sql.SQL(
            "SELECT p.id, p.permit_number, p.property_address, p.applicant_name, p.applicant_phone, "
            "       p.contractor_name, p.permit_type_name, p.permit_use_name, p.project_description, "
            "       p.issued_at, p.as_built_status, p.review_notes, p.status, p.assigned_to "
            "FROM permits p WHERE {} "
            "ORDER BY p.status ASC, p.property_address ASC, p.id DESC "
            "LIMIT %s"
        ).format(where_sql),
        [*params, MOST_ROWS + 1],
    ).fetchall()
    rows, cut = rows_that_fit(rows)
    pending = _scheduled_inspections(conn, [r["id"] for r in rows], insp_filter)

    out = []
    for r in rows:
        if insp_filter:
            has_matching_insp = r["id"] in pending
            assigned_match = insp_filter.lower() in (r["assigned_to"] or "").lower()
            if not (has_matching_insp or assigned_match):
                continue
        out.append(_inspector_row(r, pending.get(r["id"], []), tz))
    return out, cut


@router.get("/reports/inspector", response_model=InspectorReportOut, response_model_exclude_unset=True)
def get_inspector_report(
    inspector: str = Query("", max_length=120),
    status: Literal["issued", "inspection_requested", "as_built_pending", "all"] = "all",
    start_date: str = Query("", max_length=32),
    end_date: str = Query("", max_length=32),
    _: dict = Depends(require_permission("permits.manage")),
):
    sd = parse_optional_date(start_date, BAD_DATE)
    ed = parse_optional_date(end_date, BAD_DATE)
    with pool.connection() as conn:
        rows, cut = _build_inspector_rows(conn, inspector, status, sd, ed)
    return {"rows": rows, "count": len(rows), "cut_short": cut}


def _downloaded(user: dict, rows: list[dict], kind: str) -> Downloaded:
    return Downloaded(user["username"], "permits.report_export", "permits", "inspector", f"Exported the inspection summary as {kind} ({counted(len(rows), 'permit')})")


@router.get("/reports/inspector.csv", response_class=Response)
def export_inspector_report_csv(
    inspector: str = Query("", max_length=120),
    status: Literal["issued", "inspection_requested", "as_built_pending", "all"] = "all",
    start_date: str = Query("", max_length=32),
    end_date: str = Query("", max_length=32),
    user: dict = Depends(require_permission("permits.manage")),
):
    sd = parse_optional_date(start_date, BAD_DATE)
    ed = parse_optional_date(end_date, BAD_DATE)
    with pool.connection() as conn:
        rows, cut = _build_inspector_rows(conn, inspector, status, sd, ed)
    lines: list[list] = [[
        "Permit #",
        "Property Address",
        "Applicant / Contractor Name & Phone",
        "Permit Type",
        "Scope Summary",
        "Issued Date",
        "Open / Pending Inspections",
        "As-Built Status",
        "Latest Staff Note",
    ]]
    for r in rows:
        lines.append([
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
    return csv_download("building-inspection-summary.csv", lines, cut_short=cut, log=_downloaded(user, rows, "CSV"))


@router.get("/reports/inspector.pdf", response_class=Response)
def export_inspector_report_pdf(
    inspector: str = Query("", max_length=120),
    status: Literal["issued", "inspection_requested", "as_built_pending", "all"] = "all",
    start_date: str = Query("", max_length=32),
    end_date: str = Query("", max_length=32),
    user: dict = Depends(require_permission("permits.manage")),
):
    sd = parse_optional_date(start_date, BAD_DATE)
    ed = parse_optional_date(end_date, BAD_DATE)
    with pool.connection() as conn:
        rows, cut = _build_inspector_rows(conn, inspector, status, sd, ed)
    subtitle = f"Inspector: {inspector or 'All'} · Filter: {status} · Total: {len(rows)} (grouped by status & street)"
    pdf_bytes = render_landscape_table_pdf(
        "Active Building Inspection Summary",
        subtitle,
        ["Permit #", "Address", "Applicant / Contractor", "Permit Type", "Scope", "Issued", "Pending Inspections", "As-Built", "Staff Note"],
        [
            [
                r["permit_number"], r["property_address"], r["contact"], r["permit_type"],
                r["scope_summary"], r["issued_date"], r["pending_inspections"],
                r["as_built_status"], r["latest_note"],
            ]
            for r in rows
        ],
        read_limit_reached=cut,
    )
    log_download(_downloaded(user, rows, "PDF"))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": named_for_title(pdf_bytes, "building-inspection-summary"),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
