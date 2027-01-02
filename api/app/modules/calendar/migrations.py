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
        "repeating_events",
        """
-- The same number for events that were added together because they repeat: the id of the first. That one may be gone by now.
ALTER TABLE calendar_events ADD COLUMN series_id BIGINT;
CREATE INDEX calendar_events_series_idx ON calendar_events (series_id, event_date) WHERE series_id IS NOT NULL;
""",
    ),
)
