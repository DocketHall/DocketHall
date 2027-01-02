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
"""Changes to the tables of agendas after their first release. Each one's number goes on from the last."""
from ...schema_changes.migration import Migration

_SCAN_QUEUE = """
CREATE TABLE agenda_scan_queue (
    agenda_id       BIGINT NOT NULL REFERENCES agendas(id) ON DELETE CASCADE,
    kind            TEXT NOT NULL CONSTRAINT agenda_scan_queue_kind_allowed CHECK (kind IN ('packet', 'minutes')),
    object_key      TEXT NOT NULL,
    next_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    attempts        INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (agenda_id, kind)
);
"""

MIGRATIONS: tuple[Migration, ...] = (
    Migration("0006", "scan_reading_queue", _SCAN_QUEUE),
)
