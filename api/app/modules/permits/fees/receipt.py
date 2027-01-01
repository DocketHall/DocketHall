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

"""The payment receipt or fee statement of a permit, as a PDF."""
import re

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from ....auth.sessions import require_permission
from ....values.civic_time import city_timezone, city_today
from ....values.dates import day_in_words, in_words
from ....db import pool
from ....values.money import format_cents
from ....pdf.file_names import named_for_title
from ....pdf.letterhead import letterhead_html
from ....pdf.ua import data_table_html, esc, kv_table_html, render_pdf_ua
from ....text.words import words_for
from ..access import check_permit_access
from ..loading import get_permit_or_404
from ..documents.printed import money_was_received

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
router = APIRouter()


@router.get("/{permit_id}/receipt", response_class=Response)
def get_permit_receipt_pdf(
    permit_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        permit = get_permit_or_404(conn, permit_id)
        letterhead = letterhead_html(conn)
    check_permit_access(permit, user)

    meta_rows = [
        ("Applicant", permit["applicant_name"] or "Not recorded"),
        ("Property Address", permit["property_address"] or "Not recorded"),
        ("Permit Type / Use", f"{permit['permit_type_name']} — {permit['permit_use_name']}"),
        ("Overall Payment Status", permit["payment_text"]),
    ]
    entries = permit.get("fee_entries") or []
    summary = permit["fee_summary"]
    # Not a receipt until the city has received something.
    title = "Payment Receipt" if money_was_received(summary) else "Fee Statement"
    ledger_html = ""
    if entries:
        tz = city_timezone()
        t_rows = [
            [
                day_in_words(e.get("created_at"), tz) or "Not recorded",
                words_for("fee_entry", e["entry_type"]),
                e["description"] + (f" (invoice {e['invoice_ref']})" if e["invoice_ref"] else ""),
                " / ".join(x for x in (words_for("payment_method", e.get("payment_method")), e.get("reference_number")) if x) or "None",
                format_cents(e['amount_cents']),
            ]
            for e in entries
        ]
        ledger_html = (
            "<h2>Itemized Fee &amp; Escrow Ledger</h2>"
            + data_table_html(["Date", "Type", "Description", "Method / Ref", "Amount"], t_rows, row_header=2)
        )
    sum_rows = [
        ("Total Fees Assessed", format_cents(summary.get('fees_assessed_cents', 0))),
        ("Waivers / Credits", format_cents(summary.get('waivers_cents', 0))),
        *([("Consultant Costs Above Escrow", format_cents(summary['escrow_shortfall_cents']))] if summary["escrow_shortfall_cents"] else []),
        ("Payments Received", format_cents(summary.get('payments_cents', 0))),
        ("Balance Due", format_cents(summary.get('balance_due_cents', 0))),
        *([("Not Collected", format_cents(summary['not_collected_cents']))] if summary["not_collected_cents"] else []),
        *([("Overpaid", format_cents(summary['overpaid_cents']))] if summary.get("overpaid_cents") else []),
        ("Escrow Still Due", format_cents(summary.get('escrow_due_cents', 0))),
        ("Escrow Deposited", format_cents(summary.get('escrow_deposited_cents', 0))),
        ("Escrow Refunded / Released", format_cents(summary.get('escrow_refunded_cents', 0))),
        *([("Consultant Costs Charged", format_cents(summary['escrow_charged_cents']))] if summary["escrow_charged_cents"] else []),
        ("Current Escrow Held", format_cents(summary.get('escrow_held_cents', 0))),
    ]
    body = (
        f"{letterhead}<h1>{title}</h1>"
        f'<p class="meta">Permit Number: <strong>{esc(permit['permit_number'] or "")}</strong> · Printed: {in_words(city_today())}</p>'
        f"{kv_table_html(meta_rows, caption='Permit Details')}"
        f"{ledger_html}"
        "<h2>Summary</h2>"
        f"{kv_table_html(sum_rows)}"
    )
    pdf_bytes = render_pdf_ua(f"{title} — {permit['permit_number'] or permit_id}", body)
    safe_pnum = _SAFE_FILENAME_RE.sub("_", str(permit["permit_number"] or "")).strip("._") or f"permit-{permit_id}"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": named_for_title(pdf_bytes, f"{safe_pnum}-{title.lower().replace(' ', '-')}"),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
