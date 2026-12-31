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

"""What the catalog says about the price of a permit item. `value_fees` charges it; the screens show the same.

An item is charged, in this order: by its own formula, its own amount, or what its category charges. Without any of them,
staff set the fee.
"""
from ...fee_formulas import Formula, Measure, read_formula
from ...money import format_cents
from ...rows import Row
from .fees import listed_fee_words, quoted_fee_for_submission

VALUATION_MODE = "valuation"
VALUE = Measure("value", "value", is_money=True, samples=(100, 2_000, 50_000, 1_000_000))


def item_formula(item: Row | dict) -> Formula | None:
    return read_formula(item["fee_formula"], (VALUE,)) if item["fee_formula"] else None


def charged_on_applying(kind: Row | dict, item: Row | dict) -> int | None:
    """The cents that every application for this item is charged. None when they depend on its value, or when staff set the fee."""
    formula = item_formula(item)
    if formula:
        return None if formula.uses(VALUE) else formula.cents()
    if item["upfront_fee_cents"] is not None:
        return int(item["upfront_fee_cents"])
    if kind["pricing_mode"] in ("fixed_instant", "base_plus_review") and (kind["base_fee_cents"] or 0) > 0:
        return int(kind["base_fee_cents"])
    return None


def asks_value(kind: Row | dict, item: Row | dict) -> bool:
    """Whether the fee is worked out from the value of the project."""
    formula = item_formula(item)
    if formula:
        return formula.uses(VALUE)
    # An item with its own amount, charged now or listed, is not priced by value.
    return kind["pricing_mode"] == VALUATION_MODE and item["upfront_fee_cents"] is None and not quoted_fee_for_submission(item["fee_amount"])


def _apply_fee_text(kind: Row | dict, item: Row | dict) -> str:
    cents, formula = charged_on_applying(kind, item), item_formula(item)
    escrow = f" + {format_cents(item['escrow_cents'])} refundable escrow" if item["escrow_cents"] else ""
    if cents == 0:
        return f"No fee to apply{escrow}"
    if cents is None and not formula:
        unpriced = "Worked out from your project value" if kind["pricing_mode"] == VALUATION_MODE else "Assessed upon review"
        return listed_fee_words(item["fee_amount"], item["fee_note"]) or f"{unpriced}{escrow}"
    fee = formula.text if formula and cents is None else format_cents(cents)
    surcharge = f" + {format_cents(kind['state_surcharge_cents'])} surcharge" if cents and kind["state_surcharge_cents"] else ""
    later = " (review fees may be added)" if kind["pricing_mode"] == "base_plus_review" else ""
    return f"{fee}{surcharge}{escrow}{later}"


# An item whose category is not offered now.
_NO_KIND = {"pricing_mode": "quote_required", "base_fee_cents": None, "state_surcharge_cents": 0}


def fee_to_apply(kind: Row | dict | None, item: Row | dict) -> dict:
    """What every screen shows about the price of an item, so that none works it out itself."""
    kind = kind or _NO_KIND
    return {
        "charged_cents": charged_on_applying(kind, item),
        "asks_value": asks_value(kind, item),
        "apply_fee_text": _apply_fee_text(kind, item),
    }
