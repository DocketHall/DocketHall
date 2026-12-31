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

"""Changes to the tables of facilities and programs since they were first released."""
"""Changes to the tables of rentals and programs since the first release."""
from ...migrations import Migration
from ...values.money import read_fee
from ...schema_changes.text_to_cents import OldAmount, TextToCents, amount_or_free

_FEE_COLUMNS = (
    ("fee_amount_cents", "BIGINT NOT NULL DEFAULT 0 CHECK (fee_amount_cents >= 0)"),
    ("deposit_amount_cents", "BIGINT NOT NULL DEFAULT 0 CHECK (deposit_amount_cents >= 0)"),
)


def _fee(table: str) -> OldAmount:
    return OldAmount(table, "fee_amount", _FEE_COLUMNS, lambda text: dict(read_fee(text).columns))


MIGRATIONS: tuple[Migration, ...] = (
    TextToCents(version="0001", name="reservations_fees_in_cents", amounts=(
        OldAmount(
            "reservable_facilities", "daily_fee", (("daily_fee_cents", "BIGINT NOT NULL DEFAULT 0 CHECK (daily_fee_cents >= 0)"),),
            lambda text: {"daily_fee_cents": read_fee(text).total_cents},  # "$200 per day" was allowed once
        ),
        # Empty for a facility that is only rented by the day.
        OldAmount(
            "reservable_facilities", "hourly_fee", (("hourly_fee_cents", "BIGINT CHECK (hourly_fee_cents >= 0)"),), amount_or_free("hourly_fee_cents")
        ),
        OldAmount(
            "reservable_facilities", "deposit_amount", (("deposit_amount_cents", "BIGINT NOT NULL DEFAULT 0 CHECK (deposit_amount_cents >= 0)"),),
            amount_or_free("deposit_amount_cents"),
        ),
        _fee("facility_reservations"),
        _fee("recreation_programs"),
        _fee("program_registrations"),
    )),
)
