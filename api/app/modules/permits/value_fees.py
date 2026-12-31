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

"""Fees of permit types priced by project value, worked out as the staff calculator does."""
from dataclasses import dataclass
from fractions import Fraction

from fastapi import HTTPException

from ...fee_formulas import FormulaError
from ...money import format_cents, read_cents
from ...rows import Conn, Row
from .fees import (
    PLAN_REVIEW_PCT,
    add_calculated_fees,
    compute_valuation_fee,
    plan_review_share,
    quoted_fee_cents,
    quoted_fee_for_submission,
    remove_superseded_fees,
    sync_permit_fee_totals,
)
from .activity import log_activity
from .catalog_fees import VALUATION_MODE, asks_value, charged_on_applying, item_formula
from .doli_ledger import load_ledger_config, surcharge_at_rate
from .loading import load_settings
from .schema import UNDECIDED_PERMIT_STATUSES

SURCHARGE_DESCRIPTION = "State Building Permit Surcharge"


def _value_cents(text: str | None) -> int:
    try:
        return read_cents(text) or 0
    except ValueError:  # an estimate saved before one amount was asked for
        return 0


@dataclass(frozen=True)
class ValueFee:
    """A fee worked out from the value of the work, in dollars."""

    base_fee: float
    plan_review_fee: float
    plan_review_pct: float
    basis: str

    @property
    def cents(self) -> int:
        return int(round(self.base_fee * 100)) + int(round(self.plan_review_fee * 100))


@dataclass(frozen=True)
class CatalogPrice:
    """What the catalog charges today for one application."""

    base_cents: int = 0
    by_value: ValueFee | None = None
    surcharge_cents: int = 0
    quoted: str = ""
    """The listed fee when nothing is charged on applying. "" when staff must work it out."""

    @property
    def total_cents(self) -> int | None:
        """None when the catalog names no amount."""
        if self.base_cents or self.by_value:
            return self.base_cents + (self.by_value.cents if self.by_value else 0) + self.surcharge_cents
        return quoted_fee_cents(self.quoted) if self.quoted else None


def _value_fee(conn: Conn, estimated_value: str | None, item: Row) -> ValueFee | None:
    """The fee of an item priced by value: by its own formula, or else by the brackets. None without a value.

    Plan review is charged only with the brackets, and only for work that needs plans.
    """
    cents = _value_cents(estimated_value)
    if cents <= 0:
        return None
    value = cents / 100
    formula = item_formula(item)
    if formula:
        try:
            fee_cents = formula.cents(value=Fraction(cents, 100))
        except FormulaError:  # more than can be charged at once: staff set the fee
            return None
        return ValueFee(fee_cents / 100, 0.0, 0.0, f"{formula.text}, valuation ${value:,.0f}")
    base_fee = compute_valuation_fee(value, load_settings(conn)["valuation_brackets"])
    percent = PLAN_REVIEW_PCT if item["requires_plans"] else 0.0
    return ValueFee(base_fee, plan_review_share(base_fee, percent), percent, f"Valuation ${value:,.0f}")


def _surcharge_by_value(conn: Conn, estimated_value: str | None, least: int) -> int:
    """The state surcharge in cents for this value, at the rate the fee report uses. 0 for a type without one.

    The amount set on the type is the least that is charged.
    """
    if least <= 0:
        return 0
    dollars = surcharge_at_rate(_value_cents(estimated_value) / 100, load_ledger_config(conn))
    return max(least, int(round(dollars * 100)))


def catalog_price(conn: Conn, t_row: Row, u_row: Row, estimated_value: str | None) -> CatalogPrice:
    """The one place that prices an application, a renewal and a renewal bill from the catalog."""
    surcharge_cents = int(t_row["state_surcharge_cents"] or 0)
    charged = charged_on_applying(t_row, u_row)
    if charged:
        return CatalogPrice(base_cents=charged, surcharge_cents=surcharge_cents)
    if asks_value(t_row, u_row):
        fee = _value_fee(conn, estimated_value, u_row)
        if fee:
            return CatalogPrice(by_value=fee, surcharge_cents=_surcharge_by_value(conn, estimated_value, surcharge_cents))
    if charged == 0:
        return CatalogPrice(quoted="$0.00")
    # Staff work out what a formula could not.
    quoted = "" if u_row["fee_formula"] else quoted_fee_for_submission(u_row["fee_amount"])
    return CatalogPrice(quoted=quoted)


def price_text(conn: Conn, use_id: int, estimated_value: str, *, for_staff: bool) -> str:
    """What an application of this value is charged on applying, or "" when it is not priced by value.

    An item that is not offered now has a price for staff only.
    """
    row = conn.execute(
        "SELECT t.pricing_mode, t.base_fee_cents, t.state_surcharge_cents, "
        "u.upfront_fee_cents, u.fee_formula, u.fee_amount, u.requires_plans, u.escrow_cents "
        "FROM permit_uses u JOIN permit_types t ON t.id = u.permit_type_id "
        "WHERE u.id = %s AND ((t.is_active AND u.is_active) OR %s)",
        (use_id, for_staff),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Permit item not found")
    price = catalog_price(conn, row, row, estimated_value)
    if not price or not price.by_value:
        return ""
    escrow = f" + {format_cents(row['escrow_cents'])} refundable escrow" if row["escrow_cents"] else ""
    return f"{format_cents(price.total_cents)}{escrow}"


def add_value_fee(conn: Conn, permit_id: int, fee: ValueFee, username: str) -> None:
    """Replace the permit's base and calculated fees with this one. The caller syncs the totals."""
    remove_superseded_fees(conn, permit_id, username)
    add_calculated_fees(conn, permit_id, fee.base_fee, fee.plan_review_fee, fee.basis, fee.plan_review_pct, username)


def _worked_out_by_someone_else(conn: Conn, permit_id: int, username: str) -> bool:
    """True when anyone but this person wrote one of the permit's calculated fee lines, as staff do with the calculator."""
    return bool(
        conn.execute(
            "SELECT 1 FROM permit_fee_entries WHERE permit_id = %s AND entry_type = 'fee' "
            "AND (description LIKE 'Calculated Permit Fee (%%' OR description LIKE 'Plan Review Fee (%%') "
            "AND recorded_by <> %s LIMIT 1",
            (permit_id, username),
        ).fetchone()
    )


def recharge_after_value_change(conn: Conn, permit_id: int, username: str, *, by_staff: bool) -> None:
    """Work the fee out again when the value of an undecided application is corrected.

    A fee staff have adjusted or waived is theirs to change. So is one they worked out themselves: when the applicant
    corrects the value, that fee is kept, and the permit's history asks staff to check it. A surcharge already paid is
    left as it is.
    """
    row = conn.execute(
        "SELECT p.estimated_value, t.state_surcharge_cents, COALESCE(u.requires_plans, FALSE) AS requires_plans, "
        "COALESCE(u.fee_formula, '') AS fee_formula FROM permits p "
        "JOIN permit_types t ON t.id = p.permit_type_id LEFT JOIN permit_uses u ON u.id = p.permit_use_id "
        "WHERE p.id = %s AND (t.pricing_mode = %s OR u.fee_formula <> '') AND p.status = ANY(%s) "
        "AND EXISTS (SELECT 1 FROM permit_fee_entries e WHERE e.permit_id = p.id "
        "            AND e.entry_type = 'fee' AND e.description LIKE 'Calculated Permit Fee (%%') "
        "AND NOT EXISTS (SELECT 1 FROM permit_fee_entries e WHERE e.permit_id = p.id "
        "                AND (e.entry_type IN ('adjustment', 'waiver') OR e.status = 'waived'))",
        (permit_id, VALUATION_MODE, list(UNDECIDED_PERMIT_STATUSES)),
    ).fetchone()
    if not row:
        return
    if not by_staff and _worked_out_by_someone_else(conn, permit_id, username):
        log_activity(
            conn, permit_id, "Fee Kept", username,
            "The estimated value was corrected. Staff worked out the fee, so it was not changed: check whether it should be.",
        )
        return
    fee = _value_fee(conn, row["estimated_value"], row)
    if fee:
        add_value_fee(conn, permit_id, fee, username)
        surcharge = _surcharge_by_value(conn, row["estimated_value"], int(row["state_surcharge_cents"] or 0))
        lines = "WHERE permit_id = %s AND entry_type = 'fee' AND category = 'state_surcharge' AND description = %s "
        conn.execute(
            "UPDATE permit_fee_entries SET amount_cents = %s " + lines + "AND status = 'unpaid'",
            (surcharge, permit_id, SURCHARGE_DESCRIPTION),
        )
        paid_otherwise = conn.execute(
            "SELECT 1 FROM permit_fee_entries " + lines + "AND status = 'paid' AND amount_cents <> %s",
            (permit_id, SURCHARGE_DESCRIPTION, surcharge),
        ).fetchone()
        if paid_otherwise:
            log_activity(
                conn, permit_id, "Surcharge Kept", username,
                f"The state surcharge was already paid, so it was not changed. At the corrected value it would be {format_cents(surcharge)}.",
            )
        sync_permit_fee_totals(conn, permit_id)
