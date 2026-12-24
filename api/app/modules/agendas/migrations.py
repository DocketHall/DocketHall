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

"""Changes to the module's tables since they were first released."""
from ...migrations import Migration

# What the public may find: approved minutes only. PostgreSQL works it out again whenever a row changes, also when only
# the status of the minutes does. Whether the agenda itself is public is for each query to check.
_PUBLIC_SEARCH = """
ALTER TABLE agendas ADD COLUMN public_search tsvector GENERATED ALWAYS AS (
    to_tsvector(
        'english',
        title || ' ' || body || ' ' || uploaded_packet_text || ' ' ||
        CASE WHEN minutes_status = 'approved' THEN uploaded_minutes_text ELSE '' END
    )
) STORED;
CREATE INDEX agendas_public_search_idx ON agendas USING GIN (public_search);
"""


MIGRATIONS = (
    Migration(
        "0001", "comment_client_key",
        "ALTER TABLE agenda_public_comments ADD COLUMN client_key TEXT NOT NULL DEFAULT ''",
    ),
    Migration("0002", "public_search", _PUBLIC_SEARCH),
)
