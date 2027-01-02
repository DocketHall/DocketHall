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

"""Changes to the agenda tables of cities that already exist. The numbers go on after those folded into ``TABLES``."""
from ...schema_changes.migration import Migration

MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        "0004",
        "several_motions_on_an_item",
        """
ALTER TABLE agenda_items ADD COLUMN minutes_vote_needed TEXT NOT NULL DEFAULT ''
    CONSTRAINT agenda_items_minutes_vote_needed_allowed CHECK (minutes_vote_needed IN (
        '', 'two_thirds_voting', 'majority_members', 'two_thirds_members', 'three_fourths_members', 'four_fifths_members'
    ));
CREATE TABLE agenda_item_motions (
    id                  BIGSERIAL PRIMARY KEY,
    agenda_item_id      BIGINT NOT NULL REFERENCES agenda_items(id) ON DELETE CASCADE,
    position            INTEGER NOT NULL,
    motion              TEXT NOT NULL,
    minutes_action      TEXT NOT NULL DEFAULT '',
    minutes_motion_by   TEXT NOT NULL DEFAULT '',
    minutes_second_by   TEXT NOT NULL DEFAULT '',
    minutes_vote        TEXT NOT NULL DEFAULT '',
    minutes_roll_call   JSONB NOT NULL DEFAULT '[]'::jsonb,
    minutes_vote_needed TEXT NOT NULL DEFAULT ''
        CONSTRAINT agenda_item_motions_minutes_vote_needed_allowed CHECK (minutes_vote_needed IN (
        '', 'two_thirds_voting', 'majority_members', 'two_thirds_members', 'three_fourths_members', 'four_fifths_members'
    )),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX agenda_item_motions_item_idx ON agenda_item_motions (agenda_item_id, position);
""",
    ),
)
