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
from ...money import read_cents
from ...rows import Conn
from .fees import (
    PLAN_REVIEW_PCT,
    add_calculated_fees,
    compute_valuation_fee,
    plan_review_share,
    remove_superseded_fees,
    sync_permit_fee_totals,
)
from .loading import load_settings

VALUATION_MODE = "valuation"
_UNDECIDED = ("submitted", "under_review", "needs_info")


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
        (permit_id, VALUATION_MODE, list(_UNDECIDED)),
    ).fetchone()
    if applies and charge_by_value(conn, permit_id, username):
        sync_permit_fee_totals(conn, permit_id)
