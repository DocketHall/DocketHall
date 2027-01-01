"""What a facility and a place in a program cost, and how the times of a rental are written."""
from datetime import date

import pytest

from app.modules.reservations import booking_fees
from app.refusals import Refusal
from app.values.civic_time import clock_in_words
from tests.support.payments import ok, sql

URL = "/api/calendar"


def _hall(daily="", hourly="", deposit="", rounding="exact"):
    typed = {"daily_fee": daily, "hourly_fee": hourly, "deposit_amount": deposit}
    return booking_fees.require_prices(typed, booking_fees.FACILITY_PRICES) | {"hour_rounding": rounding}


@pytest.mark.parametrize(("hall", "mode", "minutes", "cents"), [
    (("$75.00", "$25.00", "$100.00"), "full_day", 0, 17500),
    (("$75.00", "$25.00", "$100.00"), "hourly", 120, 15000),
    (("$75.00", "$25.00", "$100.00"), "hourly", 180, 17500),
    (("$75.00", "$25.00", "$100.00"), "hourly", 240, 17500),  # not more than the day
    (("$200 per day", "$50"), "hourly", 300, 20000),
    (("$200/day", "$50"), "full_day", 0, 20000),
    (("$200", "$10.01"), "hourly", 30, 501),
    (("$200", "$10.00"), "hourly", 50, 833),
    (("", "1,000", "50"), "hourly", 60, 105000),
    (("Free", "$20", "Free"), "full_day", 0, 0),
    (("$90", "Free", "$25"), "hourly", 60, 2500),
    (("", "$150 + 100 per hour"), "hourly", 180, 45000),
    (("", "$150 + 100 per hour"), "hourly", 150, 40000),
    (("", "$150 + 100 per hour", "", "up"), "hourly", 150, 45000),
    (("", "$150 + 100 per hour", "", "up"), "hourly", 180, 45000),
])
def test_what_a_rental_costs(hall, mode, minutes, cents):
    assert booking_fees.rental_price(_hall(*hall), mode, minutes).total_cents == cents


@pytest.mark.parametrize(("hall", "minutes", "how"), [
    (("$75", "$25"), 80, "$25.00 per hour for 1 hour 20 minutes"),
    (("$75", "$25"), 45, "$25.00 per hour for 45 minutes"),
    (("", "$25", "", "up"), 61, "$25.00 per hour for 1 hour 1 minute, charged as 2 hours"),
    (("", "$25", "", "up"), 120, "$25.00 per hour for 2 hours"),
    (("$75", "$25"), 240, "the full-day price, which is less than these hours at the hourly rate"),
    (("$75", "$25"), 180, "$25.00 per hour for 3 hours"),  # the same as the day, not less
    (("$75", "Free"), 60, ""),
])
def test_how_the_price_of_some_hours_was_worked_out(hall, minutes, how):
    assert booking_fees.rental_price(_hall(*hall), "hourly", minutes).how == how


def test_staff_are_shown_what_a_formula_comes_to():
    assert booking_fees.hourly_examples(_hall("", "$150 + $100 per hour")) == "1 hour: $250.00, 2 hours 30 minutes: $400.00, 8 hours: $950.00"
    assert booking_fees.hourly_examples(_hall("$50")) == ""


@pytest.mark.parametrize(("typed", "stored"), [
    ("25", "$25.00 per hour"), ("$25/hr", "$25.00 per hour"), ("$150 + 100 per hour", "$150.00 + $100.00 per hour"), (" ", ""), ("free", "$0.00")])
def test_an_hourly_price_says_that_it_is_for_an_hour(typed, stored):
    assert _hall(hourly=typed)["hourly_fee"] == stored


def test_a_price_that_names_no_hour_is_refused():
    with pytest.raises(Refusal) as refused:
        _hall(hourly="$10 + $5")
    assert refused.value.detail[0]["loc"] == ["body", "hourly_fee"]
    assert "per hour" in refused.value.detail[0]["msg"]


@pytest.mark.parametrize(("typed", "says"), [
    ("max($20 - $10 per hour, $10 × (hours - 3))", "less than nothing for 2 hours 1 minute"),
    ("max($20 - $20 per hour, $10 × (hours - 23.99))", "less than nothing"),
])
def test_a_price_that_fails_for_some_length_of_time_is_refused(typed, says):
    with pytest.raises(Refusal) as refused:
        _hall(hourly=typed)
    assert says in refused.value.detail[0]["msg"]


@pytest.mark.parametrize(("fee", "end", "cents", "how"), [
    ("$25", None, 2500, ""),
    ("$12 per week", None, 1200, "$12.00 per week for 1 week"),
    ("$12 per week", date(2031, 6, 7), 1200, "$12.00 per week for 1 week"),
    ("$12 per week", date(2031, 6, 8), 2400, "$12.00 per week for 2 weeks"),
    ("$20 + $5 per day", date(2031, 6, 5), 4500, "$20.00 + $5.00 per day for 5 days"),
    ("Free", date(2031, 6, 5), 0, ""),
])
def test_what_a_place_in_a_program_costs(fee, end, cents, how):
    stored = booking_fees.require_prices({"fee_amount": fee}, booking_fees.PROGRAM_PRICES)
    price = booking_fees.program_price(stored | {"start_date": date(2031, 6, 1), "end_date": end})
    assert (price.fee_cents, price.deposit_cents, price.how) == (cents, 0, how)


def test_a_program_too_long_for_its_price_is_refused(admin_client):
    program = {"title": "Swim", "start_date": "2099-06-01", "fee_amount": "$50,000 per day"}
    res = admin_client.post(f"{URL}/programs", json={**program, "end_date": "2101-06-30"})
    assert res.status_code == 400 and res.json()["detail"][0]["loc"] == ["body", "fee_amount"]
    made = ok(admin_client.post(f"{URL}/programs", json=program), 201)
    res = admin_client.patch(f"{URL}/programs/{made['id']}", json={"end_date": "2101-06-30"})
    assert res.status_code == 400 and res.json()["detail"][0]["loc"] == ["body", "fee_amount"]


def test_a_program_tells_its_price_and_the_note_beside_it(admin_client, anon_client):
    ok(admin_client.post(f"{URL}/programs", json={
        "title": "Swim", "start_date": "2099-06-01", "end_date": "2099-06-14", "fee_amount": "12 per week", "fee_note": " Bring a towel "}), 201)
    [shown] = ok(anon_client.get(f"{URL}/programs/public"))
    assert (shown["fee_text"], shown["fee_how"], shown["fee_note"]) == ("$24.00", "$12.00 per week for 2 weeks", "Bring a towel")
    assert "fee_amount" not in shown


def test_the_form_asks_what_the_request_would_cost(admin_client, anon_client):
    hall = ok(admin_client.post(f"{URL}/facilities", json={
        "name": "Hall", "daily_fee": "$600", "hourly_fee": "$150 + $100 per hour", "hour_rounding": "up", "deposit_amount": "50"}), 201)["id"]
    ask = lambda **query: anon_client.get(f"{URL}/facilities/public/{hall}/price", params=query)  # noqa: E731
    hours = {"rental_mode": "hourly", "start_time": "10:00", "end_time": "12:30"}
    assert ok(ask()) == {"total_cents": 65000, "total_text": "$650.00", "detail": "includes the $50.00 deposit"}
    quoted = ok(ask(**hours))
    assert quoted == {
        "total_cents": 50000, "total_text": "$500.00",
        "detail": "$150.00 + $100.00 per hour for 2 hours 30 minutes, charged as 3 hours; includes the $50.00 deposit"}
    booked = ok(anon_client.post(f"{URL}/reservations/public", json={
        "facility_id": hall, "event_date": _next_month(), "requester_name": "Pat", "requester_phone": "555-0100", **hours,
    }), 201)
    assert booked["total_cents"] == quoted["total_cents"]
    assert ask(**{**hours, "end_time": "09:00"}).status_code == 400
    assert ask(**{**hours, "end_time": "10:29"}).status_code == 400
    assert ask(**{**hours, "end_time": "10:30"}).status_code == 200
    assert ask(rental_mode="hourly").status_code == 400
    assert ask(rental_mode="weekly").status_code == 422
    sql("UPDATE reservable_facilities SET hourly_fee = ''")
    assert ask(**hours).status_code == 400
    sql("UPDATE reservable_facilities SET is_active = FALSE")
    assert ask().status_code == 400


def _next_month():
    from tests.support.days import day

    return day()


def test_a_new_price_leaves_the_fee_of_a_booking_alone(admin_client, anon_client):
    hall = ok(admin_client.post(f"{URL}/facilities", json={"name": "Hall", "daily_fee": "$80"}), 201)["id"]
    booked = ok(anon_client.post(f"{URL}/reservations/public", json={
        "facility_id": hall, "event_date": _next_month(), "requester_name": "Pat", "requester_phone": "555-0100"}), 201)
    ok(admin_client.patch(f"{URL}/facilities/{hall}", json={"daily_fee": "$900"}))
    assert sql("SELECT fee_cents FROM facility_reservations WHERE id = %s", booked["id"]) == (8000,)


def test_times_are_written_as_people_read_them():
    assert [clock_in_words(t) for t in ("00:00", "12:30", "18:00", "soon")] == ["12:00 AM", "12:30 PM", "6:00 PM", "soon"]


def test_each_place_is_paid_for_by_its_own_fee(admin_client, anon_client):
    from app.db import pool
    from app.modules.reservations.program_queries import registration_to_pay
    from tests.support.payments import make_registration

    places = [make_registration(admin_client, anon_client, fee=fee) for fee in ("$50", "$60")]
    with pool.connection() as conn:
        found = [registration_to_pay(conn, place["id"]) for place in places]
    assert [(row["id"], row["cents"]) for row in found] == [(places[0]["id"], 5000), (places[1]["id"], 6000)]
