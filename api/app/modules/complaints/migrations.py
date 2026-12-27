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

"""Changes to the tables of complaints and code enforcement since they were first released."""
from ...migrations import Migration
from ...rows import Conn
from ...unique_names import one_of_each

def _one_asset_tag_of_each(conn: Conn) -> None:
    """A work order finds its asset by the tag, whatever the capitals."""
    one_of_each(conn, "municipal_assets", "asset_tag")


MIGRATIONS = (
    Migration(
        "0001",
        "observed_violation_and_hearing_terms",
        # nov_observed_violation: what the city found, in the words of staff. Empty for notices issued before this.
        # nov_hearing_days: the days the notice gave to ask for a hearing. Every notice before this said 10.
        """
        ALTER TABLE complaints ADD COLUMN nov_observed_violation TEXT NOT NULL DEFAULT '';
        ALTER TABLE complaints ADD COLUMN nov_hearing_days INTEGER NOT NULL DEFAULT 10;
        ALTER TABLE complaint_settings ADD COLUMN hearing_body TEXT NOT NULL DEFAULT 'City Council';
        ALTER TABLE complaint_settings ADD COLUMN hearing_request_days INTEGER NOT NULL DEFAULT 10;
        ALTER TABLE complaint_settings ADD COLUMN hearing_instructions TEXT NOT NULL DEFAULT '';
        """,
    ),
    # The one photo a resident may send with a 311 request. Only staff see it.
    Migration(
        "0002",
        "service_request_photo",
        """
        ALTER TABLE public_works_orders ADD COLUMN photo_object_key TEXT NOT NULL DEFAULT '';
        ALTER TABLE public_works_orders ADD COLUMN photo_filename TEXT NOT NULL DEFAULT '';
        """,
    ),
    Migration("0003", "one_asset_tag_of_each", _one_asset_tag_of_each),
)
