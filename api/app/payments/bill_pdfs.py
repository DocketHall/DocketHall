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

"""Bill receipts as PDFs. A module that issues statements prints those itself (``BillKind.print_statement``)."""
import re
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response

from ..values.dates import in_words
from ..messages import mail
from ..auth.sessions import current_user
from ..values.civic_time import city_timezone
from ..db import pool
from ..values.money import read_cents
from ..db.rows import Conn
from .stripe_api import get_external_payment_url
from .bill_kinds import kind_of, public_bill_types
from .bill_queries import get_bill
from .bill_status import OPEN_BILL_STATUSES
from .bills import (
    require_bill_type_permission,
    require_billing_staff,
    row_to_bill,
    load_verified_public_bill,
    may_open_online,
    pay_link,
)
from .stripe_queries import stripe_settings
from ..pdf.letterhead import letterhead_html
from ..pdf.ua import data_table_html, esc, esc_lines, kv_table_html, render_pdf_ua
from ..pdf_accessibility.status import other_format_html
from ..pdf.file_names import named_for_title
from ..text.words import words_for

router = APIRouter()


def pay_online_html(bill: dict, pay_page: str) -> str:
    """Where to pay this statement online. Nothing when the city takes no online payment or nothing is owed."""
    reference = bill.get("reference_number")
    if not pay_page or not reference or not read_cents(bill["balance_due"]):
        return ""
    return f"<p><strong>Pay online:</strong> {esc(pay_page + pay_link(reference))}</p>"


def online_pay_base(conn: Conn, bill_type: str) -> str:
    """This site's address, when a resident can look up a bill of this type on it and pay online. Else empty."""
    if bill_type not in public_bill_types():
        return ""
    stripe = stripe_settings(conn)
    if not (stripe and stripe["enabled"] and stripe["api_key"]) and not get_external_payment_url(conn):
        return ""
    return mail.email_base_url()


def still_due(bill: dict) -> str:
    """What is left to pay on a bill that is paid in part. Empty for any other."""
    if bill.get("payment_status") != "partial":
        return ""
    return bill["balance_due"]


def paid_rows(bill: dict) -> list[list[str]]:
    rows = [["Amount Paid", str(bill["amount_paid"])]] if bill.get("amount_paid") else []
    return [*rows, ["Still Due", still_due(bill)]] if still_due(bill) else rows


def _issued_on(conn: Conn, bill: dict) -> str:
    """The city's date on which the bill was made."""
    if not bill.get("created_at"):
        return ""
    return in_words(datetime.fromisoformat(bill["created_at"]).astimezone(city_timezone(conn)).date().isoformat())


def _instructions_html(conn: Conn, bill: dict) -> str:
    """How to pay a bill that is still owed, and how to contest it, for the paper handed to the person."""
    instructions = kind_of(bill["bill_type"]).paper_instructions
    return instructions(conn, bill) if instructions and bill["payment_status"] in OPEN_BILL_STATUSES else ""


def render_bill_pdf(
    bill: dict, letterhead: str = "", other_format: str = "", pay_page: str = "", *, issued: str = "", instructions: str = ""
) -> bytes:
    kind = kind_of(bill["bill_type"])
    # Other bills also keep bookkeeping values in statement_meta.
    if bill.get("statement_meta") and kind.print_statement:
        return kind.print_statement(bill, other_format, pay_page)

    details = [
        ("Reference #", bill["reference_number"]),
        ("Type", words_for("bill_type", bill["bill_type"])),
        ("Status", words_for("bill_status", bill["payment_status"])),
    ]
    if issued:
        details.append(("Date Issued", issued))
    # The public copy leaves the name out: the second detail that opens it does not prove who is asking.
    if bill.get("payer_name"):
        details.append((kind.payer_label, bill["payer_name"]))
    if bill.get("account_number"):
        details.append(("Account #", bill["account_number"]))
    if bill.get("service_address"):
        details.append(("Service / Property Address", bill["service_address"]))
    if bill.get("due_date"):
        details.append(("Due Date", in_words(bill["due_date"])))
    if bill.get("dispute_status"):
        details.append(("Dispute / Hearing Status", words_for("dispute_status", bill["dispute_status"])))

    items = bill.get("line_items") or [{"label": bill.get("description") or "Municipal Charge", "amount": bill.get("amount_due")}]
    rows = [[str(it.get("label") or "Charge"), str(it.get("amount") or "")] for it in items]
    rows.append(["Total Billed", str(bill.get("amount_due") or "$0.00")])
    rows += paid_rows(bill)

    description = str(bill.get("description") or "").strip()
    about = f"<h2>{kind.about_label}</h2><p>{esc_lines(description)}</p>" if description else ""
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
    # A resident's copy of a statement leaves out its details, so it is printed as a plain bill.
    if kind.print_statement:
        body += pay_online_html(bill, pay_page)
    return render_pdf_ua(f"{heading} — {bill['reference_number']}", body)


def _bill_file_name(bill: dict, pdf: bytes, fallback: str) -> str:
    # A statement's title names the account and not the bill. Every other title already has the reference.
    statement = bill.get("statement_meta") and kind_of(bill["bill_type"]).print_statement
    return named_for_title(pdf, fallback, suffix=str(bill.get("reference_number") or "") if statement else "")


@router.get("/bills/{bill_id}/receipt.pdf", response_class=Response)
def download_staff_bill_pdf(bill_id: int, user: dict = Depends(require_billing_staff)):
    with pool.connection() as conn:
        r = get_bill(conn, bill_id)
        if not r:
            raise HTTPException(status_code=404, detail="Bill not found")
        require_bill_type_permission(user, r["bill_type"])
        bill = row_to_bill(r, include_private=True)
        letterhead = letterhead_html(conn)
        other_format = other_format_html(conn)
        pay_page = online_pay_base(conn, bill["bill_type"])
        issued, instructions = _issued_on(conn, bill), _instructions_html(conn, bill)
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


@router.get("/public/bills/{reference_number}/receipt.pdf", response_class=Response)
def download_public_bill_pdf(reference_number: str, request: Request, verify: str = Query("", max_length=64)):
    with pool.connection() as conn:
        row = load_verified_public_bill(conn, reference_number, verify, request)
        letterhead = letterhead_html(conn)
        other_format = other_format_html(conn)
        pay_page = online_pay_base(conn, row["bill_type"])
    if not may_open_online(current_user(request), row, public_bill_types()):
        raise HTTPException(status_code=404, detail="Bill not found")
    bill = row_to_bill(row, include_private=False)
    with pool.connection() as conn:
        issued, instructions = _issued_on(conn, bill), _instructions_html(conn, bill)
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
