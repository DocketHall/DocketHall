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

"""The SQL behind the permit reports."""
from __future__ import annotations

import json
from datetime import date
from zoneinfo import ZoneInfo

from psycopg import sql

from ....db.rows import Conn, Row
from ..access import SUBMITTED_AT
from ..contractors.licenses import _CONTRACTOR_COLS
from ..queries import _COMP_COLS
from ..schema import CITY_ACTION_PERMIT_STATUSES


def _between(day: sql.Composable, start_date: date | None, end_date: date | None) -> tuple[list[sql.Composable], list]:
    """The conditions that keep the days asked for, and their values."""
    clauses: list[sql.Composable] = []
    params: list = []
    if start_date is not None:
        clauses.append(sql.SQL("{} >= %s").format(day))
        params.append(start_date)
    if end_date is not None:
        clauses.append(sql.SQL("{} <= %s").format(day))
        params.append(end_date)
    return clauses, params


def permits_for_assessor(
    conn: Conn, tz: ZoneInfo, date_field: str, start_date: date | None, end_date: date | None, status: str, *, limit: int,
) -> list[Row]:
    """The permits "issued", "closed" or "filed" on these days, newest first."""
    column = {"closed": "closed_at", "filed": "created_at"}.get(date_field, "issued_at")
    day = sql.SQL("(p.{} AT TIME ZONE {})::date").format(sql.Identifier(column), sql.Literal(tz.key))
    clauses: list[sql.Composable] = []
    params: list = []
    if status in ("issued", "closed"):
        clauses.append(sql.SQL("p.status = %s"))
        params.append(status)
    elif status == "all_statuses":
        clauses.append(sql.SQL("p.status <> 'draft'"))
    else:
        clauses.append(sql.SQL("p.status IN ('issued', 'closed')"))
    on_days, days = _between(day, start_date, end_date)
    return conn.execute(
        sql.SQL(
            "SELECT p.permit_number, p.parcel_id, p.property_address, p.owner_name, "
            "       p.permit_type_name, p.permit_use_name, p.project_description, "
            "       p.estimated_value_cents, p.created_at, p.issued_at, p.closed_at, "
            "       p.assessment_final_date, p.status "
            "FROM permits p WHERE {} "
            "ORDER BY COALESCE(p.issued_at, p.created_at) DESC, p.id DESC "
            "LIMIT %s"
        ).format(sql.SQL(" AND ").join([*clauses, *on_days])),
        [*params, *days, limit],
    ).fetchall()


def permits_for_inspectors(
    conn: Conn, tz: ZoneInfo, status: str, start_date: date | None, end_date: date | None, *, limit: int,
) -> list[Row]:
    """Issued permits and those that the city has to act on, by the day they were issued, or else filed."""
    day = sql.SQL("(COALESCE(p.issued_at, p.created_at) AT TIME ZONE {})::date").format(sql.Literal(tz.key))
    clauses: list[sql.Composable] = [sql.SQL("p.status = ANY({})").format(sql.Literal([*CITY_ACTION_PERMIT_STATUSES, "issued"]))]
    if status == "issued":
        clauses.append(sql.SQL("p.status = 'issued'"))
    elif status == "as_built_pending":
        clauses.append(sql.SQL("p.as_built_status IN ('pending_submission', 'under_review', 'revision_requested')"))
    elif status == "inspection_requested":
        clauses.append(sql.SQL("EXISTS (SELECT 1 FROM permit_inspections pi WHERE pi.permit_id = p.id AND pi.result = 'scheduled')"))
    on_days, days = _between(day, start_date, end_date)
    return conn.execute(
        sql.SQL(
            "SELECT p.id, p.permit_number, p.property_address, p.applicant_name, p.applicant_phone, "
            "       p.contractor_name, p.permit_type_name, p.permit_use_name, p.project_description, "
            "       p.issued_at, p.as_built_status, p.review_notes, p.status, p.assigned_to "
            "FROM permits p WHERE {} "
            "ORDER BY p.status ASC, p.property_address ASC, p.id DESC "
            "LIMIT %s"
        ).format(sql.SQL(" AND ").join([*clauses, *on_days])),
        [*days, limit],
    ).fetchall()


def scheduled_inspections(conn: Conn, permit_ids: list[int]) -> list[Row]:
    return conn.execute(
        "SELECT permit_id, inspection_type, scheduled_date, inspector "
        "FROM permit_inspections WHERE permit_id = ANY(%s) AND result = 'scheduled' ORDER BY id ASC",
        (permit_ids,),
    ).fetchall()


def save_ledger_config(conn: Conn, config: dict) -> None:
    conn.execute(
        "INSERT INTO permit_portal_settings (id, ledger_config, updated_at) "
        "VALUES (1, %s::jsonb, now()) "
        "ON CONFLICT (id) DO UPDATE SET ledger_config = EXCLUDED.ledger_config, updated_at = now()",
        (json.dumps(config),),
    )


# ------------------------------------------------------------------ the operational report


def every_permit_with_deadline(conn: Conn) -> list[Row]:
    """With the days that its type gives the city to decide."""
    return conn.execute(
        "SELECT permits.id, permits.status, permits.permit_type_name, permits.estimated_value_cents, permits.created_at, permits.issued_at, "
        f"permits.planning_data, t.decision_days, t.decision_days_extended, {SUBMITTED_AT} "
        "FROM permits LEFT JOIN permit_types t ON t.id = permits.permit_type_id ORDER BY permits.id ASC"
    ).fetchall()


def fees_of_received_permits(conn: Conn) -> list[Row]:
    return conn.execute("SELECT id, status, fee_amount_cents, payment_status FROM permits WHERE status <> 'draft'").fetchall()


def inspections_by_result(conn: Conn) -> dict[str, int]:
    rows = conn.execute("SELECT result, COUNT(*) AS n FROM permit_inspections GROUP BY result").fetchall()
    return {r["result"]: int(r["n"]) for r in rows}


def every_contractor(conn: Conn) -> list[Row]:
    return conn.execute(sql.SQL("SELECT {} FROM contractor_licenses").format(sql.SQL(_CONTRACTOR_COLS))).fetchall()


def every_program(conn: Conn) -> list[Row]:
    return conn.execute(sql.SQL("SELECT {} FROM recurring_compliance_programs").format(sql.SQL(_COMP_COLS))).fetchall()
