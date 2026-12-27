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
from ...money import exact, read_cents, round_dollars
from ...rows import Conn
from .fees import (
    PLAN_REVIEW_PCT,
    add_calculated_fees,
    compute_valuation_fee,
    plan_review_share,
    remove_superseded_fees,
    sync_permit_fee_totals,
)
from .doli_ledger import load_ledger_config
from .loading import load_settings
from .schema import UNDECIDED_PERMIT_STATUSES

VALUATION_MODE = "valuation"
SURCHARGE_DESCRIPTION = "State Building Permit Surcharge"


def _value_cents(text: str | None) -> int:
    try:
        return read_cents(text) or 0
    except ValueError:  # an estimate saved before one amount was asked for
        return 0


def charge_by_value(conn: Conn, permit_id: int, username: str) -> bool:
    """Replace the permit's base and calculated fees with those for its value. False when it names no value.

    Plan review is charged only for work that needs plans. The caller syncs the totals.
    """
    row = conn.execute(
        "SELECT p.estimated_value, u.requires_plans FROM permits p "
        "LEFT JOIN permit_uses u ON u.id = p.permit_use_id WHERE p.id = %s",
        (permit_id,),
    ).fetchone()
    cents = _value_cents(row["estimated_value"]) if row else 0
    if not row or cents <= 0:
        return False
    value = cents / 100
    base_fee = compute_valuation_fee(value, load_settings(conn)["valuation_brackets"])
    percent = PLAN_REVIEW_PCT if row["requires_plans"] else 0.0
    remove_superseded_fees(conn, permit_id, username)
    add_calculated_fees(conn, permit_id, base_fee, plan_review_share(base_fee, percent), f"Valuation ${value:,.0f}", percent, username)
    return True


def surcharge_by_value(conn: Conn, permit_id: int) -> int:
    """The state surcharge in cents for the permit's value, at the rate the fee report uses. 0 for a type without one.

    The amount set on the type is the least that is charged.
    """
    row = conn.execute(
        "SELECT p.estimated_value, t.state_surcharge_cents FROM permits p "
        "JOIN permit_types t ON t.id = p.permit_type_id WHERE p.id = %s",
        (permit_id,),
    ).fetchone()
    least = int(row["state_surcharge_cents"] or 0) if row else 0
    if not row or least <= 0:
        return 0
    rate = load_ledger_config(conn)["surcharge_rate"]
    dollars = round_dollars(exact(_value_cents(row["estimated_value"])) / 100 * exact(rate))
    return max(least, int(round(dollars * 100)))


def recharge_after_value_change(conn: Conn, permit_id: int, username: str) -> None:
    """Work the fee out again when the value of an undecided application is corrected.

    A fee staff have adjusted or waived is theirs to change.
    """
    applies = conn.execute(
        "SELECT 1 FROM permits p JOIN permit_types t ON t.id = p.permit_type_id "
        "WHERE p.id = %s AND t.pricing_mode = %s AND p.status = ANY(%s) "
        "AND EXISTS (SELECT 1 FROM permit_fee_entries e WHERE e.permit_id = p.id "
        "            AND e.entry_type = 'fee' AND e.description LIKE 'Calculated Permit Fee (%%') "
        "AND NOT EXISTS (SELECT 1 FROM permit_fee_entries e WHERE e.permit_id = p.id "
        "                AND (e.entry_type IN ('adjustment', 'waiver') OR e.status = 'waived'))",
        (permit_id, VALUATION_MODE, list(UNDECIDED_PERMIT_STATUSES)),
    ).fetchone()
    if applies and charge_by_value(conn, permit_id, username):
        conn.execute(
            "UPDATE permit_fee_entries SET amount_cents = %s, status = 'unpaid', paid_at = NULL "
            "WHERE permit_id = %s AND entry_type = 'fee' AND category = 'state_surcharge' AND description = %s",
            (surcharge_by_value(conn, permit_id), permit_id, SURCHARGE_DESCRIPTION),
        )
        sync_permit_fee_totals(conn, permit_id)
