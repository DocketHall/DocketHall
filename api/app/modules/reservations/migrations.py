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

"""Changes to the tables of facilities and programs since they were first released."""
from ...migrations import Migration
from ...rows import Conn
from ...unique_names import one_of_each

def _one_facility_of_each_name(conn: Conn) -> None:
    """Two facilities with one name cannot be told apart in the list."""
    one_of_each(conn, "reservable_facilities", "name")


MIGRATIONS = (
    Migration(
        "0001",
        "confirm_registrations_by_email",
        # client_key: whose limit an unfinished request counts toward (public_limits.visitor_key).
        # confirm_expires_at: when a registration is dropped unless its emailed link is opened. Empty for those made
        # before this, which keep the terms they were given.
        """
        ALTER TABLE facility_reservations ADD COLUMN client_key TEXT NOT NULL DEFAULT '';
        ALTER TABLE program_registrations ADD COLUMN client_key TEXT NOT NULL DEFAULT '';
        ALTER TABLE program_registrations ADD COLUMN confirm_expires_at TIMESTAMPTZ;
        ALTER TABLE program_registrations ADD COLUMN contact_verified BOOLEAN NOT NULL DEFAULT FALSE;
        """,
    ),
    Migration("0002", "one_facility_of_each_name", _one_facility_of_each_name),
    Migration(
        "0003",
        "remember_that_it_was_approved",
        # What a declined or cancelled reservation goes back to when it is restored: approved, or waiting for a decision.
        # It was not kept before, so those that ended already go back to waiting, where staff look at them again.
        "ALTER TABLE facility_reservations ADD COLUMN approved_before_end BOOLEAN NOT NULL DEFAULT FALSE;",
    ),
)
