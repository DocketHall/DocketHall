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
"""Changes to the tables since the first release. ``schema.py`` stays as it was then."""
from ...schema_changes.migration import Migration

MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        "0002",
        "returned_deposits",
        """
-- What became of a deposit that was paid. NULL until staff say so; less than the deposit when the city kept some of it.
ALTER TABLE facility_reservations ADD COLUMN deposit_returned_cents INTEGER
    CONSTRAINT facility_reservations_deposit_returned_cents_allowed CHECK (deposit_returned_cents BETWEEN 0 AND deposit_cents);
ALTER TABLE facility_reservations ADD COLUMN deposit_settled_on DATE;
-- The check number or receipt of what was given back, and why the rest was kept.
ALTER TABLE facility_reservations ADD COLUMN deposit_reference TEXT NOT NULL DEFAULT '';
ALTER TABLE facility_reservations ADD COLUMN deposit_kept_reason TEXT NOT NULL DEFAULT '';
""",
    ),
    Migration(
        "0003",
        "rental_agreements",
        """
-- What a renter must accept before they can ask for this facility. '' when there is nothing to accept.
ALTER TABLE reservable_facilities ADD COLUMN agreement TEXT NOT NULL DEFAULT '';
-- The words that this renter accepted, as they were then, and when.
ALTER TABLE facility_reservations ADD COLUMN agreement TEXT NOT NULL DEFAULT '';
ALTER TABLE facility_reservations ADD COLUMN agreed_at TIMESTAMPTZ;
""",
    ),
)
