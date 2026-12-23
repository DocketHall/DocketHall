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

"""Bill receipts and utility statements as PDFs."""
import re
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from psycopg import sql
from fastapi.responses import Response

from ..db import pool
from ..registry import is_public_card_enabled
from .bills import (
    _BILL_COLS,
    _require_bill_type_permission,
    _require_billing_staff,
    _row_to_bill,
    load_verified_public_bill,
)
from ..pdf.ua import data_table_html, esc, kv_table_html, render_pdf_ua

router = APIRouter()


def _display_date(value: str) -> str:
    """Show a stored YYYY-MM-DD date the way statements print dates (MM/DD/YYYY)."""
    try:
        return date.fromisoformat(str(value or "")).strftime("%m/%d/%Y")
    except ValueError:
        return str(value or "")


def _utility_statement_section_html(bill: dict, *, page_break: bool = False) -> str:
    """Build semantic accessible HTML for one utility billing statement page."""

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

    body = "".join(
        _utility_statement_section_html(bill, page_break=(idx > 0))
        for idx, bill in enumerate(bills)
    )
    return render_pdf_ua("Municipal Utility Statements", body, margin="0.5in")


def _render_bill_pdf(bill: dict) -> bytes:
    # Citations and fees also keep bookkeeping values in statement_meta.
    if bill.get("statement_meta") and bill.get("bill_type") == "utility":
        return _render_utility_statement_pdf(bill)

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
