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

"""What changed in the tables of the website since they were first made."""
from ...schema_changes.migration import Migration

MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        "0002",
        "city_fees",
        """
-- The fees that no module charges, such as for a copy or a returned check. The others are read from where they are charged.
CREATE TABLE city_fees (
    id         BIGSERIAL PRIMARY KEY,
    category   TEXT NOT NULL DEFAULT 'Other fees',
    name       TEXT NOT NULL,
    fee        TEXT NOT NULL,
    note       TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_public  BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
""",
    ),
    Migration(
        "0003",
        "website_check",
        """
-- What the last look at each outside address on the website found. An address that is no longer on it is deleted.
CREATE TABLE city_link_checks (
    url          TEXT PRIMARY KEY,
    -- What is wrong with it, in words. '' while it works, or when the other site does not say.
    problem      TEXT NOT NULL DEFAULT '',
    -- How many looks in a row found it broken, and since when.
    failures     INTEGER NOT NULL DEFAULT 0,
    failed_since TIMESTAMPTZ,
    checked_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Who last said that an old page, answer or entry is still right. Its name is that of its form, such as page-12.
CREATE TABLE city_content_reviews (
    content     TEXT PRIMARY KEY,
    reviewed_by TEXT NOT NULL,
    reviewed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
""",
    ),
)
