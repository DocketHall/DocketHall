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
        "renewals",
        """
-- Until renewals_until, a spot that somebody had in the season renewals_from_id is kept for them.
ALTER TABLE spot_periods ADD COLUMN renewals_from_id BIGINT REFERENCES spot_periods(id) ON DELETE SET NULL;
ALTER TABLE spot_periods ADD COLUMN renewals_until TIMESTAMPTZ;
-- Nothing is kept for somebody who had the spot this many seasons in a row. 0 is no limit.
ALTER TABLE spot_periods ADD COLUMN renewals_most_seasons INTEGER NOT NULL DEFAULT 0
    CONSTRAINT spot_periods_renewals_most_seasons_not_negative CHECK (renewals_most_seasons >= 0);
CREATE INDEX spot_periods_renewals_from_idx ON spot_periods (renewals_from_id) WHERE renewals_from_id IS NOT NULL;
""",
    ),
)
