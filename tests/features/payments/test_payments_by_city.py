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


"""Several cities share one server, and Stripe tells it which of them a payment is for."""

import pytest

from app.payments import schema as payments_schema
from tests.support.payments import deliver, event, ok, sql
from tests.support.platform import another_city, browser

ADD_BILL = "INSERT INTO {}.municipal_bills (id, bill_type, reference_number, payer_name, amount_due_cents) VALUES (900, 'utility', 'UTIL-900', 'Pat', 1000)"


@pytest.fixture()
def cities(api_client, monkeypatch):

    monkeypatch.setattr(payments_schema, "get_active_stripe_secrets", lambda: ("sk_test_1", "whsec_test", "usd"))
    with another_city(monkeypatch) as (slug, schema):
        for place in ("public", schema):
            sql(ADD_BILL.format(place))
        yield slug, lambda: [sql(f"SELECT payment_status FROM {place}.municipal_bills WHERE id = 900")[0] for place in ("public", schema)]


def test_a_payment_reaches_only_the_city_it_is_for(cities):
    slug, states = cities
    ok(deliver(browser(**{"X-Tenant-Slug": "default"}), event("bill", 900, 1000, tenant=slug)))
    assert states() == ["unpaid", "paid"]


def test_a_payment_for_an_unknown_city_is_refused(cities):
    _, states = cities
    assert deliver(browser(**{"X-Tenant-Slug": "default"}), event("bill", 900, 1000, tenant="nowhere")).status_code == 400
    assert states() == ["unpaid", "unpaid"]
