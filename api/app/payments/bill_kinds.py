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

"""What differs from one type of bill to the next.

The module that issues a type supplies it (``Billing.bill_kinds``). The types here belong to none of them alone.
"""
from ..payable import BillKind
from ..registry import is_module_enabled, is_public_card_enabled, module_bill_kinds

# Licensing and permits both charge these.
GENERAL_KINDS = (
    BillKind(
        "license", module="licensing", label="License", number_prefix="LIC",
        permission="licensing.manage", ledger_route="license-fees", account_in_reference=True,
    ),
    BillKind(
        "misc", module="", label="Other", number_prefix="FEE",
        permission="licensing.manage", ledger_route="license-fees", account_in_reference=True,
    ),
)


def bill_kinds() -> list[BillKind]:
    return [*module_bill_kinds(), *GENERAL_KINDS]


def find_bill_kind(bill_type: str | None) -> BillKind | None:
    """The rules for a type of bill, or None if no installed module issues it."""
    return next((kind for kind in bill_kinds() if kind.bill_type == bill_type), None)


def kind_of(bill_type: str) -> BillKind:
    """The same, with the rules of a plain bill for a type that no installed module issues."""
    return find_bill_kind(bill_type) or BillKind(
        bill_type, module="", label="Other", number_prefix="FEE", permission="billing.manage", ledger_route="billing-manage",
    )


def bill_name(bill_type: str, reference: str) -> str:
    return f"{kind_of(bill_type).noun} {reference}"


def public_bill_types() -> set[str]:
    """The types residents may look up and pay now without signing in.

    Licenses and other fees have no section of the home page of their own. They are looked up on the Pay Bills page, so
    they are open whenever that page is: when a bill service that has a section is shown.
    """
    shown = {kind.bill_type for kind in bill_kinds() if kind.public_card and is_public_card_enabled(kind.public_card)}
    if shown:
        shown |= {kind.bill_type for kind in GENERAL_KINDS} & types_in_use()
    return shown


def types_in_use() -> set[str]:
    """The types whose module is on, or that belong to no module."""
    return {kind.bill_type for kind in bill_kinds() if not kind.module or is_module_enabled(kind.module)}
