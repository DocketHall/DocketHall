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

"""What a resident who has paid is told."""

import pytest

from tests.features.calendar.test_spot_reservations import _details, _hold, _setup
from tests.support.mail import collect, to
from tests.support.payments import make_reservation, ok, sql
from tests.support.questions import agree


@pytest.fixture()
def sent(api_client, monkeypatch):
    return collect(monkeypatch)


@pytest.mark.parametrize("paid", ["paid", "unpaid"])
@pytest.mark.parametrize("status", ["cancelled", "declined", "approved"])
def test_a_paid_reservation_that_is_called_off_speaks_of_the_refund(admin_client, sent, status, paid):
    made = make_reservation(status="pending", payment_status=paid)
    ok(agree(admin_client, "PATCH", f"/api/calendar/reservations/{made['id']}", json={"status": status}))
    (mail,) = to(sent, "pat@example.com")
    assert ("refund" in mail["body"]) == (paid == "paid" and status != "approved")


def test_a_rack_receipt_says_the_amount_and_season(admin_client, anon_client, sent):
    _, period_id, spots = _setup(admin_client, pay_later_days=7)
    order = _hold(anon_client, period_id, [spots["1"]], email="rio@example.com").json()
    ok(_details(anon_client, order))
    ok(anon_client.post(f"/api/calendar/spots/public/orders/{order['order_number']}/pay-later"))
    order_id = sql("SELECT id FROM spot_orders WHERE order_number = %s", order["order_number"])[0]
    sent.clear()
    ok(admin_client.post(f"/api/calendar/spots/orders/{order_id}/payment", json={"payment_ref": "3001"}))
    receipt = next(m for m in to(sent, "rio@example.com") if "Payment received" in m["subject"])
    season = "(1 Apr 2031 to 31 Oct 2031)"
    assert "Amount paid: $40.00" in receipt["body"] and season in receipt["body"]

    # The confirmation that follows an online payment says the same.
    from app.db import pool
    from app.modules.spots.orders import send_confirmation

    sent.clear()
    with pool.connection() as conn, conn.transaction():
        send_confirmation(order_id, conn=conn)
    from tests.support.outbox import deliver

    deliver()
    (confirmation,) = to(sent, "rio@example.com")
    assert "Amount paid: $40.00" in confirmation["body"] and season in confirmation["body"]
