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

"""General ledger reconciliation report."""
import io
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg import sql
from fastapi.responses import Response

from ..civic_time import CITY_TIMEZONE_SQL
from ..auth.roles import has_permission
from ..csv_utils import safe_csv_writer
from ..db import pool
from ..payable import FeeLines
from ..registry import get_all_registered_modules, is_module_enabled
from .bills import (
    bill_types_allowed_for,
    parse_bill_types,
    require_bill_type_permission,
    require_billing_staff,
)
from ..money import format_cents, parse_fee_cents
from .models import ReconciliationOut

router = APIRouter()


def _parse_iso_date_param(raw: str, name: str) -> str:
    cleaned = (raw or "").strip()
    if not cleaned:
        return ""
    try:
        return date.fromisoformat(cleaned).isoformat()
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid {name}: expected YYYY-MM-DD") from None


_RECONCILIATION_TOTAL_COLS = ("bill_type", "gl_account_code", "payment_status", "amount_due_cents", "amount_paid_cents")


_RECONCILIATION_BILL_COLS = (
    *_RECONCILIATION_TOTAL_COLS, "reference_number", "account_number", "payer_name", "service_address",
    "description", "paid_at", "payment_method", "payment_ref",
)


# When a bill was paid: in full, or else its latest payment that staff did not void.
_PAID_AT = (
    "COALESCE(paid_at, CASE WHEN amount_paid_cents > 0 THEN (SELECT MAX(made.created_at) FROM ("
    "SELECT t.kind, t.created_at, LEAD(t.kind) OVER (ORDER BY t.id) AS next_kind "
    "FROM bill_transactions t WHERE t.bill_id = municipal_bills.id) made "
    "WHERE made.kind = 'payment' AND made.next_kind IS DISTINCT FROM 'void') END)"
)


def _fees_requested(user: dict, req_types: list[str]) -> tuple[list[FeeLines], list[str]]:
    """The modules' own fees to include, and the requested types that are bills."""
    chosen: list[FeeLines] = []
    kinds: set[str] = set()
    for module in get_all_registered_modules():
        fees = module.billing.fee_lines
        if not fees:
            continue
        kinds.add(fees.bill_type)
        allowed = is_module_enabled(module.id) and (
            has_permission(user, "billing.manage") or has_permission(user, fees.permission)
        )
        if fees.bill_type in req_types and not allowed:
            raise HTTPException(status_code=403, detail=f"Insufficient permissions for {fees.bill_type} reconciliation")
        if allowed and (not req_types or fees.bill_type in req_types):
            chosen.append(fees)
    return chosen, [t for t in req_types if t not in kinds]


def _bill_rows(
    allowed_bills: set[str], req_bills: list[str], clean_from: str, clean_to: str, payment_status: str, totals: bool
) -> list[dict]:
    items: list[dict] = []
    clauses = [sql.SQL("bill_type = ANY(%s)")]
    params: list = [sorted(allowed_bills)]
    if req_bills:
        clauses.append(sql.SQL("bill_type = ANY(%s)"))
        params.append(req_bills)
    if payment_status:
        clauses.append(sql.SQL("payment_status = %s"))
        params.append(payment_status)
    if clean_from:
        clauses.append(sql.SQL(f"COALESCE({_PAID_AT}, created_at) >= (%s::date)::timestamp AT TIME ZONE {CITY_TIMEZONE_SQL}"))
        params.append(clean_from)
    if clean_to:
        clauses.append(sql.SQL(f"COALESCE({_PAID_AT}, created_at) < (%s::date + 1)::timestamp AT TIME ZONE {CITY_TIMEZONE_SQL}"))
        params.append(clean_to)
    where = sql.SQL(" AND ").join(clauses)
    cols = _RECONCILIATION_TOTAL_COLS if totals else _RECONCILIATION_BILL_COLS
    col_sql = sql.SQL(", ").join(sql.SQL(f"{_PAID_AT} AS paid_at") if c == "paid_at" else sql.Identifier(c) for c in cols)
    query = (
        sql.SQL("SELECT {cols}, COUNT(*) AS count FROM municipal_bills WHERE {where} GROUP BY {cols}")
        if totals
        else sql.SQL("SELECT {cols}, 1 AS count FROM municipal_bills WHERE {where} ORDER BY id DESC")
    ).format(cols=col_sql, where=where)
    with pool.connection() as conn:
        rows = conn.execute(query, tuple(params)).fetchall()
    for r in rows:
        item = {**{c: r[c] for c in cols}, "count": r["count"]}
        item["amount_due"] = format_cents(item.pop("amount_due_cents"))
        item["amount_paid"] = format_cents(item.pop("amount_paid_cents"))
        if item.get("paid_at"):
            item["paid_at"] = item["paid_at"].isoformat()
        items.append(item)
    return items


def _query_reconciliation_rows(
    date_from: str = "",
    date_to: str = "",
    bill_type: str = "",
    payment_status: str = "",
    *,
    user: dict,
    totals: bool = False,
) -> list[dict]:
    """Every matching bill and fee, or with `totals` one row per GL code, status and amount with its `count`."""
    clean_from = _parse_iso_date_param(date_from, "date_from")
    clean_to = _parse_iso_date_param(date_to, "date_to")
    req_types = parse_bill_types(bill_type)
    allowed_bills = bill_types_allowed_for(user)
    fees_requested, req_bills = _fees_requested(user, req_types)
    for req_type in req_bills:
        require_bill_type_permission(user, req_type)

    status = payment_status.strip()
    items: list[dict] = []
    if (req_bills or not req_types) and allowed_bills:
        items += _bill_rows(allowed_bills, req_bills, clean_from, clean_to, status, totals)
    for fees in fees_requested:
        with pool.connection() as conn:
            items += fees.lines(conn, clean_from, clean_to, status, totals)
    return items


@router.get("/reconciliation", response_model=ReconciliationOut, response_model_exclude_unset=True)
def get_gl_reconciliation(
    date_from: Annotated[str, Query(max_length=32)] = "",
    date_to: Annotated[str, Query(max_length=32)] = "",
    bill_type: Annotated[str, Query(max_length=64)] = "",
    payment_status: Annotated[str, Query(max_length=64)] = "",
    user: dict = Depends(require_billing_staff),
):
    """Summarize billed and collected totals grouped by GL account code."""
    items = _query_reconciliation_rows(date_from, date_to, bill_type, payment_status, user=user, totals=True)
    groups: dict[str, dict] = {}
    for b in items:
        gl = (b.get("gl_account_code") or "").strip() or "(Unassigned)"
        g = groups.setdefault(
            gl,
            {"gl_account_code": gl, "count": 0, "billed_cents": 0, "collected_cents": 0},
        )
        g["count"] += b["count"]
        billed_c = parse_fee_cents(b.get("amount_due") or "")
        paid_c = parse_fee_cents(b.get("amount_paid") or "")
        if b.get("payment_status") == "paid" and paid_c < billed_c:
            paid_c = billed_c
        if b.get("payment_status") == "rolled_over":
            billed_c = paid_c  # the unpaid rest is billed again on the next statement
        g["billed_cents"] += billed_c * b["count"]
        g["collected_cents"] += paid_c * b["count"]

    summary = []
    for g in sorted(groups.values(), key=lambda x: x["gl_account_code"]):
        out_c = max(0, g["billed_cents"] - g["collected_cents"])
        summary.append({
            "gl_account_code": g["gl_account_code"],
            "count": g["count"],
            "billed": f"${g['billed_cents'] / 100:,.2f}",
            "collected": f"${g['collected_cents'] / 100:,.2f}",
            "outstanding": f"${out_c / 100:,.2f}",
        })
    return {"summary": summary, "total_rows": sum(g["count"] for g in groups.values())}


@router.get("/reconciliation.csv")
def export_gl_reconciliation_csv(
    date_from: Annotated[str, Query(max_length=32)] = "",
    date_to: Annotated[str, Query(max_length=32)] = "",
    bill_type: Annotated[str, Query(max_length=64)] = "",
    payment_status: Annotated[str, Query(max_length=64)] = "",
    user: dict = Depends(require_billing_staff),
):
    """Export accounting reconciliation batch CSV with GL account codes."""

    items = _query_reconciliation_rows(date_from, date_to, bill_type, payment_status, user=user)
    buf = io.StringIO()
    w = safe_csv_writer(buf)
    w.writerow([
        "Reference #", "Bill Type", "GL Account Code", "Account #",
        "Payer Name", "Service Address", "Description",
        "Amount Due", "Amount Paid", "Payment Status",
        "Paid At", "Payment Method", "Payment Ref",
    ])
    for b in items:
        w.writerow([
            b.get("reference_number", ""),
            b.get("bill_type", ""),
            b.get("gl_account_code", ""),
            b.get("account_number", ""),
            b.get("payer_name", ""),
            b.get("service_address", ""),
            b.get("description", ""),
            b.get("amount_due", ""),
            b.get("amount_paid", ""),
            b.get("payment_status", ""),
            b.get("paid_at") or "",
            b.get("payment_method", ""),
            b.get("payment_ref", ""),
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="dockethall-gl-reconciliation.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
