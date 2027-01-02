"""Bookings: releasing, cancelling and deleting ask first, and so does marking a fee paid or waived."""

from datetime import date, timedelta

import pytest

from tests.features.calendar.test_program_registration import URL as PROGRAMS, join, program
from tests.features.calendar.test_spot_reservations import _counter_sale, _setup
from tests.support.outbox import mail_settings
from tests.support.payments import ok, sql
from tests.support.questions import agree, question as asked

SPOTS = "/api/calendar/spots"


@pytest.fixture()
def reservation(admin_client, anon_client):
    facility = ok(admin_client.post("/api/calendar/facilities", json={"name": "Hall", "daily_fee": "$100.00", "is_active": True}), 201)
    made = ok(anon_client.post("/api/calendar/reservations/public", json={
        "facility_id": facility["id"], "event_date": (date.today() + timedelta(days=20)).isoformat(),
        "requester_name": "Pat Renter", "requester_email": "renter@example.com"}), 201)
    return f"/api/calendar/reservations/{made['id']}"


def test_a_reservation_fee_is_settled_only_after_the_question(admin_client, reservation):
    mail_settings()
    number = ok(admin_client.patch(reservation, json={"payment_status": "unpaid"}))["reservation_number"]  # no change, no question
    question = asked(admin_client.patch(reservation, json={"payment_status": "paid"}))
    assert question["title"] == f"Mark reservation {number} as paid?"
    assert question["because"] == ["A payment of $100.00 is recorded.", "renter@example.com is emailed a receipt."]
    assert ok(agree(admin_client, "PATCH", reservation, json={"payment_status": "paid"}))["told"] == "renter@example.com was emailed."
    assert ok(admin_client.patch(reservation, json={"payment_status": "unpaid"}))["told"] == ""
    question = asked(admin_client.patch(reservation, json={"payment_status": "waived"}))
    assert (question["title"], question["because"]) == (f"Waive reservation {number}?", ["$100.00 will no longer be owed."])
    assert ok(admin_client.patch(reservation, json={"staff_notes": "x"}))["payment_status"] == "unpaid"
    ok(agree(admin_client, "PATCH", reservation, json={"payment_status": "waived"}))
    assert ok(admin_client.patch(reservation, json={"payment_status": "waived"}))["payment_status"] == "waived"


def test_a_program_fee_is_settled_the_same_way(admin_client, anon_client):
    number = program(admin_client)
    place = ok(join(anon_client, number), 201)["registration_number"]
    url = f"{PROGRAMS}/registrations/{sql('SELECT id FROM program_registrations')[0]}"
    question = asked(admin_client.patch(url, json={"payment_status": "paid"}))
    assert (question["title"], question["because"]) == (
        f"Mark program registration {place} as paid?", ["A payment of $25.00 is recorded.", "No email address was given or confirmed, so tell them yourself."])
    assert asked(admin_client.patch(url, json={"payment_status": "waived"}))["title"] == f"Waive program registration {place}?"
    told = ok(agree(admin_client, "PATCH", url, json={"payment_status": "paid"}))["told"]
    assert told == "No email address was given or confirmed, so tell them yourself."
    assert ok(admin_client.patch(url, json={"payment_status": "paid"}))["payment_status"] == "paid"


@pytest.mark.parametrize(("body", "because", "button"), [
    ({}, "No money is returned.", "Cancel without a refund"),
    ({"refund": True, "refund_ref": "2001"}, "A refund of $40.00 is recorded. Return the money yourself.", "Cancel and refund"),
])
def test_cancelling_a_spot_says_what_becomes_of_the_money(admin_client, body, because, button):
    _, period, spots = _setup(admin_client)
    booking = _counter_sale(admin_client, period, spots["4"]).json()["bookings"][0]
    url = f"{SPOTS}/bookings/{booking['id']}/cancel"
    question = asked(admin_client.post(url, json=body))
    assert question["title"].endswith("4 for Walk In?")
    assert because in question["because"] and "This cannot be undone." in question["because"]
    assert question["button"] == button
    assert sql("SELECT status FROM spot_bookings WHERE id = %s", booking["id"]) == ("confirmed",)


def test_only_a_paid_spot_is_refunded(admin_client):
    _, period, spots = _setup(admin_client)
    booking = _counter_sale(admin_client, period, spots["4"]).json()["bookings"][0]
    sql("UPDATE spot_orders SET payment_status = 'unpaid'")
    res = admin_client.post(f"{SPOTS}/bookings/{booking['id']}/cancel", json={"refund": True, "refund_ref": "2001"})
    assert (res.status_code, res.json()["detail"]) == (409, "There is no payment to refund")


def test_releasing_unpaid_spots_asks_with_the_number(admin_client):
    _, period, spots = _setup(admin_client)
    release_all = f"{SPOTS}/periods/{period}/release-unpaid"
    assert ok(admin_client.post(release_all)) == {"released": 0}  # nobody waits, so nothing to ask
    order = _counter_sale(admin_client, period, spots["4"]).json()
    sql("UPDATE spot_orders SET status = 'awaiting_payment', payment_status = 'unpaid'")
    assert asked(admin_client.post(release_all))["title"].startswith("Release 1 reservation awaiting payment for ")
    release = f"{SPOTS}/orders/{order['id']}/release"
    assert asked(admin_client.post(release))["title"] == "Put the spots of Walk In back on sale?"
    assert sql("SELECT status FROM spot_orders") == ("awaiting_payment",)
    ok(agree(admin_client, "POST", release))
    assert sql("SELECT status FROM spot_orders") == ("cancelled",)


def test_deleting_a_map_a_group_and_a_period_asks(admin_client):
    map_id, period, _ = _setup(admin_client)
    group, = sql("SELECT id FROM spot_groups WHERE map_id = %s LIMIT 1", map_id)
    for url in (f"{SPOTS}/groups/{group}", f"{SPOTS}/maps/{map_id}", f"{SPOTS}/periods/{period}"):
        assert "This cannot be undone." in asked(admin_client.delete(url))["because"]
    assert sql("SELECT (SELECT count(*) FROM spot_maps WHERE id = %s), (SELECT count(*) FROM spot_groups WHERE id = %s), "
               "(SELECT count(*) FROM spot_periods WHERE id = %s)", map_id, group, period) == (1, 1, 1)
