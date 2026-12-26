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

"""What a bill is made of: the requests that add and change one, its amounts and dates, and how it is shown."""

from datetime import date
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..email_addresses import validate_email_field
from ..field_errors import field_error
from ..money import format_cents, parse_fee_cents, read_cents


BillType = Literal["utility", "citation", "license", "misc"]


BillStatus = Literal["unpaid", "paid", "waived"]


# Longer numbers are no amount of money, and too long for exact arithmetic.
BILL_AMOUNT_RE = re.compile(r"^\$?\s*\d[\d,]{0,14}(?:\.\d{1,2})?$")


MAX_CITATION_CENTS = 100_000_000  # $1,000,000, the most a fine set on a code case may be too
_TOO_MUCH = "A citation can be at most $1,000,000"


_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_BAD_DATE = "Enter a valid date, such as 2026-12-31"
_NO_AMOUNT = "Enter an amount above zero, such as $65.00"


class BillLineItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(..., min_length=1, max_length=200)
    amount: str = Field(default="", max_length=32)

    @field_validator("label")
    @classmethod
    def _clean_label(cls, v: str) -> str:
        clean = v.strip()
        if not clean:
            raise ValueError("Line item label cannot be empty")
        return clean

    @field_validator("amount")
    @classmethod
    def _clean_amount(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            return ""
        if not BILL_AMOUNT_RE.match(cleaned):
            raise ValueError("Invalid line item amount format")
        cents = parse_fee_cents(cleaned)
        if cents < 0:
            raise ValueError("Line item amount cannot be negative")
        return f"${cents / 100:.2f}"


class BillIn(BaseModel):
    reference_number: str = Field(default="", max_length=64)
    bill_type: BillType = "utility"
    account_number: str = Field(default="", max_length=64)
    payer_name: str = Field(default="", max_length=160)
    payer_email: str = Field(default="", max_length=254)
    service_address: str = Field(default="", max_length=240)
    description: str = Field(default="", max_length=500)
    amount_due: str = Field(default="", max_length=32)
    due_date: str = Field(default="", max_length=32)
    notes: str = Field(default="", max_length=2000)
    gl_account_code: str = Field(default="", max_length=64)
    line_items: list[BillLineItemIn] | None = Field(default=None, max_length=100)
    # Whether to email the payer now. Left out, every bill is emailed but a utility bill, which staff release.
    send_email: bool | None = None

    _validate_payer_email = field_validator("payer_email")(validate_email_field)


class BillPatchIn(BaseModel):
    bill_type: BillType | None = None
    account_number: str | None = Field(default=None, max_length=64)
    payer_name: str | None = Field(default=None, max_length=160)
    payer_email: str | None = Field(default=None, max_length=254)
    service_address: str | None = Field(default=None, max_length=240)
    description: str | None = Field(default=None, max_length=500)
    amount_due: str | None = Field(default=None, max_length=32)
    due_date: str | None = Field(default=None, max_length=32)
    payment_status: BillStatus | None = None
    payment_method: str | None = Field(default=None, max_length=64)
    payment_ref: str | None = Field(default=None, max_length=128)
    notes: str | None = Field(default=None, max_length=2000)
    amount_paid: str | None = Field(default=None, max_length=32)
    dispute_status: str | None = Field(default=None, max_length=32)
    # Holds the resident's reason (up to 2,000 characters) and the decision under it.
    dispute_notes: str | None = Field(default=None, max_length=5000)
    gl_account_code: str | None = Field(default=None, max_length=64)
    line_items: list[BillLineItemIn] | None = Field(default=None, max_length=100)

    _validate_payer_email = field_validator("payer_email")(validate_email_field)


_PUBLIC_SAFE_META_KEYS = {
    "billing_period",
    "period_start",
    "period_end",
    "statement_date",
    "cycle",
    "meter_number",
    "previous_reading",
    "current_reading",
    "usage",
    "usage_units",
    "rate_tier",
    "service_type",
    "account_type",
    "ordinance_section",
}


def _signed_cents(item) -> int | None:
    """The cents a stored charge line states, or None when it is not one plain amount."""
    text = str(item.get("amount") if isinstance(item, dict) else "").strip()
    try:
        cents = read_cents(text.removeprefix("-"))
    except ValueError:
        return None
    return -cents if cents is not None and text.startswith("-") else cents


def _charge_lines(r) -> list:
    """The bill's charges, with a line for what changed its total afterwards, so that they add up to it.

    A hearing or a correction changes the amount and leaves the lines as first billed. A utility
    statement's total also carries a balance that is not a line, so its lines are left alone.
    """
    items = r["line_items"] if isinstance(r["line_items"], list) else []
    amounts = [_signed_cents(item) for item in items]
    if r["bill_type"] == "utility" or r["amount_due_cents"] is None or not items or any(a is None for a in amounts):
        return items
    change = r["amount_due_cents"] - sum(a for a in amounts if a is not None)
    if not change:
        return items
    # harmless: a change of nothing has already returned, so "<" and "<=" agree
    label = "Reduced at hearing" if change < 0 and r["dispute_status"] == "upheld" else "Adjustment"
    return [*items, {"label": label, "amount": f"{'-' if change < 0 else ''}{format_cents(abs(change))}"}]


def row_to_bill(r, include_private: bool = True) -> dict:
    raw_meta = r["statement_meta"] if isinstance(r["statement_meta"], dict) else {}
    stmt_meta = (
        raw_meta
        if include_private
        else {k: v for k, v in raw_meta.items() if str(k).lower() in _PUBLIC_SAFE_META_KEYS}
    )
    out = {
        "id": r["id"],
        "reference_number": r["reference_number"],
        "bill_type": r["bill_type"],
        "account_number": r["account_number"],
        "service_address": r["service_address"],
        "description": r["description"],
        "amount_due": format_cents(r["amount_due_cents"]),
        "due_date": r["due_date"],
        "payment_status": r["payment_status"],
        "paid_at": r["paid_at"].isoformat() if r["paid_at"] else None,
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "line_items": _charge_lines(r),
        "amount_paid": format_cents(r["amount_paid_cents"]),
        "late_fee_applied": bool(r["late_fee_applied"]),
        "dispute_status": r["dispute_status"] or "",
        "gl_account_code": r["gl_account_code"] or "",
        "statement_meta": stmt_meta,
    }
    if include_private:
        out.update({
            "payer_name": r["payer_name"],
            "payer_email": r["payer_email"],
            "payment_method": r["payment_method"],
            "payment_ref": r["payment_ref"],
            "mail_provider": r["mail_provider"] or "",
            "mail_job_id": r["mail_job_id"] or "",
            "mail_status": r["mail_status"] or "",
            "mailed_at": r["mailed_at"].isoformat() if r["mailed_at"] else None,
            "notice_held": r["notice_held"],
            "notes": r["notes"],
            "created_by": r["created_by"],
            "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
            "dispute_notes": r["dispute_notes"] or "",
            "dispute_contact_email": r["dispute_contact_email"],
            "dispute_contact_phone": r["dispute_contact_phone"],
        })
    return out


def validate_optional_iso_date(raw: str | None, field_name: str = "due_date") -> str:
    cleaned = (raw or "").strip()
    if not cleaned:
        return ""
    if not _ISO_DATE_RE.match(cleaned):
        raise field_error(_BAD_DATE, field_name)
    try:
        date.fromisoformat(cleaned)
    except ValueError as exc:
        raise field_error(_BAD_DATE, field_name) from exc
    return cleaned


def read_bill_amount(raw: str, *, allow_zero: bool = False) -> str:
    """The amount as "$65.00", or "" for an allowed blank. Raises ValueError saying what to enter instead."""
    cleaned = raw.strip()
    if not cleaned:
        if allow_zero:
            return ""
        raise ValueError(_NO_AMOUNT)
    if not BILL_AMOUNT_RE.match(cleaned):
        raise ValueError("Enter a dollar amount, such as $65.00")
    cents = parse_fee_cents(cleaned)
    if cents < 0 or (not allow_zero and cents <= 0):
        raise ValueError(_NO_AMOUNT)
    return f"${cents / 100:.2f}"


def validate_bill_amount(raw: str, *, field_name: str, allow_zero: bool = False) -> str:
    """`read_bill_amount` for a route: refuses with an error that names the field for the form, not in its words."""
    try:
        return read_bill_amount(raw, allow_zero=allow_zero)
    except ValueError as exc:
        raise field_error(str(exc), field_name) from exc


def check_citation_amount(cents: int) -> None:
    if cents > MAX_CITATION_CENTS:
        raise field_error(_TOO_MUCH, "amount_due")


def check_due_date(due_date: str, today: date) -> None:
    """Refuse a due date that would make the bill overdue at once. No due date is fine."""
    if due_date and date.fromisoformat(due_date) < today:
        raise field_error("The due date cannot be in the past", "due_date")


def check_new_citation(values: dict, line_items: list[BillLineItemIn], today: date) -> None:
    """What a citation entered by hand must say. ``values`` are those about to be saved."""
    check_citation_amount(values["amount_due_cents"])
    if not values["description"]:
        raise field_error("Describe the violation", "description")
    if not values["payer_name"] and not values["service_address"]:
        raise field_error("Enter the payer's name or the property address", "payer_name", "service_address")
    check_due_date(values["due_date"], today)
    amounts = [parse_fee_cents(item.amount) for item in line_items if item.amount]
    if amounts and sum(amounts) != values["amount_due_cents"]:
        raise field_error(
            f"The line items add up to {format_cents(sum(amounts))}, not the total of "
            f"{format_cents(values['amount_due_cents'])}",
            "line_items",
        )
