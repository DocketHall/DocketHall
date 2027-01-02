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


"""Reserving a facility: what is refused, what it costs, who is told, and what staff do with a request."""

import json
from datetime import date, datetime, timedelta

import pytest

from app.values.dates import in_words
from app.values.field_errors import CONTACT_NEEDED
from tests.support.assistant import done
from tests.support.days import day
from tests.support.outbox import mail_settings, waiting_mail
from tests.support.payments import make_reservation, ok, sql
from tests.support.permits import sign_up
from tests.support.platform import while_changing
from tests.support.questions import agree, question
from tests.support.website import from_address, limit_visitors

URL = "/api/calendar"
PUBLIC = f"{URL}/reservations/public"


def said(days=30):
    """The day as an email or page words it."""
    when = date.fromisoformat(day(days))
    return f"{when.day} {when:%b} {when.year}"


@pytest.fixture()
def hall(admin_client):
    return ok(admin_client.post(f"{URL}/facilities", json={
        "name": "Hall", "daily_fee": "$100.00", "hourly_fee": "$25.00", "deposit_amount": "$50.00"}), 201)["id"]


def ask(client, hall, **fields):
    return client.post(PUBLIC, json={
        "facility_id": hall, "event_date": day(), "requester_name": "Pat", "requester_phone": "555-0100", **fields})


def refusal(res):
    detail = res.json()["detail"]
    return res.status_code, detail[0]["msg"] if isinstance(detail, list) else detail


def change(admin, made, **fields):
    """The answer to a change, with every question answered. What is asked is tested on its own."""
    return agree(admin, "PATCH", f"{URL}/reservations/{made['id']}", reason="The renter was here first", json=fields)


@pytest.fixture()
def mail():
    """Turns outgoing mail on, with the office told of requests. Returns the (address, subject, body) of what waits to be sent."""
    mail_settings()
    sql("INSERT INTO core_integrations (provider, enabled, config) VALUES ('email_routing', TRUE, %s::jsonb)",
        json.dumps({"calendar_reservation_requested": {"extra_emails": "office@example.com"}}))
    return waiting_mail


# ------------------------------------------------------------------ asking


@pytest.mark.parametrize(("fields", "message"), [
    ({"requester_phone": " "}, CONTACT_NEEDED),
    ({"event_date": "soon"}, "Reservation date must be YYYY-MM-DD"),
    ({"rental_mode": "hourly", "start_time": "10:00"}, "Start time and end time are required for hourly rentals"),
    ({"rental_mode": "hourly", "start_time": "ten", "end_time": "12:00"}, "Start time must be HH:MM"),
    ({"rental_mode": "hourly", "start_time": "10:00", "end_time": "25:00"}, "End time must be a valid 24-hour time"),
    ({"rental_mode": "hourly", "start_time": "12:00", "end_time": "12:00"}, "End time must be after start time"),
    ({"facility_id": 999999}, "Selected facility is not available for reservation"),
])
def test_what_is_refused(anon_client, hall, fields, message):
    assert refusal(ask(anon_client, hall, **fields)) == (400, message)
    assert sql("SELECT count(*) FROM facility_reservations") == (0,)


@pytest.mark.parametrize(("ahead", "message"), [
    (-1, "Reservation date cannot be in the past"),
    (366, "Reservations cannot be requested more than 365 days in advance"),
])
def test_a_day_that_is_past_or_too_far_off_is_refused(anon_client, hall, ahead, message):
    assert refusal(ask(anon_client, hall, event_date=day(ahead))) == (400, message)


def test_the_fields_that_are_wrong_are_named(anon_client, hall):
    res = ask(anon_client, hall, rental_mode="hourly", start_time="10:00")
    assert [d["loc"] for d in res.json()["detail"]] == [["body", "end_time"]]


def test_a_facility_must_be_open_and_rent_by_the_hour(admin_client, anon_client, hall):
    ok(admin_client.patch(f"{URL}/facilities/{hall}", json={"hourly_fee": ""}))
    hourly = {"rental_mode": "hourly", "start_time": "10:00", "end_time": "12:00"}
    assert refusal(ask(anon_client, hall, **hourly)) == (400, "Hall only supports full-day rentals")
    ok(admin_client.patch(f"{URL}/facilities/{hall}", json={"is_active": False}))
    assert refusal(ask(anon_client, hall)) == (400, "Selected facility is not available for reservation")


def test_what_it_costs(anon_client, hall):
    whole = ok(ask(anon_client, hall, start_time="10:00", end_time="11:00"), 201)
    assert (whole["fee_text"], whole["start_time"], whole["end_time"]) == ("$100.00 + $50.00 deposit", "", "")
    hourly = ok(ask(anon_client, hall, rental_mode="hourly", start_time="9:00", end_time="11:30"), 201)
    assert (hourly["fee_text"], hourly["start_time"], hourly["end_time"]) == ("$62.50 + $50.00 deposit", "09:00", "11:30")
    assert hourly["total_cents"] == 11250
    assert sql("SELECT fee_cents, deposit_cents, fee_note FROM facility_reservations WHERE id = %s", hourly["id"]) == (
        6250, 5000, "$25.00 per hour for 2 hours 30 minutes")


def test_hours_may_touch_but_not_overlap(admin_client, anon_client, hall):
    hours = lambda start, end: {"rental_mode": "hourly", "start_time": start, "end_time": end}  # noqa: E731
    ok(ask(admin_client, hall, **hours("10:00", "12:00")), 201)
    ok(ask(anon_client, hall, **hours("12:00", "13:00")), 201)
    assert refusal(ask(anon_client, hall, **hours("11:00", "13:00"))) == (
        409, f"Hall is already reserved from 10:00 AM to 12:00 PM on {in_words(day())}")
    assert refusal(ask(anon_client, hall)) == (409, f"Hall already has a conflicting reservation on {in_words(day())}")


def test_only_so_many_requests_from_strangers_may_wait(admin_client, anon_client, api_app, hall):
    for n in range(3):
        ok(ask(admin_client, hall, event_date=day(n + 1)), 201)
    assert refusal(ask(anon_client, hall)) == (429, "You already have the maximum number of pending reservation requests")
    sql("INSERT INTO facility_reservations (facility_id, reservation_number, event_date, requester_name, status) "
        "SELECT %s, 'RES-' || n, CURRENT_DATE + n, 'Kim', 'pending' FROM generate_series(100, 121) n", hall)  # 25 with the three above
    assert refusal(ask(anon_client, hall, requester_phone="555-0199")) == (
        429, "Too many pending reservation requests for this facility; sign in with a confirmed email address, or try again later")
    resident = sign_up(api_app)
    ok(ask(resident, hall, requester_email=resident.user["email"], requester_phone=""), 201)


def test_unproven_requests_do_not_use_up_somebody_elses_phone_number(admin_client, anon_client, hall):
    for n in range(4):
        ok(ask(anon_client, hall, event_date=day(n + 1)), 201)
    assert ok(ask(admin_client, hall), 201)["status"] == "pending"


def test_plus_addresses_are_one_requester(admin_client, hall):
    for n, email in enumerate(("pat@example.com", "pat+1@example.com", "PAT+two@example.com")):
        ok(ask(admin_client, hall, event_date=day(n + 1), requester_email=email), 201)
    assert ask(admin_client, hall, requester_email="pat+3@example.com").status_code == 429
    made = ok(ask(admin_client, hall, requester_email="sam+3@example.com"), 201)
    assert sql("SELECT requester_email FROM facility_reservations WHERE id = %s", made["id"]) == ("sam+3@example.com",)


def test_one_internet_address_has_only_so_many_requests_waiting(admin_client, anon_client, hall, mail, monkeypatch):
    from app.limits import rate_limit

    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    made = []
    for n in range(10):
        rate_limit.rate_limiter.reset()
        made.append(ok(ask(anon_client, hall, event_date=day(n + 1), requester_email=f"pat{n}@example.com"), 201))
    rate_limit.rate_limiter.reset()
    status, detail = refusal(ask(anon_client, hall, requester_email="late@example.com"))
    assert (status, "your internet connection" in detail) == (429, True)
    ok(ask(admin_client, hall), 201)
    ok(change(admin_client, made[0], status="declined"))
    ok(ask(anon_client, hall, event_date=day(40), requester_email="late@example.com"), 201)
    rate_limit.rate_limiter.reset()


def test_one_internet_address_has_only_so_many_requests_waiting_for_all_facilities(admin_client, anon_client, mail, monkeypatch):
    from app.modules.reservations import reservation_rules

    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    monkeypatch.setattr(reservation_rules, "MAX_PENDING_PER_CLIENT_ANYWHERE", 2)
    limit_visitors(monkeypatch)
    halls = [add_hall(admin_client, name) for name in ("North", "South", "East")]
    from_address(monkeypatch, "198.51.100.7")
    asked = [ask(anon_client, place, requester_email=f"pat{place}@example.com").status_code for place in halls]
    assert asked == [201, 201, 429]
    from_address(monkeypatch, "198.51.100.8")
    ok(ask(anon_client, halls[2], requester_email="sam@example.com"), 201)


# ------------------------------------------------------------------ mail


def test_the_mail_about_a_request_that_must_be_confirmed(anon_client, hall, mail, monkeypatch):
    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    made = ok(ask(anon_client, hall, requester_email="pat@example.com"), 201)
    ((to, subject, body),) = mail()
    number = made["reservation_number"]
    assert (to, subject) == ("pat@example.com", f"[DocketHall] Confirm Your Reservation Request: {number}")
    assert body.startswith(f"Someone used this address to ask to reserve Hall on {said()} (Full Day / 24hrs) (Fee: $100.00 + $50.00 deposit).\n\n")
    link = body.split("press Confirm: ")[1].split()[0]
    assert link.startswith("https://city.example/api/calendar/reservations/public/confirm?token=")

    path = link.removeprefix("https://city.example")
    page = anon_client.get(path)
    assert f"Send your request to reserve Hall on {said()} (Full Day / 24hrs)" in page.text
    done = anon_client.post(path)
    assert f"Your reservation number is {number}." in done.text
    _, (office, told, detail), (requester, received, _) = mail()
    assert (office, told) == ("office@example.com", f"[DocketHall] New Facility Reservation Request {number}: Hall")
    assert "have not been verified" not in detail
    assert (requester, received) == ("pat@example.com", f"[DocketHall] Reservation Request Received: {number}")
    again = anon_client.post(path)
    assert again.status_code == 404 and "Confirmation Link Invalid" in again.text


def test_a_request_is_not_confirmed_once_the_facility_closes(admin_client, anon_client, hall, mail, monkeypatch):
    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    ok(ask(anon_client, hall, requester_email="pat@example.com"), 201)
    path = mail()[0][2].split("https://city.example")[1].split()[0]
    ok(admin_client.patch(f"{URL}/facilities/{hall}", json={"is_active": False}))
    res = anon_client.post(path)
    assert res.status_code == 409
    assert "Request Not Sent" in res.text and "Hall is no longer available on that date." in res.text


def test_a_request_entered_through_the_assistant_is_announced_like_any_other(hall, mail):
    """It used to be saved without telling the office or the person."""
    made = done("create_facility_reservation", facility_name="Hall", event_date=day(), requester_name="Pat", requester_email="pat@example.com")
    assert {(to, subject) for to, subject, _ in mail()} == {
        ("office@example.com", f"[DocketHall] New Facility Reservation Request {made['reservation_number']}: Hall"),
        ("pat@example.com", f"[DocketHall] Reservation Request Received: {made['reservation_number']}"),
    }
    assert sql("SELECT contact_verified FROM facility_reservations") == (True,)


def test_the_office_is_told_when_nobody_checked_the_contact(anon_client, hall, mail):
    hours = {"rental_mode": "hourly", "start_time": "10:00", "end_time": "12:00"}
    made = ok(ask(anon_client, hall, **hours), 201)
    ((to, _, body),) = mail()
    assert to == "office@example.com"
    assert body.startswith(f"Pat requested to reserve Hall on {said()} (10:00 AM–12:00 PM) (Fee: {made['fee_text']}).")
    assert "contact details have not been verified, so this request does not hold the date" in body


def test_the_requester_is_told_of_a_new_status_once(admin_client, mail):
    made = make_reservation(status="pending")
    ok(change(admin_client, made, status="approved", staff_notes="Broke a window", message_to_renter=" Bring the key back "))
    ok(change(admin_client, made, status="approved"))
    ok(change(admin_client, made, payment_status="waived"))
    ((to, subject, body),) = mail()
    assert (to, subject) == ("pat@example.com", f"[DocketHall] Reservation {made['number']} Approved")
    assert f"Your reservation ({made['number']}) for Hall on {said(0)} (Full Day / 24hrs) is approved." in body
    assert "Fee: $80.00 (unpaid)\n\nMessage from the city: Bring the key back\n\nHow to pay" in body and "window" not in body
    assert f"How to pay $80.00:\n- In person or by mail: contact City Hall and give reservation number {made['number']}." in body
    assert "/reserve/facility-" in body


def test_a_restored_request_is_waiting_again(admin_client, mail):
    ok(change(admin_client, make_reservation(status="declined"), status="restored"))
    ((_, _, body),) = mail()
    assert "(Full Day / 24hrs) is waiting for city staff to review it.\nFee: $80.00 (unpaid)" in body


@pytest.mark.parametrize(("status", "said_so"), [("declined", "was declined."), ("cancelled", "is cancelled.")])
def test_an_ended_reservation_mentions_its_fee_only_when_it_was_paid(admin_client, mail, status, said_so):
    for payment in ("unpaid", "waived", "paid"):
        ok(change(admin_client, make_reservation(status="pending", payment_status=payment), status=status, staff_notes="Loud last time", message_to_renter="Sorry"))
    unpaid, waived, paid = (body for _, _, body in mail())
    for body in (unpaid, waived):
        assert f"(Full Day / 24hrs) {said_so}\n\nMessage from the city: Sorry" in body and "Fee" not in body and "$80.00" not in body
    assert f"(Full Day / 24hrs) {said_so}\nFee: $80.00 (paid)\n\nMessage from the city: Sorry" in paid
    assert "Loud" not in unpaid + waived + paid


def test_a_message_to_the_renter_is_refused_when_nobody_would_get_it(admin_client, mail):
    made = make_reservation(status="approved")
    for sent in ({}, {"status": "approved"}):
        res = change(admin_client, made, message_to_renter="Bring the key", **sent)
        assert (res.status_code, res.json()["detail"][0]["loc"][-1]) == (400, "message_to_renter")
        assert "goes out with a new status" in res.text
    nobody = make_reservation(status="pending", email="")
    res = change(admin_client, nobody, status="approved", message_to_renter="Bring the key")
    assert res.status_code == 400 and "Contact the renter yourself" in res.text
    assert sql("SELECT status FROM facility_reservations WHERE id = %s", nobody["id"])[0] == "pending"
    ok(change(admin_client, nobody, status="approved", message_to_renter="  "))
    assert mail() == []


@pytest.mark.parametrize(("status", "verb"), [("declined", "Decline"), ("cancelled", "Cancel")])
@pytest.mark.parametrize("paid", [True, False])
def test_ending_a_reservation_asks_first_and_says_who_is_told(admin_client, mail, status, verb, paid):
    made = make_reservation(status="pending", payment_status="paid" if paid else "unpaid")
    url = f"{URL}/reservations/{made['id']}"
    asked = question(admin_client.patch(url, json={"status": status}))
    assert asked["title"] == f"{verb} reservation {made['number']}?"
    assert asked["because"][1:] == [f"pat@example.com is emailed that it is {status}."] + ["The fee is marked paid, and this does not refund it."] * paid
    assert mail() == [] and sql("SELECT status FROM facility_reservations")[0] == "pending"
    assert ok(change(admin_client, made, status=status))["told"] == "pat@example.com was emailed."
    ok(admin_client.patch(url, json={"status": status}))  # Nothing ends a second time, so nothing is asked.
    assert len(mail()) == 1


def test_an_ordinary_approval_asks_nothing_and_says_whether_the_renter_was_emailed(admin_client, mail):
    for email, told in (("pat@example.com", "pat@example.com was emailed."), ("", "No email address was given or confirmed, so tell them yourself.")):
        made = make_reservation(status="pending", email=email)
        assert ok(admin_client.patch(f"{URL}/reservations/{made['id']}", json={"status": "approved"}))["told"] == told
        assert ok(admin_client.patch(f"{URL}/reservations/{made['id']}", json={"staff_notes": "Called"}))["told"] == ""


def test_what_the_renter_was_told_is_in_the_log(admin_client, mail):
    ok(change(admin_client, make_reservation(status="pending"), status="declined", message_to_renter="The roof leaks"))
    assert "told the renter: The roof leaks" in sql("SELECT summary FROM core_audit_log WHERE action = 'calendar.reservation_update'")[0]

def test_a_fee_typed_without_a_dollar_sign_is_shown_as_an_amount(admin_client, anon_client, mail, monkeypatch):
    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    hall = ok(admin_client.post(f"{URL}/facilities", json={"name": "Barn", "daily_fee": "75", "deposit_amount": "100"}), 201)["id"]
    made = ok(ask(anon_client, hall, requester_email="pat@example.com"), 201)
    ((_, _, body),) = [m for m in mail() if m[0] == "pat@example.com"]
    assert "(Fee: $75.00 + $100.00 deposit)" in body
    link = next(word for word in body.split() if "confirm?token=" in word)
    assert "(Fee: $75.00 + $100.00 deposit)" in anon_client.get(link.removeprefix("https://city.example")).text
    ok(change(admin_client, made, status="approved"))
    assert "Fee: $75.00 + $100.00 deposit (unpaid)" in mail()[-1][2]


@pytest.mark.parametrize(("before", "allowed"), [
    ("unconfirmed", {"approved", "declined", "cancelled"}), ("pending", {"approved", "declined", "cancelled"}),
    ("approved", {"cancelled"}), ("declined", {"restored"}), ("cancelled", {"restored"})])
def test_a_status_changes_only_to_one_that_makes_sense(admin_client, before, allowed):
    for after in ("restored", "approved", "declined", "cancelled"):
        res = change(admin_client, make_reservation(status=before), status=after)
        assert res.status_code == (200 if after in allowed | {before} else 409), after


@pytest.mark.parametrize("end", ["cancelled", "declined"])
@pytest.mark.parametrize(("before", "after"), [("unconfirmed", "pending"), ("pending", "pending"), ("approved", "approved")])
def test_a_restored_reservation_gets_the_status_it_had(admin_client, before, after, end):
    """Restoring used to approve every cancelled one, even a request that nobody had decided."""
    if (before, end) == ("approved", "declined"):
        return  # An approved one is cancelled, never declined.
    made = make_reservation(status=before)
    ok(change(admin_client, made, status=end))
    assert ok(change(admin_client, made, status="restored"))["status"] == after
    ok(change(admin_client, made, status="cancelled"))
    assert ok(change(admin_client, made, status="restored"))["status"] == after


@pytest.mark.parametrize(("taken_by", "known", "restored"), [
    ("approved", True, False), ("pending", True, False), ("pending", False, True), ("cancelled", True, True)])
def test_a_reservation_is_not_restored_when_its_time_is_taken(admin_client, taken_by, known, restored):
    made, other = make_reservation(status="approved"), make_reservation(status=taken_by)
    ok(change(admin_client, made, status="cancelled"))
    sql("UPDATE facility_reservations SET contact_verified = %s, facility_id = "
        "(SELECT facility_id FROM facility_reservations WHERE id = %s) WHERE id = %s", known, made["id"], other["id"])
    res = change(admin_client, made, status="restored")
    assert res.status_code == (200 if restored else 409)
    if not restored:
        assert res.json()["detail"].startswith("Cannot restore: Hall already has a conflicting reservation")
        assert sql("SELECT status FROM facility_reservations WHERE id = %s", made["id"])[0] == "cancelled"


def test_a_refused_status_says_why(admin_client):
    declined, approved, cancelled = (make_reservation(status=s) for s in ("declined", "approved", "cancelled"))
    assert refusal(change(admin_client, declined, status="approved")) == (
        409, "This reservation was declined. Restore it before you change its status.")
    assert refusal(change(admin_client, approved, status="declined")) == (
        409, "This reservation is approved, so it cannot be declined.")
    assert refusal(change(admin_client, cancelled, status="approved")) == (
        409, "This reservation was cancelled. Restore it before you change its status.")
    assert ok(change(admin_client, declined, staff_notes="Called back"))["status"] == "declined"


def approved_mail(admin, mail, **made):
    """The email about an approval, and the number of its reservation."""
    res = make_reservation(status="pending", **made)
    ok(change(admin, res, status="approved"))
    return mail()[-1][2], res["number"]


def take_payments(enabled=True, status="", page=""):
    from app.credentials.crypto import encrypt_secret

    sql("INSERT INTO core_integrations (provider, enabled, api_key, last_status, config) VALUES ('stripe', %s, %s, %s, %s::jsonb)",
        enabled, encrypt_secret("sk_test_1"), status, json.dumps({"external_payment_url": page}))


def test_an_approval_says_how_to_pay_by_card_and_where_city_hall_is(admin_client, mail):
    take_payments(page="https://pay.example/city")
    ok(admin_client.put("/api/branding", json={"office_address": "1 Town Sq\nOakridge", "office_phone": "651-555-0100"}))
    body, number = approved_mail(admin_client, mail, fee_cents=13000)
    assert (
        "How to pay $130.00:\n"
        f"- Online: open the page linked below. Under 'Check Existing Reservation Status', enter {number}, "
        "select Check Status, then select Pay Rental Fee Online.\n"
        f"- In person or by mail: contact City Hall (1 Town Sq Oakridge, 651-555-0100) and give reservation number {number}."
    ) in body
    assert "pay.example" not in body


@pytest.mark.parametrize("card", [{"enabled": False}, {"status": "Stripe rejected the secret key"}])
def test_without_card_payment_an_approval_gives_the_citys_payment_page(admin_client, mail, card):
    take_payments(page="https://pay.example/city", **card)
    body, number = approved_mail(admin_client, mail)
    assert (
        f"- Online: open https://pay.example/city and check that the amount is $80.00 and the reference number is {number}.\n- In person"
    ) in body
    assert "Pay Rental Fee Online" not in body


def test_the_payment_page_is_given_the_fee_and_the_deposit(admin_client, mail):
    take_payments(enabled=False, page="https://secure.cpteller.com/terminal/portal/?op=X")
    body, number = approved_mail(admin_client, mail, fee_cents=13000)
    assert f"portal/?op=X&Account=~{number}&Comments={number}&Amount=130.00" in body.replace("%7E", "~")
    assert "and check that the amount is $130.00" in body


def test_an_approval_does_not_send_anyone_to_a_page_that_is_hidden(admin_client, mail, monkeypatch):
    take_payments()
    monkeypatch.setattr("app.registry.get_hidden_home_cards", lambda: {"reservations"})
    body, _ = approved_mail(admin_client, mail)
    assert "How to pay $80.00:\n- In person or by mail" in body


@pytest.mark.parametrize("made", [{"fee_cents": 0}, {"payment_status": "paid"}, {"payment_status": "waived"}])
def test_an_approval_with_nothing_to_pay_says_nothing_about_paying(admin_client, mail, made):
    assert "How to pay" not in approved_mail(admin_client, mail, **made)[0]


def test_a_declined_request_is_not_asked_to_pay(admin_client, mail):
    made = make_reservation(status="pending")
    ok(change(admin_client, made, status="declined"))
    assert "How to pay" not in mail()[0][2]


# ------------------------------------------------------------------ staff


def test_two_approved_bookings_cannot_share_a_day(admin_client, hall):
    first = ok(ask(admin_client, hall), 201)
    sql("INSERT INTO facility_reservations (facility_id, facility_name, reservation_number, event_date, requester_name, status) "
        "VALUES (%s, 'Hall', 'RES-2', %s, 'Kim', 'approved')", hall, day())
    assert refusal(change(admin_client, first, status="approved")) == (
        409, f"Cannot approve: Hall already has a conflicting reservation (RES-2) on {in_words(day())}")


def test_what_staff_save_on_a_reservation(admin_client):
    made = make_reservation()
    sql("UPDATE facility_reservations SET fee_note = '$40.00 per hour for 2 hours'")
    kept = ok(change(admin_client, made, fee_cents="80", staff_notes=" Paid cash "))
    assert (kept["fee_text"], kept["fee_note"]) == ("$80.00", "$40.00 per hour for 2 hours")
    assert (kept["staff_notes"], kept["reviewed_by"], kept["status"]) == ("Paid cash", "admin", "approved")
    changed = ok(change(admin_client, made, fee_cents=" $5.00 "))
    assert (changed["fee_text"], changed["fee_note"]) == ("$5.00", "")  # the note told of the other amount
    missing = {"id": 999999}
    assert refusal(change(admin_client, missing, status="approved")) == (404, "Reservation not found")
    assert refusal(change(admin_client, missing, status="declined")) == (404, "Reservation not found")
    assert refusal(admin_client.delete(f"{URL}/reservations/999999")) == (404, "Reservation not found")


def test_the_list_of_reservations(admin_client):
    made = {status: make_reservation(status=status)["id"] for status in ("approved", "pending", "unconfirmed")}
    sql("UPDATE facility_reservations SET confirm_expires_at = now() + interval '1 hour' WHERE status = 'unconfirmed'")

    def listed(**params):
        return [r["id"] for r in ok(admin_client.get(f"{URL}/reservations", params=params))]

    assert listed() == listed(status="all") == [made["unconfirmed"], made["pending"], made["approved"]]
    assert listed(limit=1, offset=1) == [made["pending"]]
    assert listed(status="approved") == [made["approved"]]
    assert listed(status="unconfirmed") == [made["unconfirmed"]]
    sql("UPDATE facility_reservations SET confirm_expires_at = now() - interval '1 hour' WHERE status = 'unconfirmed'")
    assert listed(status="unconfirmed") == []
    assert listed() == [made["pending"], made["approved"]]


def test_looking_up_a_number(anon_client):
    made = make_reservation()
    found = ok(anon_client.get(f"{URL}/reservations/public-lookup", params={"reservation_number": f" {made['number'].lower()} "}))
    assert found == {
        "id": made["id"], "reservation_number": made["number"], "facility_name": "Hall", "event_date": day(0),
        "rental_mode": "full_day", "start_time": "", "end_time": "", "event_title": "", "fee_text": "$80.00", "total_cents": 8000,
        "payment_status": "unpaid", "status": "approved"}
    lookup = lambda number: refusal(anon_client.get(f"{URL}/reservations/public-lookup", params={"reservation_number": number}))  # noqa: E731
    assert lookup(" ") == (400, "Reservation number is required")
    assert lookup("RES-0") == (404, "Reservation not found")


def test_facilities_staff_keep(admin_client, anon_client):
    made = ok(admin_client.post(f"{URL}/facilities", json={"name": " Hall ", "daily_fee": " ", "rules": " Quiet ", "sort_order": 5}), 201)
    assert (made["name"], made["daily_fee"], made["rules"], made["is_active"]) == ("Hall", "$0.00", "Quiet", True)
    first = ok(admin_client.post(f"{URL}/facilities", json={"name": "Annex", "is_active": False}), 201)
    url = f"{URL}/facilities/{made['id']}"
    changed = ok(admin_client.patch(url, json={"capacity": " 40 ", "daily_fee": "$20.00"}))
    assert changed == {**made, "capacity": "40", "daily_fee": "$20.00"}
    assert [f["id"] for f in ok(admin_client.get(f"{URL}/facilities"))] == [first["id"], made["id"]]
    assert [f["id"] for f in ok(anon_client.get(f"{URL}/facilities/public"))["facilities"]] == [made["id"]]

    refused = [
        admin_client.post(f"{URL}/facilities", json={"name": "Hall"}),
        admin_client.patch(url, json={"name": "Annex"}),
        admin_client.patch(f"{URL}/facilities/999999", json={"name": "Barn"}),
        admin_client.delete(f"{URL}/facilities/999999"),
    ]
    assert [refusal(r) for r in refused] == [
        (409, "Facility 'Hall' already exists"), (409, "A facility with that name already exists"), (404, "Facility not found"), (404, "Facility not found")]


@pytest.mark.parametrize("typed", ["many", "0", "-5", "12.5", "60 people"])
def test_a_capacity_is_a_whole_number(admin_client, hall, typed):
    message = "Enter how many people fit as a whole number, such as 60"
    assert refusal(admin_client.post(f"{URL}/facilities", json={"name": "Barn", "capacity": typed})) == (400, message)
    res = admin_client.patch(f"{URL}/facilities/{hall}", json={"capacity": typed})
    assert refusal(res) == (400, message) and res.json()["detail"][0]["loc"][-1] == "capacity"


def test_a_capacity_saved_in_words_does_not_stop_other_changes(admin_client, hall):
    sql("UPDATE reservable_facilities SET capacity = '60 people' WHERE id = %s", hall)
    kept = ok(admin_client.patch(f"{URL}/facilities/{hall}", json={"capacity": "60 people", "rules": "Quiet"}))
    assert (kept["capacity"], kept["rules"]) == ("60 people", "Quiet")
    assert ok(admin_client.patch(f"{URL}/facilities/{hall}", json={"capacity": ""}))["capacity"] == ""


def test_deleting_a_facility_names_what_goes_with_it_and_tells_those_still_to_come(admin_client, hall, mail):
    made = [("approved", 0), ("pending", 1), ("unconfirmed", 2), ("declined", 3), ("cancelled", 4), ("approved", -1), ("unconfirmed", 5)]
    for n, (status, days) in enumerate(made):
        sql("INSERT INTO facility_reservations (facility_id, facility_name, reservation_number, event_date, requester_name, status, "
            "requester_email, confirm_expires_at) VALUES (%s, 'Hall', %s, %s, 'Kim', %s, %s, now() + interval '1 day')",
            hall, f"RES-{n}", _city_day(days), status, "" if n == 2 else f"kim{n}@example.com")
    sql("UPDATE facility_reservations SET confirm_expires_at = now() - interval '1 day' WHERE reservation_number = 'RES-6'")
    asked = question(admin_client.delete(f"{URL}/facilities/{hall}"))
    assert (asked["title"], asked["because"]) == ("Delete the facility “Hall”?", [
        "Its reservations are deleted with it: 6, of which 3 still to come.",
        "2 people are emailed that their reservation is cancelled. 1 gave no email address, so tell them yourself.",
        "This cannot be undone."])
    assert mail() == []
    ok(agree(admin_client, "DELETE", f"{URL}/facilities/{hall}"))
    assert [(to, subject) for to, subject, _ in mail()] == [
        ("kim0@example.com", "[DocketHall] Reservation RES-0 Cancelled"), ("kim1@example.com", "[DocketHall] Reservation RES-1 Cancelled")]


def test_an_empty_facility_is_deleted_after_one_plain_question(admin_client, hall):
    make_reservation()  # at another one
    assert question(admin_client.delete(f"{URL}/facilities/{hall}"))["because"] == ["This cannot be undone."]


@pytest.mark.parametrize(("status", "days", "told"), [
    ("approved", 0, True), ("pending", 3, True), ("unconfirmed", 3, True), ("approved", -1, False), ("declined", 3, False), ("cancelled", 3, False)])
def test_whoever_still_counts_on_a_deleted_reservation_is_told(admin_client, mail, status, days, told):
    """Deleting used to tell nobody, though cancelling did."""
    made = make_reservation(status=status)
    sql("UPDATE facility_reservations SET event_date = %s WHERE id = %s", _city_day(days), made["id"])
    asked = question(admin_client.delete(f"{URL}/reservations/{made['id']}"))
    line = "pat@example.com is emailed that it is cancelled."
    assert (asked["title"], line in asked["because"]) == (f"Delete reservation {made['number']}?", told)
    ok(agree(admin_client, "DELETE", f"{URL}/reservations/{made['id']}"))
    assert [subject for _, subject, _ in mail()] == [f"[DocketHall] Reservation {made['number']} Cancelled"] * told


@pytest.mark.parametrize(("email", "on", "line"), [
    ("", True, "No email address was given or confirmed, so tell them yourself."),
    ("pat@example.com", False, "Outgoing email is not set up, so tell them yourself.")])
def test_the_question_does_not_promise_an_email_that_cannot_go(admin_client, email, on, line):
    if on:
        mail_settings()
    made = make_reservation(email=email)
    sql("UPDATE facility_reservations SET event_date = %s WHERE id = %s", _city_day(1), made["id"])
    assert line in question(admin_client.delete(f"{URL}/reservations/{made['id']}"))["because"]


def _city_day(days):
    from app.values.civic_time import city_today

    return city_today() + timedelta(days=days)


def test_a_facility_with_a_paid_reservation_stays(admin_client):
    made = make_reservation(payment_status="paid")
    hall = sql("SELECT facility_id FROM facility_reservations WHERE id = %s", made["id"])[0]
    assert refusal(admin_client.delete(f"{URL}/facilities/{hall}")) == (
        409, "Cannot delete a facility with paid reservations; deactivate it instead")


def test_the_bell_shows_requests_that_wait(admin_client):
    made = make_reservation(status="pending")
    make_reservation(status="approved")
    items = [i for i in ok(admin_client.get("/api/notifications/pending"))["items"] if i["key"].startswith("reservation-")]
    assert [(i["key"], i["title"], i["detail"], i["route"]) for i in items] == [
        (f"reservation-{made['id']}", f"{made['number']} · Hall ({in_words(day(0))})", "Requested by Pat", "#calendar-manage/reservations")]


def test_a_search_shows_what_the_list_shows(admin_client):
    from app.modules.reservations.queries import search_reservations
    from app.db import pool

    made = {status: make_reservation(status=status) for status in ("approved", "pending", "unconfirmed")}
    sql("UPDATE facility_reservations SET confirm_expires_at = now() + interval '1 hour' WHERE status = 'unconfirmed'")

    def found(*args):
        with pool.connection() as conn:
            return [r["id"] for r in search_reservations(conn, *args)]

    assert found("", "") == [made["unconfirmed"]["id"], made["pending"]["id"], made["approved"]["id"]]
    assert found("pat", "approved") == found(made["approved"]["number"].lower(), "") == [made["approved"]["id"]]
    assert found("nobody", "") == []
    assert found("", "unconfirmed") == [made["unconfirmed"]["id"]]
    sql("UPDATE facility_reservations SET confirm_expires_at = now() - interval '1 hour' WHERE status = 'unconfirmed'")
    assert found("", "unconfirmed") == []
    assert found("", "") == [made["pending"]["id"], made["approved"]["id"]]


# ------------------------------------------------------------------ one facility is not another


def add_hall(admin, name) -> int:
    return ok(admin.post(f"{URL}/facilities", json={"name": name}), 201)["id"]


def facility_of(made) -> int:
    return sql("SELECT facility_id FROM facility_reservations WHERE id = %s", made["id"])[0]


def test_deleting_a_facility_looks_only_at_its_own_reservations(admin_client):
    paid = make_reservation(payment_status="paid")
    unpaid = make_reservation()
    ok(agree(admin_client, "DELETE", f"{URL}/facilities/{facility_of(unpaid)}"))
    assert [f["id"] for f in ok(admin_client.get(f"{URL}/facilities"))] == [facility_of(paid)]


def test_deleting_a_reservation_looks_only_at_that_one(admin_client):
    paid = make_reservation(payment_status="paid")
    unpaid = make_reservation()
    ok(agree(admin_client, "DELETE", f"{URL}/reservations/{unpaid['id']}"))
    assert sql("SELECT array_agg(id) FROM facility_reservations")[0] == [paid["id"]]


def test_a_booking_at_one_facility_leaves_the_day_open_at_another(admin_client, hall):
    ok(ask(admin_client, hall), 201)
    sql("UPDATE facility_reservations SET status = 'approved'")
    ok(ask(admin_client, add_hall(admin_client, "Annex"), requester_phone="555-0199"), 201)


def test_only_this_facilitys_waiting_requests_count_against_it(admin_client, anon_client, hall):
    for facility, status, first in ((hall, "approved", 100), (add_hall(admin_client, "Annex"), "pending", 200)):
        sql("INSERT INTO facility_reservations (facility_id, reservation_number, event_date, requester_name, status) "
            "SELECT %s, 'RES-' || n, CURRENT_DATE + n, 'Kim', %s FROM generate_series(%s::int, %s::int) n",
            facility, status, first, first + 24)
    ok(ask(anon_client, hall), 201)


def test_approval_waits_for_another_booking_of_the_same_facility(admin_client, hall):
    make_reservation()  # another facility, saved first
    made = ok(ask(admin_client, hall), 201)
    res, = while_changing(
        "WITH held AS (SELECT id FROM reservable_facilities WHERE id = %s FOR UPDATE) "
        "INSERT INTO facility_reservations (facility_id, reservation_number, event_date, requester_name, status) "
        "SELECT id, 'RES-HELD', %s, 'Kim', 'approved' FROM held",
        (hall, day()), lambda: change(admin_client, made, status="approved"))
    assert refusal(res)[0] == 409


def test_a_paid_fee_keeps_the_amount_that_was_received(admin_client, hall):
    made = ok(ask(admin_client, hall), 201)
    ok(change(admin_client, made, payment_status="paid"))
    for field in ("fee_cents", "deposit_cents"):
        assert refusal(change(admin_client, made, **{field: "$900.00"})) == (
            409, "This fee is marked paid. Mark it unpaid before you change the amount.")
    kept = ok(change(admin_client, made, fee_cents="100", deposit_cents="$50.00", staff_notes="ok"))
    assert kept["fee_text"] == made["fee_text"]
    ok(change(admin_client, made, payment_status="unpaid"))
    assert ok(change(admin_client, made, fee_cents="$900.00"))["fee_text"] == "$900.00 + $50.00 deposit"


def test_hours_already_begun_today_and_very_short_ones_are_refused(admin_client, anon_client, hall, monkeypatch):
    today = date.fromisoformat(day(0))
    monkeypatch.setattr("app.modules.reservations.reservation_rules.city_now",
                        lambda *_: datetime(today.year, today.month, today.day, 12, 0))
    monkeypatch.setattr("app.modules.reservations.reservation_requests.city_today", lambda *_: today)
    hours = lambda start, end, on=0: {"event_date": day(on), "rental_mode": "hourly", "start_time": start, "end_time": end}  # noqa: E731
    assert refusal(ask(anon_client, hall, **hours("11:59", "14:00"))) == (400, "That time has already passed today")
    assert refusal(ask(anon_client, hall, **hours("15:00", "15:29"))) == (400, "An hourly rental is at least 30 minutes")
    ok(ask(anon_client, hall, **hours("12:00", "12:30")), 201)
    ok(ask(anon_client, hall, **hours("02:00", "03:00", on=1)), 201)


def test_the_status_email_of_an_hourly_rental_gives_the_hours(admin_client, hall, mail):
    made = ok(ask(admin_client, hall, rental_mode="hourly", start_time="10:00", end_time="12:00",
                  requester_email="pat@example.com"), 201)
    ok(change(admin_client, made, status="approved"))
    body = [b for _, subject, b in mail() if "Approved" in subject][0]
    assert f"for Hall on {in_words(day())} (10:00 AM–12:00 PM) is approved." in body


def test_staff_are_told_when_a_rental_falls_on_a_federal_holiday(admin_client, hall):
    note = "That day is a federal holiday, when city offices may be closed."
    year = date.today().year + 1
    holiday, plain = make_reservation(status="pending"), make_reservation(status="pending")
    sql("UPDATE facility_reservations SET event_date = %s WHERE id = %s", date(year, 12, 25), holiday["id"])
    sql("UPDATE facility_reservations SET event_date = %s WHERE id = %s", date(year, 8, 12), plain["id"])
    told = {r["id"]: r["holiday_note"] for r in ok(admin_client.get(f"{URL}/reservations"))}
    assert told == {holiday["id"]: note, plain["id"]: ""}
    assert ok(change(admin_client, holiday, status="approved"))["holiday_note"] == note
    sql("UPDATE facility_reservations SET event_date = %s WHERE id = %s", date(2020, 12, 25), holiday["id"])
    assert {r["holiday_note"] for r in ok(admin_client.get(f"{URL}/reservations"))} == {""}
    sql("UPDATE facility_reservations SET event_date = %s, status = 'cancelled' WHERE id = %s", date(year, 12, 25), holiday["id"])
    assert {r["holiday_note"] for r in ok(admin_client.get(f"{URL}/reservations"))} == {""}


def test_a_rental_today_starts_no_earlier_than_now(monkeypatch):
    from datetime import date, datetime

    from app.refusals import Refusal

    from app.modules.reservations import reservation_rules as rules

    monkeypatch.setattr(rules, "city_now", lambda: datetime(2031, 3, 5, 10, 30))
    today = date(2031, 3, 5)
    with pytest.raises(Refusal):
        rules.require_bookable_hours(today, 10 * 60 + 15, 12 * 60)
    rules.require_bookable_hours(today, 10 * 60 + 30, 12 * 60)


def test_a_holiday_is_still_pointed_out_on_the_day_itself():
    from datetime import date

    from app.modules.reservations.reservations import _holiday_note

    july_fourth = date(2031, 7, 4)
    assert _holiday_note({"event_date": july_fourth, "status": "pending"}, july_fourth)


@pytest.mark.parametrize("field", ["daily_fee", "hourly_fee", "deposit_amount"])
@pytest.mark.parametrize(("typed", "status"), [("$75.50", 201), ("Free", 201), ("$50.00 + $20.00 deposit", 400), ("1,23", 400)])
def test_a_facility_fee_is_an_amount(admin_client, field, typed, status):
    res = admin_client.post(f"{URL}/facilities", json={"name": "Barn", field: typed})
    assert res.status_code == status, res.text
    if status == 400:
        assert res.json()["detail"][0]["loc"] == ["body", field]
