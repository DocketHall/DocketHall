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

"""Rental, program and spot money is in the reconciliation report."""

import csv
import io

from tests.support.payments import make_reservation, ok, sql
from tests.support.questions import agree

REPORT = "/api/payments/reconciliation"


def lines(admin, **query):
    text = admin.get(f"{REPORT}.csv", params=query).content.decode("utf-8-sig")
    return {row["Reference #"]: row for row in csv.DictReader(io.StringIO(text))}


def test_rental_and_program_fees_are_counted(admin_client):
    paid = make_reservation(status="approved")
    ok(agree(admin_client, "PATCH", f"/api/calendar/reservations/{paid['id']}", json={"payment_status": "paid"}))
    owed = make_reservation(status="approved")
    waived = make_reservation(status="approved")
    ok(agree(admin_client, "PATCH", f"/api/calendar/reservations/{waived['id']}", json={"payment_status": "waived"}))
    asked, dropped = make_reservation(status="pending"), make_reservation(status="cancelled")
    program = ok(admin_client.post("/api/calendar/programs", json={
        "title": "Swim", "start_date": "2099-06-01", "fee_amount": "$25.00"}), 201)["id"]
    child = ok(admin_client.post(f"/api/calendar/programs/{program}/register", json={
        "participant_name": "Sam", "contact_phone": "555-0100"}), 201)

    found = lines(admin_client, bill_type="reservation")

    assert set(found) == {paid["number"], owed["number"], waived["number"], child["registration_number"]}
    assert asked["number"] not in found and dropped["number"] not in found
    assert (found[paid["number"]]["Total Billed"], found[paid["number"]]["Collected"]) == ("$80.00", "$80.00")
    assert (found[owed["number"]]["Total Billed"], found[owed["number"]]["Collected"]) == ("$80.00", "$0.00")
    assert (found[waived["number"]]["Total Billed"], found[waived["number"]]["Outstanding"]) == ("$80.00", "$0.00")
    assert found[child["registration_number"]]["Description"] == "Swim"
    assert found[paid["number"]]["Paid At"] and not found[owed["number"]]["Paid At"]
    assert set(lines(admin_client, bill_type="reservation", payment_status="paid")) == {paid["number"]}
    assert lines(admin_client, bill_type="reservation", date_to="2000-01-01") == {}
    assert len(lines(admin_client, bill_type="reservation", date_from="2000-01-01")) == 4
    [total] = ok(admin_client.get(REPORT, params={"bill_type": "reservation"}))["summary"]
    assert (total["billed"], total["collected"], total["outstanding"]) == ("$265.00", "$80.00", "$105.00")
    # A card payment is shown as one, and counts on the day it was made.
    sql("INSERT INTO stripe_processed_sessions (session_id, item_type, item_id) "
        "SELECT 'cs_hall', 'reservation', id FROM facility_reservations WHERE reservation_number = %s", paid["number"])
    sql("UPDATE stripe_processed_sessions SET processed_at = '1999-06-01T12:00:00Z' WHERE session_id = 'cs_hall'")
    [card] = lines(admin_client, bill_type="reservation", date_to="2000-01-01").values()
    assert (card["Reference #"], card["Payment Method"], card["Payment Ref"]) == (paid["number"], "Online card payment", "cs_hall")


def test_spot_sales_are_counted_less_what_was_refunded(admin_client):
    ptype = ok(admin_client.post("/api/permits/admin/types", json={
        "name": "Slip", "kind": "annual_license", "expiration_rule": "calendar_year"}), 201)
    harbor = ok(admin_client.post("/api/calendar/spots/maps", json={"name": "Harbor", "permit_type_id": ptype["id"]}), 201)["id"]
    spots = ok(admin_client.post(f"/api/calendar/spots/maps/{harbor}/groups", json={"rows": 1, "cols": 2}), 201)
    ids = [s["id"] for s in spots["groups"][0]["spots"]]
    period = ok(admin_client.post("/api/calendar/spots/periods", json={
        "name": "Summer", "sales_open_at": "2020-03-01T08:00", "starts_at": "2031-04-01T00:00", "ends_at": "2031-10-31T23:59",
        "price_cents": 4000, "map_ids": [harbor]}), 201)["id"]
    sold = ok(admin_client.post("/api/calendar/spots/orders", json={
        "period_id": period, "spot_ids": ids, "name": "Walk In", "payment_method": "check", "payment_ref": "7",
        "application_received": True}), 201)
    line = lines(admin_client, bill_type="spot")[sold["order_number"]]
    assert (line["Total Billed"], line["Collected"], line["Payment Ref"]) == ("$80.00", "$80.00", "7")
    ok(agree(admin_client, "POST", f"/api/calendar/spots/bookings/{sold['bookings'][0]['id']}/cancel", json={"refund": True, "refund_ref": "8"}))
    line = lines(admin_client, bill_type="spot")[sold["order_number"]]
    assert (line["Total Billed"], line["Collected"], line["Outstanding"]) == ("$80.00", "$40.00", "$0.00")
    assert line["Payment Status"] == "Partly refunded"
    # Each spot came with a permit, which is not a second sale.
    assert sql("SELECT count(*) FROM permits WHERE payment_status IN ('paid', 'refunded')") == (2,)
    assert lines(admin_client, bill_type="permit") == {}
    [total] = ok(admin_client.get(REPORT))["summary"]
    assert (total["count"], total["billed"], total["collected"], total["outstanding"]) == (1, "$80.00", "$40.00", "$0.00")
    assert lines(admin_client, bill_type="spot", payment_status="paid") == {}
    assert lines(admin_client, bill_type="spot", date_to="2000-01-01") == {}
    assert sold["order_number"] in lines(admin_client, bill_type="spot", date_from="2000-01-01")
    assert sql("SELECT count(*) FROM spot_orders") == (1,)


def test_an_unpaid_spot_order_is_outstanding_and_a_refunded_one_is_not():
    from app.modules.spots.reconciliation import _line

    order = {"order_number": "SP-1", "buyer_name": "", "buyer_address": "", "season": "Summer", "payment_method": "",
             "payment_ref": "", "paid_at": None, "total_cents": 4000}
    unpaid = _line({**order, "payment_status": "unpaid", "refunded_cents": 0})
    refunded = _line({**order, "payment_status": "refunded", "refunded_cents": 4000})
    assert (unpaid.billed_cents, unpaid.collected_cents, unpaid.outstanding_cents) == (4000, 0, 4000)
    assert (refunded.billed_cents, refunded.collected_cents, refunded.outstanding_cents) == (4000, 0, 0)


def test_only_the_asked_kinds_of_card_payment_are_read(admin_client):
    from app.db import pool
    from app.payments.bill_queries import card_payments

    sql("INSERT INTO stripe_processed_sessions (session_id, item_type, item_id) "
        "VALUES ('cs_room', 'reservation', 1), ('cs_bill', 'bill', 2)")
    with pool.connection() as conn:
        assert [p["session_id"] for p in card_payments(conn, ("reservation",))] == ["cs_room"]
