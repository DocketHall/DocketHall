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
"""Changes to the permit tables of cities that already exist. The numbers go on after those folded into ``TABLES``."""
from ...schema_changes.migration import Migration

MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        "0008",
        "escrow_charge",
        """
        ALTER TABLE permit_fee_entries DROP CONSTRAINT permit_fee_entries_entry_type_allowed;
        ALTER TABLE permit_fee_entries ADD CONSTRAINT permit_fee_entries_entry_type_allowed CHECK (entry_type IN (
            'fee', 'payment', 'refund', 'waiver', 'escrow_deposit', 'escrow_refund', 'escrow_charge', 'adjustment'
        ));
        ALTER TABLE permit_fee_entries ADD COLUMN invoice_date DATE;
        """,
    ),
)
