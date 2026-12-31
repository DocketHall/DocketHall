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

"""The fee estimates of records requests, and the costs of work orders, that a city stored as text become whole cents."""
import pytest

from app.modules.complaints.migrations import MIGRATIONS as COMPLAINTS
from app.modules.records.migrations import MIGRATIONS as RECORDS
from tests.support.old_amounts import before, removed

FEES = next(change for change in RECORDS if change.name == "records_fees_in_cents")
COSTS = next(change for change in COMPLAINTS if change.name == "work_order_costs_in_cents")


def _changed(change, text, **needed):
    old = change.amounts[0]
    columns = [*needed, old.column]
    with before(change) as conn:
        conn.execute(
            f"INSERT INTO {old.table} ({', '.join(columns)}) VALUES ({', '.join(['%s'] * len(columns))})", (*needed.values(), text)
        )
        warned = len(change.check(conn))
        change.apply(conn)
        return conn.execute(f"SELECT {old.into[0][0]} FROM {old.table}").fetchone()[0], warned, len(removed(conn, old.table))


@pytest.mark.usefixtures("api_client")
@pytest.mark.parametrize(("text", "cents", "unreadable"), [("$12.50", 1250, 0), ("Free", 0, 0), ("", None, 0), ("about $20", None, 1)])
def test_a_fee_estimate(text, cents, unreadable):
    assert _changed(FEES, text, request_number="PRR-1", requester_name="Pat", subject="Minutes") == (cents, unreadable, unreadable)


@pytest.mark.usefixtures("api_client")
@pytest.mark.parametrize(("text", "cents", "unreadable"), [("$1,500", 150000, 0), ("", None, 0), ("two days", None, 1)])
def test_the_cost_of_a_work_order(text, cents, unreadable):
    assert _changed(COSTS, text, work_order_number="WO-1", description="Fill the hole") == (cents, unreadable, unreadable)
