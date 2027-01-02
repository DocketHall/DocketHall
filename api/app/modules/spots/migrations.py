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
        "0001",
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
    Migration(
        "0002",
        "waiting_list",
        """
-- Who may put themselves on the waiting list of a map. '' is no list, and 'staff' is a list that only staff add people to.
ALTER TABLE spot_maps ADD COLUMN waitlist TEXT NOT NULL DEFAULT ''
    CONSTRAINT spot_maps_waitlist_allowed CHECK (waitlist IN ('', 'staff', 'residents', 'everyone'));

-- People who wait for a spot on a map. A row goes once they have one.
CREATE TABLE spot_waitlist (
    id                BIGSERIAL PRIMARY KEY,
    map_id            BIGINT NOT NULL REFERENCES spot_maps(id) ON DELETE RESTRICT,
    name              TEXT NOT NULL,
    email             TEXT NOT NULL DEFAULT '',
    phone             TEXT NOT NULL DEFAULT '',
    note              TEXT NOT NULL DEFAULT '',
    staff_note        TEXT NOT NULL DEFAULT '',
    joined_on         DATE NOT NULL,
    -- The spot that is kept for them, in which season and until when.
    offered_period_id BIGINT REFERENCES spot_periods(id) ON DELETE SET NULL,
    offered_spot_id   BIGINT REFERENCES spots(id) ON DELETE SET NULL,
    offered_until     TIMESTAMPTZ,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX spot_waitlist_map_idx ON spot_waitlist (map_id, joined_on, id);
CREATE UNIQUE INDEX spot_waitlist_email_uniq ON spot_waitlist (map_id, LOWER(email)) WHERE email <> '';
CREATE INDEX spot_waitlist_offered_period_idx ON spot_waitlist (offered_period_id) WHERE offered_period_id IS NOT NULL;
CREATE INDEX spot_waitlist_offered_spot_idx ON spot_waitlist (offered_spot_id) WHERE offered_spot_id IS NOT NULL;
""",
    ),
    Migration(
        "0003",
        "reduced_prices",
        """
-- Why staff sold the spots for less than the price of the season. '' when they did not.
ALTER TABLE spot_orders ADD COLUMN price_reason TEXT NOT NULL DEFAULT '';
""",
    ),
)
