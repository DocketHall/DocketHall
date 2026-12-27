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

"""Changes to the tables of Pick-a-Spot since they were first released."""
from ...migrations import Migration
from ...rows import Conn
from ...unique_names import one_of_each

def _one_map_and_spot_of_each_name(conn: Conn) -> None:
    """Two spots with one number would both be sold."""
    one_of_each(conn, "spot_maps", "name")
    one_of_each(conn, "spots", "label", within="map_id")


MIGRATIONS = (
    Migration(
        "0001",
        "confirm_pay_later_by_email",
        # client_key: whose limit an order's spots count toward (public_limits.visitor_key). Emptied when they no longer do.
        """
        ALTER TABLE spot_orders ADD COLUMN client_key TEXT NOT NULL DEFAULT '';
        ALTER TABLE spot_orders ADD COLUMN confirm_token_hash TEXT NOT NULL DEFAULT '';
        CREATE INDEX spot_orders_client_idx ON spot_orders (client_key) WHERE client_key <> '';
        CREATE INDEX spot_orders_token_idx ON spot_orders (confirm_token_hash) WHERE confirm_token_hash <> '';
        """,
    ),
    Migration(
        "0002",
        "sales_close_time",
        # When residents can no longer start a reservation. NULL means they can until the period ends.
        """
        ALTER TABLE spot_periods ADD COLUMN sales_close_at TIMESTAMPTZ;
        ALTER TABLE spot_periods ADD CONSTRAINT spot_periods_sales_close_at_after_open CHECK (sales_close_at > sales_open_at);
        """,
    ),
    Migration(
        "0003",
        "residents_only",
        # household_key: the verified address (residency.py) a residents-only order was made for. The limit counts by it.
        # household_limit: 0 is no limit.
        """
        ALTER TABLE spot_periods ADD COLUMN residents_only BOOLEAN NOT NULL DEFAULT FALSE;
        ALTER TABLE spot_periods ADD COLUMN household_limit INTEGER NOT NULL DEFAULT 0
            CONSTRAINT spot_periods_household_limit_not_negative CHECK (household_limit >= 0);
        ALTER TABLE spot_orders ADD COLUMN household_key TEXT NOT NULL DEFAULT '';
        CREATE INDEX spot_orders_household_idx ON spot_orders (period_id, household_key) WHERE household_key <> '';
        """,
    ),
    Migration("0004", "one_map_and_spot_of_each_name", _one_map_and_spot_of_each_name),
)
