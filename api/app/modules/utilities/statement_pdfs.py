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

"""Utility statements as PDFs."""
from ...values.dates import dates_in, in_words
from ...payments.bill_pdfs import paid_rows, pay_online_html, still_due
from ...payments.mailing_addresses import postal_lines
from ...pdf.ua import data_table_html, esc, kv_table_html, render_pdf_ua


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
    cust_block = "<br/>".join(esc(x) for x in (cust_name, *postal_lines(meta)) if x)
    details = [
        (k, v) for k, v in (
            ("Billing Date", in_words(meta.get("billing_date") or "")),
            ("Due Date", in_words(bill.get("due_date") or meta.get("due_date") or "")),
            ("Account Number", bill.get("account_number") or meta.get("account_number") or ""),
            ("Reference Number", bill.get("reference_number") or ""),
            ("Billing Cycle", str(meta.get("billing_cycle") or "")),
            ("Service Address", bill.get("service_address") or meta.get("service_address") or ""),
            ("Service Period", dates_in(meta.get("service_period") or "")),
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
                in_words(m_row.get("prev_date") or ""),
                in_words(m_row.get("cur_date") or ""),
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
    if meta.get("credit_left_display"):
        c_rows.append(["Credit Left on the Account", meta["credit_left_display"]])
    left = still_due(bill)
    if left:
        c_rows += paid_rows(bill)
    after_due = ""
    due_str = in_words(bill.get("due_date") or meta.get("due_date") or "")
    # Without a due date, a bill is never late. Once the fee is on the bill or some is paid, the amount is another.
    if due_str and meta.get("after_due_date_amount") and not left and not bill.get("late_fee_applied"):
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
            ("Due Date", in_words(bill.get("due_date") or "")),
            ("Still Due" if left else "Total Due", left or bill.get("amount_due") or "$0.00"),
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
        f"{pay_online_html(bill, pay_page)}{after_due}{promo}{other_format}"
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
        return dates_in(meta["service_period"])
    if meta.get("billing_date"):
        return f"billed {in_words(meta['billing_date'])}"
    due = bill.get("due_date") or meta.get("due_date")
    return f"due {in_words(due)}" if due else ""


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
