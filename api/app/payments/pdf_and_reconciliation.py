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

from fastapi import APIRouter, Depends, HTTPException
from psycopg import sql

from ..auth import has_permission
from ..csv_utils import safe_csv_writer
from ..db import pool
from ..registry import is_module_enabled, is_public_card_enabled


from .bills import _BILL_COLS, _allowed_bill_types, _require_bill_type_permission, _require_billing_staff, _row_to_bill
from .schema import _parse_cents

router = APIRouter()

def _draw_utility_statement_page(c, w: float, h: float, bill: dict) -> None:
    """Draw a single formatted utility billing statement page onto a ReportLab canvas."""
    from reportlab.lib import colors

    meta = bill.get("statement_meta") or {}
    margin = 42
    right = w - margin

    # --- Header: Utility name/address (left) + Phone numbers (right) ---
    y = h - 42
    c.setFont("Helvetica-Bold", 13)
    c.drawString(margin, y, str(meta.get("utility_name") or "MUNICIPAL UTILITY BILLING"))
    c.setFont("Helvetica", 8.5)
    y_left = y - 14
    for addr_line in (meta.get("utility_address_line1"), meta.get("utility_address_line2")):
        if addr_line:
            c.drawString(margin, y_left, str(addr_line))
            y_left -= 12

    y_right = y
    c.setFont("Helvetica", 8.5)
    for label, key in (
        ("BILLING QUESTIONS", "billing_phone"),
        ("WATER EMERGENCY", "water_emergency_phone"),
        ("SEWER EMERGENCY", "sewer_emergency_phone"),
    ):
        val = meta.get(key)
        if val:
            c.drawRightString(right, y_right, f"{label}: {val}")
            y_right -= 12

    y = min(y_left, y_right) - 8
    c.setStrokeColor(colors.HexColor("#1e293b"))
    c.setLineWidth(1)
    c.line(margin, y, right, y)
    y -= 16

    # --- Section: Account & Billing Information ---
    c.setFont("Helvetica-Bold", 10)
    c.drawString(margin, y, "Account & Billing Information")
    y -= 14

    # Left: Customer mailing address
    y_cust = y
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(margin, y_cust, "Customer:")
    y_cust -= 12
    c.setFont("Helvetica", 8.5)
    cust_name = meta.get("customer_name") or bill.get("payer_name") or ""
    for line in (cust_name, meta.get("mailing_address_line1"), meta.get("mailing_address_line2")):
        if line:
            c.drawString(margin, y_cust, str(line))
            y_cust -= 11

    # Right: Detail / Value table
    table_x = 270
    table_w = right - table_x
    val_x = table_x + 115
    details = [
        ("Billing Date", meta.get("billing_date") or ""),
        ("Due Date", bill.get("due_date") or meta.get("due_date") or ""),
        ("Account Number", bill.get("account_number") or meta.get("account_number") or ""),
        ("Billing Cycle", str(meta.get("billing_cycle") or "")),
        ("Service Address", bill.get("service_address") or meta.get("service_address") or ""),
        ("Service Period", meta.get("service_period") or ""),
    ]
    row_h = 13
    c.setFillColor(colors.HexColor("#f1f5f9"))
    c.rect(table_x, y - row_h + 3, table_w, row_h, fill=1, stroke=0)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 8)
    c.drawString(table_x + 4, y - 7, "Detail")
    c.drawString(val_x, y - 7, "Value")
    y_tbl = y - row_h
    c.setFont("Helvetica", 8)
    for k, v in details:
        if not v:
            continue
        c.drawString(table_x + 4, y_tbl - 7, k)
        c.drawString(val_x, y_tbl - 7, str(v)[:45])
        c.setStrokeColor(colors.HexColor("#e2e8f0"))
        c.line(table_x, y_tbl - row_h + 3, right, y_tbl - row_h + 3)
        y_tbl -= row_h

    y = min(y_cust, y_tbl) - 12

    # --- Section: Account Balance Summary ---
    c.setStrokeColor(colors.HexColor("#94a3b8"))
    c.setFont("Helvetica-Bold", 9.5)
    c.setFillColor(colors.black)
    c.drawString(margin, y, "Account Balance Summary")
    y -= 13
    c.setFillColor(colors.HexColor("#f1f5f9"))
    c.rect(margin, y - 10, right - margin, 13, fill=1, stroke=0)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 8)
    c.drawString(margin + 4, y - 7, "Description")
    c.drawRightString(right - 4, y - 7, "Amount")
    y -= 14
    c.setFont("Helvetica", 8.5)
    for desc, amt in (
        ("Previous Balance", meta.get("previous_balance_display") or "$0.00"),
        ("Payments", meta.get("payments_display") or "$0.00"),
        ("Adjustments", meta.get("adjustments_display") or "—"),
    ):
        c.drawString(margin + 4, y - 7, desc)
        c.drawRightString(right - 4, y - 7, str(amt))
        c.setStrokeColor(colors.HexColor("#e2e8f0"))
        c.line(margin, y - 10, right, y - 10)
        y -= 13
    y -= 8

    # --- Section: Meter Reading Details ---
    meters = meta.get("meter_readings") or []
    if meters or meta.get("total_consumption_display"):
        c.setFont("Helvetica-Bold", 9.5)
        c.drawString(margin, y, "Meter Reading Details")
        y -= 13
        c.setFillColor(colors.HexColor("#f1f5f9"))
        c.rect(margin, y - 10, right - margin, 13, fill=1, stroke=0)
        c.setFillColor(colors.black)
        c.setFont("Helvetica-Bold", 8)
        cols_x = [margin + 4, margin + 82, margin + 158, margin + 234, margin + 318, right - 4]
        headers = ["Meter ID", "Prev Date", "Cur Date", "Prev Read", "Cur Read", "Consumption"]
        for idx, h_lbl in enumerate(headers):
            if idx >= 3:
                c.drawRightString(cols_x[idx], y - 7, h_lbl)
            else:
                c.drawString(cols_x[idx], y - 7, h_lbl)
        y -= 14
        c.setFont("Helvetica", 8.5)
        for m_row in meters:
            c.drawString(cols_x[0], y - 7, str(m_row.get("meter_id") or ""))
            c.drawString(cols_x[1], y - 7, str(m_row.get("prev_date") or ""))
            c.drawString(cols_x[2], y - 7, str(m_row.get("cur_date") or ""))
            c.drawRightString(cols_x[3], y - 7, str(m_row.get("prev_read_display") or m_row.get("prev_read") or ""))
            c.drawRightString(cols_x[4], y - 7, str(m_row.get("cur_read_display") or m_row.get("cur_read") or ""))
            c.drawRightString(cols_x[5], y - 7, str(m_row.get("consumption_display") or m_row.get("consumption") or ""))
            c.setStrokeColor(colors.HexColor("#e2e8f0"))
            c.line(margin, y - 10, right, y - 10)
            y -= 13
        if meta.get("total_consumption_display"):
            c.setFont("Helvetica-Bold", 8.5)
            c.drawString(cols_x[0], y - 7, "—————")
            c.drawRightString(cols_x[5], y - 7, str(meta["total_consumption_display"]))
            y -= 13
        y -= 8

    # --- Section: Current Charges ---
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(margin, y, "Current Charges")
    y -= 13
    c.setFillColor(colors.HexColor("#f1f5f9"))
    c.rect(margin, y - 10, right - margin, 13, fill=1, stroke=0)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 8)
    c.drawString(margin + 4, y - 7, "Charge Description")
    c.drawRightString(right - 4, y - 7, "Amount")
    y -= 14
    c.setFont("Helvetica", 8.5)
    items = bill.get("line_items") or [{"label": bill.get("description") or "Municipal Charge", "amount": bill.get("amount_due")}]
    for it in items:
        c.drawString(margin + 4, y - 7, str(it.get("label") or "Charge")[:70])
        c.drawRightString(right - 4, y - 7, str(it.get("amount") or ""))
        c.setStrokeColor(colors.HexColor("#e2e8f0"))
        c.line(margin, y - 10, right, y - 10)
        y -= 13

    y -= 2
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(margin + 4, y - 7, "Total Due")
    c.drawRightString(right - 4, y - 7, str(bill.get("amount_due") or "$0.00"))
    y -= 14

    if meta.get("after_due_date_amount"):
        due_str = bill.get("due_date") or meta.get("due_date") or ""
        pct = meta.get("late_penalty_pct") or 5
        c.setFont("Helvetica", 8)
        c.drawString(margin + 4, y - 7, f"Amount Due if paid after Due Date of {due_str} (includes a {pct}% late payment penalty)")
        c.drawRightString(right - 4, y - 7, str(meta["after_due_date_amount"]))
        y -= 14

    # --- Promo / Notice Banner ---
    if meta.get("promo_notice"):
        y -= 6
        c.setFillColor(colors.HexColor("#f8fafc"))
        c.setStrokeColor(colors.HexColor("#cbd5e1"))
        c.rect(margin, y - 16, right - margin, 18, fill=1, stroke=1)
        c.setFillColor(colors.black)
        c.setFont("Helvetica-Bold", 8)
        c.drawCentredString(w / 2, y - 10, str(meta["promo_notice"])[:95])
        y -= 24

    # --- Payment Remittance Stub (bottom tear-off) ---
    stub_top = min(y - 10, 155)
    c.setDash(4, 3)
    c.setStrokeColor(colors.HexColor("#64748b"))
    c.line(margin, stub_top, right, stub_top)
    c.setDash()

    y_stub = stub_top - 16
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(margin, y_stub, "Payment Remittance Stub")
    c.setFont("Helvetica-Bold", 8)
    c.drawRightString(right, y_stub, "RETURN THIS PORTION WITH PAYMENT")
    y_stub -= 13
    if meta.get("payable_to"):
        c.setFont("Helvetica-Bold", 8)
        c.drawString(margin, y_stub, f"PLEASE MAKE CHECKS PAYABLE TO: {meta['payable_to']}")
        y_stub -= 14

    y_remit = y_stub
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(margin, y_remit, "Remit To:")
    y_remit -= 11
    c.setFont("Helvetica", 8.5)
    for r_line in (meta.get("remit_to_name"), meta.get("remit_to_address_line1"), meta.get("remit_to_address_line2")):
        if r_line:
            c.drawString(margin, y_remit, str(r_line))
            y_remit -= 11

    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(320, y_stub, f"Customer Name: {cust_name}")
    c.drawString(320, y_stub - 13, f"Account Number: {bill.get('account_number') or ''}")
    c.drawString(320, y_stub - 26, f"Due Date: {bill.get('due_date') or ''}")
    c.drawString(320, y_stub - 39, f"Total Due: {bill.get('amount_due') or '$0.00'}")

    c.showPage()


def _render_utility_statement_pdf(bill: dict) -> bytes:
    """Render a single-page utility statement PDF for print-and-mail dispatch."""
    return _render_utility_batch_pdf([bill])


def _render_utility_batch_pdf(bills: list[dict]) -> bytes:
    """Render a combined multi-page PDF containing one utility statement per page."""
    import io
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    w, h = letter
    for bill in bills:
        _draw_utility_statement_page(c, w, h, bill)
    c.save()
    return buf.getvalue()


def _render_bill_pdf(bill: dict) -> bytes:
    if bill.get("statement_meta"):
        return _render_utility_statement_pdf(bill)
    import io
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    w, h = letter
    y = h - 55
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, y, "DocketHall Municipal Billing & Receipt")
    y -= 24
    c.setFont("Helvetica", 10)
    c.drawString(50, y, f"Reference #: {bill['reference_number']}    Type: {bill['bill_type'].upper()}    Status: {bill['payment_status'].upper()}")
    y -= 16
    if bill.get("account_number"):
        c.drawString(50, y, f"Account #: {bill['account_number']}")
        y -= 16
    if bill.get("service_address"):
        c.drawString(50, y, f"Service / Property Address: {bill['service_address']}")
        y -= 16
    if bill.get("due_date"):
        c.drawString(50, y, f"Due Date: {bill['due_date']}")
        y -= 16
    y -= 10
    c.setFont("Helvetica-Bold", 11)
    c.drawString(50, y, "Itemized Charges")
    y -= 18
    c.setFont("Helvetica", 10)
    items = bill.get("line_items") or [{"label": bill.get("description") or "Municipal Charge", "amount": bill.get("amount_due")}]
    for it in items:
        c.drawString(60, y, str(it.get("label") or "Charge")[:65])
        c.drawRightString(w - 50, y, str(it.get("amount") or ""))
        y -= 15
    y -= 8
    c.line(50, y, w - 50, y)
    y -= 18
    c.setFont("Helvetica-Bold", 11)
    c.drawString(50, y, f"Total Billed: {bill.get('amount_due') or '$0.00'}")
    if bill.get("amount_paid"):
        c.drawRightString(w - 50, y, f"Amount Paid: {bill['amount_paid']}")
    y -= 18
    if bill.get("dispute_status"):
        c.setFont("Helvetica", 10)
        c.drawString(50, y, f"Dispute / Hearing Status: {bill['dispute_status'].upper()}")
    c.showPage()
    c.save()
    return buf.getvalue()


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
def download_public_bill_pdf(reference_number: str):
    import re
    from fastapi.responses import Response
    with pool.connection() as conn:
        r = conn.execute(
            sql.SQL("SELECT {} FROM municipal_bills WHERE UPPER(reference_number) = UPPER(%s)").format(
                sql.SQL(_BILL_COLS)
            ),
            (reference_number.strip(),),
        ).fetchone()
        if not r:
            raise HTTPException(status_code=404, detail="Bill not found")
        bill = _row_to_bill(r, include_private=False)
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
        raise HTTPException(status_code=400, detail=f"Invalid {name}: expected YYYY-MM-DD")


def _query_reconciliation_rows(
    date_from: str = "",
    date_to: str = "",
    bill_type: str = "",
    payment_status: str = "",
    *,
    user: dict,
) -> list[dict]:
    clean_from = _parse_iso_date_param(date_from, "date_from")
    clean_to = _parse_iso_date_param(date_to, "date_to")
    req_type = bill_type.strip().lower()
    allowed_bills = _allowed_bill_types(user)
    can_permits = is_module_enabled("permits") and (
        has_permission(user, "settings.manage") or has_permission(user, "permits.manage")
    )
    if req_type == "permit":
        if not can_permits:
            raise HTTPException(status_code=403, detail="Insufficient permissions for permit reconciliation")
    elif req_type:
        _require_bill_type_permission(user, req_type)

    items: list[dict] = []
    if req_type != "permit" and allowed_bills:
        clauses = [sql.SQL("bill_type = ANY(%s)")]
        params: list = [sorted(allowed_bills)]
        if req_type:
            clauses.append(sql.SQL("bill_type = %s"))
            params.append(req_type)
        if payment_status.strip():
            clauses.append(sql.SQL("payment_status = %s"))
            params.append(payment_status.strip())
        if clean_from:
            clauses.append(sql.SQL("COALESCE(paid_at, created_at) >= %s::date"))
            params.append(clean_from)
        if clean_to:
            clauses.append(sql.SQL("COALESCE(paid_at, created_at) < (%s::date + INTERVAL '1 day')"))
            params.append(clean_to)
        with pool.connection() as conn:
            rows = conn.execute(
                sql.SQL("SELECT {} FROM municipal_bills WHERE {} ORDER BY id DESC LIMIT 2000").format(
                    sql.SQL(_BILL_COLS), sql.SQL(" AND ").join(clauses)
                ),
                tuple(params),
            ).fetchall()
        items.extend(_row_to_bill(r, include_private=True) for r in rows)

    if can_permits and (not req_type or req_type == "permit"):
        p_clauses = [sql.SQL("p.fee_amount != ''")]
        p_params: list = []
        if payment_status.strip():
            p_clauses.append(sql.SQL("p.payment_status = %s"))
            p_params.append(payment_status.strip())
        if clean_from:
            p_clauses.append(
                sql.SQL("COALESCE(CASE WHEN p.payment_status = 'paid' THEN p.updated_at END, p.created_at) >= %s::date")
            )
            p_params.append(clean_from)
        if clean_to:
            p_clauses.append(
                sql.SQL("COALESCE(CASE WHEN p.payment_status = 'paid' THEN p.updated_at END, p.created_at) < (%s::date + INTERVAL '1 day')")
            )
            p_params.append(clean_to)
        try:
            with pool.connection() as conn:
                prows = conn.execute(
                    sql.SQL(
                        "SELECT p.permit_number, COALESCE(u.gl_account_code, ''), p.parcel_id, "
                        "p.applicant_name, p.property_address, p.permit_type_name || ' - ' || p.permit_use_name, "
                        "p.fee_amount, p.payment_status, "
                        "CASE WHEN p.payment_status = 'paid' THEN p.updated_at ELSE NULL END "
                        "FROM permits p LEFT JOIN permit_uses u ON u.id = p.permit_use_id "
                        "WHERE {} ORDER BY p.id DESC LIMIT 1000"
                    ).format(sql.SQL(" AND ").join(p_clauses)),
                    tuple(p_params),
                ).fetchall()
            for r in prows:
                paid_val = r[6] if r[7] == "paid" else ""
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
                })
        except Exception:
            pass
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
    items = _query_reconciliation_rows(date_from, date_to, bill_type, payment_status, user=user)
    groups: dict[str, dict] = {}
    for b in items:
        gl = (b.get("gl_account_code") or "").strip() or "(Unassigned)"
        g = groups.setdefault(
            gl,
            {"gl_account_code": gl, "count": 0, "billed_cents": 0, "collected_cents": 0},
        )
        g["count"] += 1
        billed_c = _parse_cents(b.get("amount_due") or "")
        paid_c = _parse_cents(b.get("amount_paid") or "")
        if paid_c == 0 and b.get("payment_status") == "paid":
            paid_c = billed_c
        g["billed_cents"] += billed_c
        g["collected_cents"] += paid_c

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
    return {"summary": summary, "total_rows": len(items)}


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
