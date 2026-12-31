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

"""The balances and charges that a city stored as dollars become whole cents."""
import pytest

from app.modules.utilities.schema import MIGRATIONS
from tests.support.old_amounts import before
from tests.support.payments import make_account

CHANGE = next(change for change in MIGRATIONS if change.name == "utility_amounts_in_cents")


@pytest.mark.parametrize("kind", ["NUMERIC(12,2) NOT NULL DEFAULT 0", "TEXT NOT NULL DEFAULT ''"], ids=["upgrade", "restore"])
@pytest.mark.parametrize(("balance", "cents"), [(1234.5, 123450), (-12.05, -1205), (0, 0), (9999999.99, 999999999)])
def test_a_balance_keeps_its_cents_and_a_credit_stays_below_zero(admin_client, kind, balance, cents):
    """A restore of a backup from before puts these numbers in columns of text."""
    make_account(admin_client)
    with before(CHANGE, kind) as conn:
        conn.execute("UPDATE utility_accounts SET previous_balance = %s", (balance,))
        assert CHANGE.check(conn) == []
        CHANGE.apply(conn)
        assert conn.execute("SELECT previous_balance_cents FROM utility_accounts").fetchone()[0] == cents


def test_the_charges_in_the_settings_keep_their_cents(admin_client):
    with before(CHANGE, "NUMERIC(12,2) NOT NULL DEFAULT 0") as conn:
        conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT DO NOTHING")
        conn.execute("UPDATE utility_billing_settings SET late_fee_flat = 2.35, tax_cert_min_balance = 50, water_min_charge = 14.62, sewer_min_charge = 36")
        CHANGE.apply(conn)
        assert tuple(conn.execute(
            "SELECT late_fee_flat_cents, tax_cert_min_balance_cents, tax_cert_admin_fee_cents, water_min_charge_cents, sewer_min_charge_cents "
            "FROM utility_billing_settings"
        ).fetchone()) == (235, 5000, 0, 1462, 3600)
