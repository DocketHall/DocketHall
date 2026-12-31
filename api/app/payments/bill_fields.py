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
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from ..dates import day_text, parse_optional_date
from ..bounded_types import Email, RequiredText
from ..field_errors import field_error
from ..money import format_cents, read_cents, read_signed_cents
from ..words import PAID_BY, words_for
from .bill_status import less_than_paid, owed_cents


BillType = Literal["utility", "citation", "license", "misc"]


def _known_method(code: str) -> str:
    method = code.strip().lower().replace(" ", "_")
    if method and method not in PAID_BY:
        raise ValueError(f"Choose how it was paid: {', '.join(words_for('payment_method', known) for known in PAID_BY)}")
    return method


PaymentMethodIfAny = Annotated[str, AfterValidator(_known_method)]
PaymentMethod = Annotated[PaymentMethodIfAny, AfterValidator(lambda method: method or "check")]
BillStatus = Literal["unpaid", "paid", "waived"]


MAX_CITATION_CENTS = 100_000_000  # $1,000,000, the most a fine set on a code case may be too
_TOO_MUCH = "A citation can be at most $1,000,000"


_BAD_DATE = "Enter a valid date, such as 2026-12-31"


class BillLineItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: RequiredText = Field(..., max_length=200)
    amount: RequiredText = Field(..., max_length=32)

    @field_validator("amount")
    @classmethod
    def _clean_amount(cls, v: str, info: ValidationInfo) -> str:
        try:
            cents = read_cents(v)
        except ValueError:
            cents = None
        if cents is None:
            raise ValueError(f"Enter a dollar amount for the line \"{info.data.get('label', '')}\", such as $1,234.50")
        return format_cents(cents)


class BillIn(BaseModel):
    reference_number: str = Field(default="", max_length=64)
    bill_type: BillType = "utility"
    account_number: str = Field(default="", max_length=64)
    payer_name: str = Field(default="", max_length=160)
    payer_email: Email = ""
    service_address: str = Field(default="", max_length=240)
    description: str = Field(default="", max_length=500)
    amount_due: str = Field(default="", max_length=32)
    due_date: str = Field(default="", max_length=32)
    notes: str = Field(default="", max_length=2000)
    gl_account_code: str = Field(default="", max_length=64)
    line_items: list[BillLineItemIn] | None = Field(default=None, max_length=100)
    # Whether to email the payer now. Left out, every bill is emailed but a utility bill, which staff release.
    send_email: bool | None = None



class BillPatchIn(BaseModel):
    bill_type: BillType | None = None
    account_number: str | None = Field(default=None, max_length=64)
    payer_name: str | None = Field(default=None, max_length=160)
    payer_email: Email | None = None
    service_address: str | None = Field(default=None, max_length=240)
    description: str | None = Field(default=None, max_length=500)
    amount_due: str | None = Field(default=None, max_length=32)
    due_date: str | None = Field(default=None, max_length=32)
    payment_status: BillStatus | None = None
    payment_method: PaymentMethod | None = Field(default=None, max_length=64)
    payment_ref: str | None = Field(default=None, max_length=128)
    notes: str | None = Field(default=None, max_length=2000)
    amount_paid: str | None = Field(default=None, max_length=32)
    dispute_status: str | None = Field(default=None, max_length=32)
    # Holds the resident's reason (up to 2,000 characters) and the decision under it.
    dispute_notes: str | None = Field(default=None, max_length=5000)
    gl_account_code: str | None = Field(default=None, max_length=64)
    line_items: list[BillLineItemIn] | None = Field(default=None, max_length=100)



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


def _line_cents(item) -> int | None:
    """The cents a stored charge line states, or None when it is not one plain amount."""
    try:
        return read_signed_cents(item.get("amount") if isinstance(item, dict) else "")
    except ValueError:
        return None


def _charge_lines(r, *, with_carried: bool) -> list:
    """The bill's charges, with a line for what changed its total afterwards, so that they add up to it.

    A hearing or a correction changes the amount and leaves the lines as first billed. A utility
    statement's total also carries what was owed before, which the statement itself shows apart from its lines:
    `with_carried` adds that too.
    """
    items = r["line_items"] if isinstance(r["line_items"], list) else []
    amounts = [_line_cents(item) for item in items]
    if (r["bill_type"] == "utility" and not with_carried) or r["amount_due_cents"] is None or not items or any(a is None for a in amounts):
        return items
    change = r["amount_due_cents"] - sum(a for a in amounts if a is not None)
    if not change:
        return items
    if r["bill_type"] == "utility":
        # harmless: a change of nothing has already returned, so ">" and ">=" agree
        return [{"label": "Balance carried over" if change > 0 else "Credit carried over", "amount": format_cents(change)}, *items]
    # harmless: a change of nothing has already returned, so "<" and "<=" agree
    label = "Reduced at hearing" if change < 0 and r["dispute_status"] == "upheld" else "Adjustment"
    return [*items, {"label": label, "amount": format_cents(change)}]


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
        "due_date": day_text(r["due_date"]),
        "payment_status": r["payment_status"],
        "paid_at": r["paid_at"].isoformat() if r["paid_at"] else None,
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "line_items": _charge_lines(r, with_carried=not include_private),
        "amount_paid": format_cents(r["amount_paid_cents"]),
        "balance_due": format_cents(owed_cents(r)),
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


def read_due_date(raw: str | None) -> date | None:
    return parse_optional_date(raw, _BAD_DATE, field="due_date")


def check_citation_amount(cents: int) -> None:
    if cents > MAX_CITATION_CENTS:
        raise field_error(_TOO_MUCH, "amount_due")


def check_due_date(due_date: date | None, today: date) -> None:
    """Refuse a due date that would make the bill overdue at once. No due date is fine."""
    if due_date and due_date < today:
        raise field_error("The due date cannot be in the past", "due_date")


def check_covers_paid(due_cents: int | None, paid_cents: int) -> None:
    """Refuse a new amount below what stays paid. None is an amount that is not changed."""
    if due_cents is not None and (problem := less_than_paid(due_cents, paid_cents)):
        raise field_error(problem, "amount_due")


def check_line_items(line_items: list[BillLineItemIn] | None, total_cents: int) -> None:
    """The lines of a bill say what its total is made of. A bill may have none."""
    added = sum(read_cents(item.amount) or 0 for item in line_items or [])
    if line_items and added != total_cents:
        raise field_error(
            f"The line items add up to {format_cents(added)}, not the total of {format_cents(total_cents)}", "line_items"
        )


def check_new_citation(values: dict, today: date) -> None:
    """What a citation entered by hand must say. ``values`` are those about to be saved."""
    check_citation_amount(values["amount_due_cents"])
    if not values["description"]:
        raise field_error("Describe the violation", "description")
    if not values["payer_name"] and not values["service_address"]:
        raise field_error("Enter the payer's name or the property address", "payer_name", "service_address")
    check_due_date(values["due_date"], today)
