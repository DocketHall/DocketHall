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

"""Configurable Native Online Payments via Stripe Checkout REST API."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from psycopg import sql

from ..civic_time import CITY_TIMEZONE_SQL
from ..auth import has_permission
from ..csv_utils import safe_csv_writer
from ..db import pool
from ..registry import is_module_enabled, is_public_card_enabled


from .bills import (
    _BILL_COLS,
    _allowed_bill_types,
    _parse_bill_types,
    _require_bill_type_permission,
    _require_billing_staff,
    _row_to_bill,
    load_verified_public_bill,
)
from ..money import parse_fee_cents

router = APIRouter()

def _display_date(value: str) -> str:
    """Show a stored YYYY-MM-DD date the way statements print dates (MM/DD/YYYY)."""
    try:
        return date.fromisoformat(str(value or "")).strftime("%m/%d/%Y")
    except ValueError:
        return str(value or "")


def _utility_statement_section_html(bill: dict, *, page_break: bool = False) -> str:
    """Build semantic accessible HTML for one utility billing statement page."""
    from ..pdf_ua import data_table_html, esc, kv_table_html

    meta = bill.get("statement_meta") or {}
    cls = ' class="page-break"' if page_break else ""
    addr_lines = "<br/>".join(
        esc(x) for x in (meta.get("utility_address_line1"), meta.get("utility_address_line2")) if x
    )
    phones = "<br/>".join(
        f"<strong>{esc(lbl)}:</strong> {esc(meta.get(key))}"
        for lbl, key in (
            ("BILLING QUESTIONS", "billing_phone"),
            ("WATER EMERGENCY", "water_emergency_phone"),
            ("SEWER EMERGENCY", "sewer_emergency_phone"),
        )
        if meta.get(key)
    )
    cust_name = meta.get("customer_name") or bill.get("payer_name") or ""
    cust_block = "<br/>".join(
        esc(x) for x in (cust_name, meta.get("mailing_address_line1"), meta.get("mailing_address_line2")) if x
    )
    details = [
        (k, v) for k, v in (
            ("Billing Date", meta.get("billing_date") or ""),
            ("Due Date", _display_date(bill.get("due_date") or meta.get("due_date") or "")),
            ("Account Number", bill.get("account_number") or meta.get("account_number") or ""),
            ("Reference Number", bill.get("reference_number") or ""),
            ("Billing Cycle", str(meta.get("billing_cycle") or "")),
            ("Service Address", bill.get("service_address") or meta.get("service_address") or ""),
            ("Service Period", meta.get("service_period") or ""),
        ) if v
    ]
    bal_rows = [
        ("Previous Balance", meta.get("previous_balance_display") or "$0.00"),
        ("Payments", meta.get("payments_display") or "$0.00"),
        ("Adjustments", meta.get("adjustments_display") or "—"),
    ]
    meters_html = ""
    meters = meta.get("meter_readings") or []
    if meters or meta.get("total_consumption_display"):
        m_rows = [
            [
                m_row.get("meter_id") or "",
                m_row.get("prev_date") or "",
                m_row.get("cur_date") or "",
                m_row.get("prev_read_display") or m_row.get("prev_read") or "",
                m_row.get("cur_read_display") or m_row.get("cur_read") or "",
                m_row.get("consumption_display") or m_row.get("consumption") or "",
            ]
            for m_row in meters
        ]
        if meta.get("total_consumption_display"):
            m_rows.append(["Total", "", "", "", "", meta["total_consumption_display"]])
        meters_html = (
            "<h2>Meter Reading Details</h2>"
            + data_table_html(["Meter ID", "Prev Date", "Cur Date", "Prev Read", "Cur Read", "Consumption"], m_rows)
        )
    items = bill.get("line_items") or [{"label": bill.get("description") or "Municipal Charge", "amount": bill.get("amount_due")}]
    c_rows = [[str(it.get("label") or "Charge"), str(it.get("amount") or "")] for it in items]
    c_rows.append(["Total Due", str(bill.get("amount_due") or "$0.00")])
    after_due = ""
    if meta.get("after_due_date_amount"):
        due_str = _display_date(bill.get("due_date") or meta.get("due_date") or "")
        penalty = meta.get("late_fee_label") or f"{meta.get('late_penalty_pct') or 5}% late payment penalty"
        after_due = (
            f'<p class="small">Amount Due if paid after Due Date of {esc(due_str)} '
            f"(includes a {esc(penalty)}): <strong>{esc(meta['after_due_date_amount'])}</strong></p>"
        )
    promo = f'<div class="box"><strong>{esc(meta["promo_notice"])}</strong></div>' if meta.get("promo_notice") else ""
    remit = "<br/>".join(
        esc(x) for x in (meta.get("remit_to_name"), meta.get("remit_to_address_line1"), meta.get("remit_to_address_line2")) if x
    )
    payable = f'<p class="small"><strong>PLEASE MAKE CHECKS PAYABLE TO: {esc(meta["payable_to"])}</strong></p>' if meta.get("payable_to") else ""
    return (
        f"<section{cls}>"
        '<div style="display:flex;justify-content:space-between;gap:12pt;margin-bottom:8pt;">'
        f'<div><h1>{esc(meta.get("utility_name") or "Municipal Utility Billing")}</h1><p class="small">{addr_lines}</p></div>'
        f'<div style="text-align:right;font-size:8pt;">{phones}</div>'
        "</div>"
        "<h2>Account &amp; Billing Information</h2>"
        f'<p><strong>Customer:</strong><br/>{cust_block}</p>'
        f"{kv_table_html(details)}"
        "<h2>Account Balance Summary</h2>"
        f"{data_table_html(['Description', 'Amount'], bal_rows)}"
        f"{meters_html}"
        "<h2>Current Charges</h2>"
        f"{data_table_html(['Charge Description', 'Amount'], c_rows)}"
        f"{after_due}{promo}"
        '<div style="border-top:1pt dashed #64748b;margin-top:14pt;padding-top:8pt;">'
        "<h3>Payment Remittance Stub — Return This Portion With Payment</h3>"
        f"{payable}"
        f'<p class="small"><strong>Remit To:</strong><br/>{remit}</p>'
        f'<p class="small"><strong>Customer:</strong> {esc(cust_name)} · <strong>Account #:</strong> {esc(bill.get("account_number") or "")} · '
        f'<strong>Due Date:</strong> {esc(_display_date(bill.get("due_date") or ""))} · <strong>Total Due:</strong> {esc(bill.get("amount_due") or "$0.00")}</p>'
        "</div>"
        "</section>"
    )


def _render_utility_statement_pdf(bill: dict) -> bytes:
    """Render a single-page tagged PDF/UA utility statement."""
    return _render_utility_batch_pdf([bill])


def _render_utility_batch_pdf(bills: list[dict]) -> bytes:
    """Render a combined multi-page tagged PDF/UA containing one utility statement per page."""
    from ..pdf_ua import render_pdf_ua

    body = "".join(
        _utility_statement_section_html(bill, page_break=(idx > 0))
        for idx, bill in enumerate(bills)
    )
    return render_pdf_ua("Municipal Utility Statements", body, margin="0.5in")


def _render_bill_pdf(bill: dict) -> bytes:
    # Citations and fees also keep bookkeeping values in statement_meta.
    if bill.get("statement_meta") and bill.get("bill_type") == "utility":
        return _render_utility_statement_pdf(bill)
    from ..pdf_ua import data_table_html, kv_table_html, render_pdf_ua

    details = [
        ("Reference #", bill["reference_number"]),
        ("Type", bill["bill_type"].upper()),
        ("Status", bill["payment_status"].upper()),
    ]
    if bill.get("account_number"):
        details.append(("Account #", bill["account_number"]))
    if bill.get("service_address"):
        details.append(("Service / Property Address", bill["service_address"]))
    if bill.get("due_date"):
        details.append(("Due Date", bill["due_date"]))
    if bill.get("dispute_status"):
        details.append(("Dispute / Hearing Status", bill["dispute_status"].upper()))

    items = bill.get("line_items") or [{"label": bill.get("description") or "Municipal Charge", "amount": bill.get("amount_due")}]
    rows = [[str(it.get("label") or "Charge"), str(it.get("amount") or "")] for it in items]
    rows.append(["Total Billed", str(bill.get("amount_due") or "$0.00")])
    if bill.get("amount_paid"):
        rows.append(["Amount Paid", str(bill["amount_paid"])])

    body = (
        "<h1>DocketHall Municipal Billing &amp; Receipt</h1>"
        f"{kv_table_html(details, caption='Billing Details')}"
        "<h2>Itemized Charges</h2>"
        f"{data_table_html(['Description', 'Amount'], rows)}"
    )
    return render_pdf_ua(f"Billing Receipt — {bill['reference_number']}", body)


@router.get("/bills/{bill_id}/receipt.pdf")
def download_staff_bill_pdf(bill_id: int, user: dict = Depends(_require_billing_staff)):
    import re
    from fastapi.responses import Response
    with pool.connection() as conn:
        r = conn.execute(
            sql.SQL("SELECT {} FROM municipal_bills WHERE id = %s").format(sql.SQL(_BILL_COLS)),
            (bill_id,),
        ).fetchone()
        if not r:
            raise HTTPException(status_code=404, detail="Bill not found")
        _require_bill_type_permission(user, r[2])
        bill = _row_to_bill(r, include_private=True)
    pdf = _render_bill_pdf(bill)
    safe_ref = re.sub(r"[^A-Za-z0-9._-]+", "_", str(bill.get("reference_number") or "receipt")).strip("_") or "receipt"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{safe_ref}.pdf"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/public/bills/{reference_number}/receipt.pdf")
def download_public_bill_pdf(reference_number: str, request: Request, verify: str = Query("", max_length=64)):
    import re
    from fastapi.responses import Response
    with pool.connection() as conn:
        bill = _row_to_bill(load_verified_public_bill(conn, reference_number, verify, request), include_private=False)
    if (
        bill["bill_type"] not in ("utility", "citation")
        or (bill["bill_type"] == "utility" and not is_public_card_enabled("utilities"))
        or (bill["bill_type"] == "citation" and not is_public_card_enabled("citations"))
    ):
        raise HTTPException(status_code=404, detail="Bill not found")
    pdf = _render_bill_pdf(bill)
    safe_ref = re.sub(r"[^A-Za-z0-9._-]+", "_", str(bill.get("reference_number") or "receipt")).strip("_") or "receipt"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{safe_ref}.pdf"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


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
    req_types = _parse_bill_types(bill_type)
    allowed_bills = _allowed_bill_types(user)
    can_permits = is_module_enabled("permits") and (
        has_permission(user, "settings.manage") or has_permission(user, "permits.manage")
    )
    if "permit" in req_types and not can_permits:
        raise HTTPException(status_code=403, detail="Insufficient permissions for permit reconciliation")
    req_bills = [t for t in req_types if t != "permit"]
    for req_type in req_bills:
        _require_bill_type_permission(user, req_type)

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


@router.get("/reconciliation")
def get_gl_reconciliation(
    date_from: str = "",
    date_to: str = "",
    bill_type: str = "",
    payment_status: str = "",
    user: dict = Depends(_require_billing_staff),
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
    user: dict = Depends(_require_billing_staff),
):
    """Export accounting reconciliation batch CSV with GL account codes."""
    import io
    from fastapi.responses import Response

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
