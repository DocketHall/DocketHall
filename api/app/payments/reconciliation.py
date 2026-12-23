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
from fastapi import APIRouter, Depends, HTTPException
from psycopg import sql
from fastapi.responses import Response

from ..civic_time import CITY_TIMEZONE_SQL
from ..auth.roles import has_permission
from ..csv_utils import safe_csv_writer
from ..db import pool
from ..registry import is_module_enabled
from .bills import (
    bill_types_allowed_for,
    parse_bill_types,
    require_bill_type_permission,
    require_billing_staff,
)
from ..money import parse_fee_cents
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


_RECONCILIATION_TOTAL_COLS = ("bill_type", "gl_account_code", "payment_status", "amount_due", "amount_paid")


_RECONCILIATION_BILL_COLS = (
    *_RECONCILIATION_TOTAL_COLS, "reference_number", "account_number", "payer_name", "service_address",
    "description", "paid_at", "payment_method", "payment_ref",
)


def _query_reconciliation_rows(  # noqa: C901, PLR0912, PLR0915
    date_from: str = "",
    date_to: str = "",
    bill_type: str = "",
    payment_status: str = "",
    *,
    user: dict,
    totals: bool = False,
) -> list[dict]:
    """Every matching bill and permit, or with `totals` one row per GL code, status and amount with its `count`."""
    clean_from = _parse_iso_date_param(date_from, "date_from")
    clean_to = _parse_iso_date_param(date_to, "date_to")
    req_types = parse_bill_types(bill_type)
    allowed_bills = bill_types_allowed_for(user)
    can_permits = is_module_enabled("permits") and (
        has_permission(user, "settings.manage") or has_permission(user, "permits.manage")
    )
    if "permit" in req_types and not can_permits:
        raise HTTPException(status_code=403, detail="Insufficient permissions for permit reconciliation")
    req_bills = [t for t in req_types if t != "permit"]
    for req_type in req_bills:
        require_bill_type_permission(user, req_type)

    items: list[dict] = []
    if (req_bills or not req_types) and allowed_bills:
        clauses = [sql.SQL("bill_type = ANY(%s)")]
        params: list = [sorted(allowed_bills)]
        if req_bills:
            clauses.append(sql.SQL("bill_type = ANY(%s)"))
            params.append(req_bills)
        if payment_status.strip():
            clauses.append(sql.SQL("payment_status = %s"))
            params.append(payment_status.strip())
        if clean_from:
            clauses.append(sql.SQL(f"COALESCE(paid_at, created_at) >= (%s::date)::timestamp AT TIME ZONE {CITY_TIMEZONE_SQL}"))
            params.append(clean_from)
        if clean_to:
            clauses.append(sql.SQL(f"COALESCE(paid_at, created_at) < (%s::date + 1)::timestamp AT TIME ZONE {CITY_TIMEZONE_SQL}"))
            params.append(clean_to)
        where = sql.SQL(" AND ").join(clauses)
        cols = _RECONCILIATION_TOTAL_COLS if totals else _RECONCILIATION_BILL_COLS
        col_sql = sql.SQL(", ").join(sql.Identifier(c) for c in cols)
        query = (
            sql.SQL("SELECT {cols}, COUNT(*) FROM municipal_bills WHERE {where} GROUP BY {cols}")
            if totals
            else sql.SQL("SELECT {cols}, 1 FROM municipal_bills WHERE {where} ORDER BY id DESC")
        ).format(cols=col_sql, where=where)
        with pool.connection() as conn:
            rows = conn.execute(query, tuple(params)).fetchall()
        for r in rows:
            item = {**dict(zip(cols, r, strict=False)), "count": r[-1]}
            if item.get("paid_at"):
                item["paid_at"] = item["paid_at"].isoformat()
            items.append(item)

    if can_permits and (not req_types or "permit" in req_types):
        p_clauses = [sql.SQL("p.fee_amount != ''")]
        p_params: list = []
        if payment_status.strip():
            p_clauses.append(sql.SQL("p.payment_status = %s"))
            p_params.append(payment_status.strip())
        if clean_from:
            p_clauses.append(
                sql.SQL(f"COALESCE(paid_ts, p.created_at) >= (%s::date)::timestamp AT TIME ZONE {CITY_TIMEZONE_SQL}")
            )
            p_params.append(clean_from)
        if clean_to:
            p_clauses.append(
                sql.SQL(f"COALESCE(paid_ts, p.created_at) < (%s::date + 1)::timestamp AT TIME ZONE {CITY_TIMEZONE_SQL}")
            )
            p_params.append(clean_to)
        select_sql, tail_sql = (
            ("'', gl_code, '', '', '', '', fee_amount, payment_status, NULL::timestamptz, ledger_paid_cents, COUNT(*) ",
             "GROUP BY gl_code, fee_amount, payment_status, ledger_paid_cents")
            if totals
            else ("permit_number, gl_code, parcel_id, applicant_name, property_address, descr, "
                  "fee_amount, payment_status, paid_ts, ledger_paid_cents, 1 ",
                  "ORDER BY p.id DESC")
        )
        with pool.connection() as conn:
            prows = conn.execute(
                sql.SQL(
                    "WITH permit_paid AS ("
                    "  SELECT p.id, p.permit_number, COALESCE(u.gl_account_code, '') AS gl_code, p.parcel_id, "
                    "  p.applicant_name, p.property_address, p.permit_type_name || ' - ' || p.permit_use_name AS descr, "
                    "  p.fee_amount, p.payment_status, p.created_at, p.updated_at, "
                    "  (SELECT COALESCE(SUM(CASE WHEN e.entry_type = 'payment' THEN e.amount_cents WHEN e.entry_type = 'refund' THEN -e.amount_cents ELSE 0 END), 0) "
                    "   FROM permit_fee_entries e WHERE e.permit_id = p.id) AS ledger_paid_cents, "
                    "  (SELECT MAX(e.paid_at) FROM permit_fee_entries e WHERE e.permit_id = p.id AND e.paid_at IS NOT NULL) AS ledger_paid_at "
                    "  FROM permits p LEFT JOIN permit_uses u ON u.id = p.permit_use_id"
                    "), normalized AS ("
                    "  SELECT *, CASE WHEN ledger_paid_at IS NOT NULL THEN ledger_paid_at WHEN payment_status = 'paid' THEN updated_at ELSE NULL END AS paid_ts "
                    "  FROM permit_paid"
                    ") "
                    "SELECT {select} FROM normalized p WHERE {where} {tail}"
                ).format(select=sql.SQL(select_sql), where=sql.SQL(" AND ").join(p_clauses), tail=sql.SQL(tail_sql)),
                tuple(p_params),
            ).fetchall()
        for r in prows:
            ledger_c = int(r[9] or 0)
            paid_val = f"${ledger_c / 100:.2f}" if ledger_c > 0 else (r[6] if r[7] == "paid" else "")
            items.append({
                "reference_number": r[0],
                "bill_type": "permit",
                "gl_account_code": r[1] or "",
                "account_number": r[2] or "",
                "payer_name": r[3] or "",
                "service_address": r[4] or "",
                "description": r[5] or "Permit Fee",
                "amount_due": r[6] or "",
                "amount_paid": paid_val,
                "payment_status": r[7] or "unpaid",
                "paid_at": r[8].isoformat() if r[8] else None,
                "payment_method": "permit",
                "payment_ref": r[0],
                "count": r[10],
            })
    return items


@router.get("/reconciliation", response_model=ReconciliationOut, response_model_exclude_unset=True)
def get_gl_reconciliation(
    date_from: str = "",
    date_to: str = "",
    bill_type: str = "",
    payment_status: str = "",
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
    date_from: str = "",
    date_to: str = "",
    bill_type: str = "",
    payment_status: str = "",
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
