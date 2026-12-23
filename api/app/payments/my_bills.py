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


"""A resident's own bills, for their My Account page."""

from ..module_parts import AccountPage
from ..money import format_cents
from .bill_queries import BILL_TYPE_MODULES


def bills_for_email(page: AccountPage, enabled: set[str]) -> list[dict]:
    """Bills for this address, from the modules that are on."""
    allowed = [bill_type for bill_type, module in BILL_TYPE_MODULES.items() if module in enabled] + ["misc"]
    rows = page.conn.execute(
        "SELECT id, reference_number, bill_type, account_number, service_address, "
        "description, amount_due_cents, due_date, payment_status, created_at, amount_paid_cents "
        "FROM municipal_bills WHERE LOWER(payer_email) = LOWER(%s) AND bill_type = ANY(%s) "
        "ORDER BY (payment_status IN ('unpaid', 'partial')) DESC, id DESC LIMIT %s OFFSET %s",
        (page.email, allowed, page.limit, page.offset),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "reference_number": r["reference_number"],
            "bill_type": r["bill_type"],
            "account_number": r["account_number"] or "",
            "service_address": r["service_address"] or "",
            "description": r["description"] or "",
            "amount_due": format_cents(r["amount_due_cents"]),
            "due_date": r["due_date"] or "",
            "payment_status": r["payment_status"] or "unpaid",
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "amount_paid": format_cents(r["amount_paid_cents"]),
            "balance_due": _balance_due(r["amount_due_cents"], r["amount_paid_cents"]) if r["payment_status"] in ("unpaid", "partial") else "",
        }
        for r in rows
    ]


def _balance_due(due_cents: int | None, paid_cents: int | None) -> str:
    return format_cents(max(0, (due_cents or 0) - (paid_cents or 0)))
