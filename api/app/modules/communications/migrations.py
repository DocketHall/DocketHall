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


"""Changes to the tables of the website and communications since they were first made."""
from ...migrations import Migration

MIGRATIONS = (
    Migration("0001", "form_answer_forwarding", """
        ALTER TABLE city_form_submissions ADD COLUMN forward_status TEXT NOT NULL DEFAULT ''
            CONSTRAINT city_form_submissions_forward_status_allowed CHECK (forward_status IN ('', 'waiting', 'sent', 'not_sent'));
        CREATE INDEX city_form_subs_waiting_idx ON city_form_submissions (form_id, id) WHERE forward_status = 'waiting';
    """),
    Migration(
        "0002", "notice_response_client_key",
        "ALTER TABLE city_notice_responses ADD COLUMN client_key TEXT NOT NULL DEFAULT ''",
    ),
    Migration(
        "0003", "notice_attachment_size",
        "ALTER TABLE city_notices ADD COLUMN attachment_size_bytes BIGINT NOT NULL DEFAULT 0",
    ),
)
