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
from datetime import date, datetime
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from psycopg import sql
from fastapi.responses import Response

from .. import mail
from ..auth.sessions import current_user
from ..civic_time import city_timezone
from ..db import pool
from ..rows import Conn
from ..stripe_api import get_external_payment_url
from .bill_kinds import public_bill_types
from .bills import (
    _BILL_COLS,
    require_bill_type_permission,
    require_billing_staff,
    row_to_bill,
    load_verified_public_bill,
    may_open_online,
    pay_link,
)
from ..pdf.letterhead import letterhead_html
from ..pdf.ua import data_table_html, esc, esc_lines, kv_table_html, render_pdf_ua
from ..registry import is_feature_enabled, is_public_card_enabled
from ..site_settings.queries import load_site_settings
from ..pdf_accessibility.status import other_format_html
from ..pdf.file_names import named_for_title

router = APIRouter()


def _display_date(value: str) -> str:
    """Show a stored YYYY-MM-DD date the way statements print dates (MM/DD/YYYY)."""
    try:
        return date.fromisoformat(str(value or "")).strftime("%m/%d/%Y")
    except ValueError:
        return str(value or "")


def _display_dates_in(text: str) -> str:
    """Every stored date within a line of text, such as a service period, printed like the others."""
    return re.sub(r"\b\d{4}-\d{2}-\d{2}\b", lambda found: _display_date(found[0]), str(text or ""))


def _pay_online_html(bill: dict, pay_page: str) -> str:
    """Where to pay this statement online. Nothing when the city takes no online payment or nothing is owed."""
    reference = bill.get("reference_number")
    amount = str(bill.get("amount_due") or "").replace("$", "").replace(",", "")
    if not pay_page or not reference or bill.get("payment_status") not in ("unpaid", "partial") or float(amount or 0) <= 0:
        return ""
    return f"<p><strong>Pay online:</strong> {esc(pay_page + pay_link(reference))}</p>"


def online_pay_base(conn: Conn, request: Request | None = None) -> str:
    """This site's address, when a resident can look up a utility bill on it and pay online. Else empty."""
    if "utility" not in public_bill_types():
        return ""
    stripe = conn.execute("SELECT enabled, api_key FROM core_integrations WHERE provider = 'stripe'").fetchone()
    if not (stripe and stripe["enabled"] and stripe["api_key"]) and not get_external_payment_url(conn):
        return ""
    return mail.get_app_base_url(request)


def _no_dash(amount: object) -> str:
    """No adjustment is stored as a dash, which a screen reader says as "em dash"."""
    return "None" if amount in (None, "", "—") else str(amount)


def _statement_mark(bill: dict) -> str:
    """The bookmark of one statement: the utility and the account."""
    meta = bill.get("statement_meta") or {}
    name = meta.get("utility_name") or "Municipal Utility Billing"
    account = bill.get("account_number") or meta.get("account_number") or ""
    return f"{name}, account {account}" if account else name


def _utility_statement_section_html(bill: dict, *, page_break: bool = False, other_format: str = "", pay_page: str = "") -> str:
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
            ("Billing Date", _display_date(meta.get("billing_date") or "")),
            ("Due Date", _display_date(bill.get("due_date") or meta.get("due_date") or "")),
            ("Account Number", bill.get("account_number") or meta.get("account_number") or ""),
            ("Reference Number", bill.get("reference_number") or ""),
            ("Billing Cycle", str(meta.get("billing_cycle") or "")),
            ("Service Address", bill.get("service_address") or meta.get("service_address") or ""),
            ("Service Period", _display_dates_in(meta.get("service_period") or "")),
            ("Rates Applied", meta.get("rates_applied") or ""),
        ) if v
    ]
    bal_rows = [
        ("Previous Balance", meta.get("previous_balance_display") or "$0.00"),
        ("Payments", meta.get("payments_display") or "$0.00"),
        ("Adjustments", _no_dash(meta.get("adjustments_display"))),
    ]
    meters_html = ""
    total_used = meta.get("total_consumption_display")
    meters = meta.get("meter_readings") or []
    if meters:
        m_rows = [
            [
                m_row.get("meter_id") or "",
                _display_date(m_row.get("prev_date") or ""),
                _display_date(m_row.get("cur_date") or ""),
                m_row.get("prev_read_display") or m_row.get("prev_read") or "",
                m_row.get("cur_read_display") or m_row.get("cur_read") or "",
                m_row.get("consumption_display") or m_row.get("consumption") or "",
            ]
            for m_row in meters
        ]
        if total_used:
            m_rows.append(["Total", "", "", "", "", total_used])
        meters_html = (
            "<h2>Meter Reading Details</h2>"
            + data_table_html(["Meter ID", "Prev Date", "Cur Date", "Prev Read", "Cur Read", "Consumption"], m_rows)
        )
    elif total_used:  # a table holding only a total would be all blank cells
        meters_html = f"<h2>Meter Reading Details</h2><p>Total consumption: {esc(total_used)}. No meter readings are listed.</p>"
    items = bill.get("line_items") or [{"label": bill.get("description") or "Municipal Charge", "amount": bill.get("amount_due")}]
    c_rows = [[str(it.get("label") or "Charge"), str(it.get("amount") or "")] for it in items]
    c_rows.append(["Total Due", str(bill.get("amount_due") or "$0.00")])
    after_due = ""
    due_str = _display_date(bill.get("due_date") or meta.get("due_date") or "")
    if due_str and meta.get("after_due_date_amount"):  # without a due date, a bill is never late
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
    stub_facts = [
        f"<strong>{label}:</strong> {esc(value)}" for label, value in (
            ("Customer", cust_name),
            ("Account #", bill.get("account_number") or ""),
            ("Due Date", _display_date(bill.get("due_date") or "")),
            ("Total Due", bill.get("amount_due") or "$0.00"),
        ) if value
    ]
    return (
        f"<section{cls}>"
        '<div style="display:flex;justify-content:space-between;gap:12pt;margin-bottom:8pt;">'
        f'<div style="min-width:0;overflow-wrap:anywhere;"><p class="utility">{esc(meta.get("utility_name") or "Municipal Utility Billing")}</p>'
        f'<h1 data-mark="{esc(_statement_mark(bill))}" style="bookmark-label: attr(data-mark);">Utility Statement</h1>'
        f"{f'<p class=\"small\">{addr_lines}</p>' if addr_lines else ''}</div>"
        f'<div{phones and ' data-tag="P"'} style="text-align:right;font-size:8pt;min-width:0;overflow-wrap:anywhere;">{phones}</div>'
        "</div>"
        "<h2>Account &amp; Billing Information</h2>"
        f"{f'<p><strong>Customer:</strong><br/>{cust_block}</p>' if cust_block else ''}"
        f"{kv_table_html(details)}"
        "<h2>Account Balance Summary</h2>"
        f"{data_table_html(['Description', 'Amount'], bal_rows)}"
        f"{meters_html}"
        "<h2>Current Charges</h2>"
        f"{data_table_html(['Charge Description', 'Amount'], c_rows)}"
        f"{_pay_online_html(bill, pay_page)}{after_due}{promo}{other_format}"
        '<div class="stub">'
        '<h2 style="border:none;font-size:10.5pt;color:#0f172a;">Payment Remittance Stub — Return This Portion With Payment</h2>'
        f"{payable}"
        f"{f'<p class=\"small\"><strong>Remit To:</strong><br/>{remit}</p>' if remit else ''}"
        f'<p class="small">{" · ".join(stub_facts)}</p>'
        "</div>"
        "</section>"
    )


# Close enough set that an ordinary statement is one page, as a mailed letter should be, and the stub is never split.
_STATEMENT_CSS = (
    ".utility { font-size: 13pt; font-weight: bold; margin: 0; overflow-wrap: anywhere; } h1 { font-size: 11pt; margin: 0 0 3pt; } h2 { margin: 7pt 0 2pt; } table { margin: 3pt 0 4pt; } th, td { padding: 1.5pt 6pt; line-height: 1.25; } "
    ".box { margin: 3pt 0; padding: 4pt 8pt; } "
    ".stub { border-top: 1pt dashed #64748b; margin-top: 8pt; padding-top: 5pt; break-inside: avoid; }"
)


def render_utility_statement_pdf(bill: dict, other_format: str = "", pay_page: str = "") -> bytes:
    """Render a single-page tagged PDF/UA utility statement."""
    return render_utility_batch_pdf([bill], other_format, pay_page)


def render_utility_batch_pdf(bills: list[dict], other_format: str = "", pay_page: str = "") -> bytes:
    """Render a combined multi-page tagged PDF/UA containing one utility statement per page."""

    body = "".join(
        _utility_statement_section_html(bill, page_break=(idx > 0), other_format=other_format, pay_page=pay_page)
        for idx, bill in enumerate(bills)
    )
    return render_pdf_ua(_statements_title(bills), body, margin="0.5in", extra_css=_STATEMENT_CSS)


def _statement_period(bill: dict) -> str:
    meta = bill.get("statement_meta") or {}
    if meta.get("service_period"):
        return _display_dates_in(meta["service_period"])
    if meta.get("billing_date"):
        return f"billed {_display_date(meta['billing_date'])}"
    due = bill.get("due_date") or meta.get("due_date")
    return f"due {_display_date(due)}" if due else ""


def _statements_title(bills: list[dict]) -> str:
    """The utility and the period, then which statement this is or how many there are."""
    first = bills[0] if bills else {}
    meta = first.get("statement_meta") or {}
    name = meta.get("utility_name") or "Municipal Utility Billing"
    periods = {_statement_period(bill) for bill in bills}
    period = periods.pop() if len(periods) == 1 else ""
    if len(bills) == 1:
        account = first.get("account_number") or meta.get("account_number") or ""
        parts = [f"{name} statement", period, f"account {account}" if account else ""]
    else:
        parts = [f"{name} statements", period, f"{len(bills)} accounts"]
    return ", ".join(part for part in parts if part)


def _issued_on(conn: Conn, bill: dict) -> str:
    """The city's date on which the bill was made."""
    if not bill.get("created_at"):
        return ""
    return _display_date(datetime.fromisoformat(bill["created_at"]).astimezone(city_timezone(conn)).date().isoformat())


def _citation_instructions_html(conn: Conn, bill: dict) -> str:
    """How to pay a citation that is still owed, and how to contest it, for the paper handed to the person."""
    if bill.get("bill_type") != "citation" or bill.get("payment_status") not in ("unpaid", "partial"):
        return ""
    ref = esc(bill["reference_number"])
    settings = load_site_settings(conn)
    city_hall = ", ".join(
        " ".join(str(value).split()) for value in (settings.get("office_address"), settings.get("office_phone")) if value
    )
    city_hall = f"City Hall ({esc(city_hall)})" if city_hall else "City Hall"
    site = mail.get_app_base_url(None, require_configured=True) if is_public_card_enabled("citations") else ""
    look_up = (
        f"go to {esc(site)}/citations and enter citation number {ref} with a second detail it asks for, "
        "such as your street number or last name"
    )
    pay = f"<p>To pay online, {look_up}.</p>" if site else ""
    pay += f"<p>To pay in person or ask how to pay by mail, contact {city_hall}. Give citation number {ref}.</p>"
    if bill.get("dispute_status"):
        contest = f"<p>A contest of this citation is on record. Ask {city_hall} about it.</p>"
    elif site and is_feature_enabled("citations", "online_contest"):
        contest = f"<p>To contest it or ask for a hearing, {look_up}, then select Contest. Or contact {city_hall}.</p>"
    else:
        contest = f"<p>To contest it or ask for a hearing, contact {city_hall}.</p>"
    return f"<h2>How to Pay</h2>{pay}<h2>How to Contest</h2>{contest}"


def render_bill_pdf(
    bill: dict, letterhead: str = "", other_format: str = "", pay_page: str = "", *, issued: str = "", instructions: str = ""
) -> bytes:
    # Citations and fees also keep bookkeeping values in statement_meta.
    if bill.get("statement_meta") and bill.get("bill_type") == "utility":
        return render_utility_statement_pdf(bill, other_format, pay_page)

    details = [
        ("Reference #", bill["reference_number"]),
        ("Type", bill["bill_type"].upper()),
        ("Status", bill["payment_status"].upper()),
    ]
    citation = bill.get("bill_type") == "citation"
    if issued:
        details.append(("Date Issued", issued))
    # The public copy leaves the name out: the second detail that opens it does not prove who is asking.
    if bill.get("payer_name"):
        details.append(("Issued To" if citation else "Billed To", bill["payer_name"]))
    if bill.get("account_number"):
        details.append(("Account #", bill["account_number"]))
    if bill.get("service_address"):
        details.append(("Service / Property Address", bill["service_address"]))
    if bill.get("due_date"):
        details.append(("Due Date", _display_date(bill["due_date"])))
    if bill.get("dispute_status"):
        details.append(("Dispute / Hearing Status", bill["dispute_status"].upper()))

    items = bill.get("line_items") or [{"label": bill.get("description") or "Municipal Charge", "amount": bill.get("amount_due")}]
    rows = [[str(it.get("label") or "Charge"), str(it.get("amount") or "")] for it in items]
    rows.append(["Total Billed", str(bill.get("amount_due") or "$0.00")])
    if bill.get("amount_paid"):
        rows.append(["Amount Paid", str(bill["amount_paid"])])

    description = str(bill.get("description") or "").strip()
    about = f"<h2>{'Violation' if citation else 'Description'}</h2><p>{esc_lines(description)}</p>" if description else ""
    # Not a receipt until the city has the money.
    heading = "Billing Receipt" if bill["payment_status"] in ("paid", "refunded") else "Bill"
    body = (
        f"{letterhead}<h1>{heading}</h1>"
        f"{kv_table_html(details, caption='Billing Details')}"
        f"{about}"
        "<h2>Itemized Charges</h2>"
        f"{data_table_html(['Description', 'Amount'], rows)}"
        f"{instructions}"
    )
    # A resident's copy of a utility statement leaves out the statement details, so it is printed as a plain bill.
    if bill.get("bill_type") == "utility":
        body += _pay_online_html(bill, pay_page)
    return render_pdf_ua(f"{heading} — {bill['reference_number']}", body)


def _bill_file_name(bill: dict, pdf: bytes, fallback: str) -> str:
    # A statement's title names the account and not the bill. Every other title already has the reference.
    statement = bill.get("statement_meta") and bill.get("bill_type") == "utility"
    return named_for_title(pdf, fallback, suffix=str(bill.get("reference_number") or "") if statement else "")


@router.get("/bills/{bill_id}/receipt.pdf")
def download_staff_bill_pdf(bill_id: int, request: Request, user: dict = Depends(require_billing_staff)):
    with pool.connection() as conn:
        r = conn.execute(
            sql.SQL("SELECT {} FROM municipal_bills WHERE id = %s").format(sql.SQL(_BILL_COLS)),
            (bill_id,),
        ).fetchone()
        if not r:
            raise HTTPException(status_code=404, detail="Bill not found")
        require_bill_type_permission(user, r["bill_type"])
        bill = row_to_bill(r, include_private=True)
        letterhead = letterhead_html(conn)
        other_format = other_format_html(conn)
        pay_page = online_pay_base(conn, request)
        issued, instructions = _issued_on(conn, bill), _citation_instructions_html(conn, bill)
    pdf = render_bill_pdf(bill, letterhead, other_format, pay_page, issued=issued, instructions=instructions)
    safe_ref = re.sub(r"[^A-Za-z0-9._-]+", "_", str(bill.get("reference_number") or "receipt")).strip("_") or "receipt"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": _bill_file_name(bill, pdf, safe_ref),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/public/bills/{reference_number}/receipt.pdf")
def download_public_bill_pdf(reference_number: str, request: Request, verify: str = Query("", max_length=64)):
    with pool.connection() as conn:
        row = load_verified_public_bill(conn, reference_number, verify, request)
        letterhead = letterhead_html(conn)
        other_format = other_format_html(conn)
        pay_page = online_pay_base(conn, request)
    if not may_open_online(current_user(request), row, public_bill_types()):
        raise HTTPException(status_code=404, detail="Bill not found")
    bill = row_to_bill(row, include_private=False)
    with pool.connection() as conn:
        issued, instructions = _issued_on(conn, bill), _citation_instructions_html(conn, bill)
    pdf = render_bill_pdf(bill, letterhead, other_format, pay_page, issued=issued, instructions=instructions)
    safe_ref = re.sub(r"[^A-Za-z0-9._-]+", "_", str(bill.get("reference_number") or "receipt")).strip("_") or "receipt"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": _bill_file_name(bill, pdf, safe_ref),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
