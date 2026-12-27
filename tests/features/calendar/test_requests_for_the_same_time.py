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

"""Staff who are about to approve a rental are told who else has asked for the same time."""

from datetime import timedelta

import pytest

from app.civic_time import city_today

from tests.support.assistant import agreed, done
from tests.support.payments import ok, sql
from tests.support.questions import agree, question

URL = "/api/calendar"


def day(days=30):
    return (city_today() + timedelta(days=days)).isoformat()


@pytest.fixture()
def hall(admin_client):
    return facility(admin_client, "Town Hall")


def facility(admin, name):
    return ok(admin.post(f"{URL}/facilities", json={"name": name, "daily_fee": "$100.00", "hourly_fee": "$25.00"}), 201)["id"]


@pytest.fixture()
def ask(hall):
    """Saves a request the way one from an unknown sender is saved: it does not hold the day."""
    def save(start="", end="", *, on=30, status="pending", at=hall):
        number = f"RES-{sql('SELECT COUNT(*) FROM facility_reservations')[0] + 1}"
        return sql(
            "INSERT INTO facility_reservations (facility_id, reservation_number, facility_name, event_date, rental_mode, start_time, "
            "end_time, requester_name, status, contact_verified, confirm_expires_at) "
            "VALUES (%s, %s, 'Town Hall', %s, %s, %s, %s, 'Pat', %s, FALSE, now() + interval '1 hour') RETURNING id",
            at, number, day(on), "hourly" if start else "full_day", start, end, status,
        )[0]
    return save


def notes(admin):
    return {r["id"]: r["other_requests"] for r in ok(admin.get(f"{URL}/reservations"))}


def test_two_residents_without_a_known_address_can_ask_for_one_day_and_staff_see_both(admin_client, anon_client, hall):
    made = [ok(anon_client.post(f"{URL}/reservations/public", json={
        "facility_id": hall, "event_date": day(), "requester_name": name, "requester_phone": "555-0100"}), 201)
        for name in ("Pat", "Sam")]
    first, second = ((r["id"], r["reservation_number"]) for r in made)
    assert notes(admin_client) == {
        first[0]: f"{second[1]} (sent later) also asks for this time.",
        second[0]: f"{first[1]} (sent earlier) also asks for this time.",
    }


def test_each_of_several_requests_is_named_in_the_order_sent(admin_client, ask):
    ask()
    middle = ask()
    ask()
    ask()
    assert notes(admin_client)[middle] == "RES-1 (sent earlier), RES-3 (sent later) and RES-4 (sent later) also ask for this time."


@pytest.mark.parametrize(("start", "end", "named"), [
    ("08:00", "10:00", False),
    ("12:00", "14:00", False),
    ("09:00", "10:30", True),
    ("11:30", "13:00", True),
    ("", "", True),
])
def test_only_requests_for_some_of_the_same_hours_count(admin_client, ask, start, end, named):
    one, other = ask("10:00", "12:00"), ask(start, end)
    told = notes(admin_client)
    assert (bool(told[one]), bool(told[other])) == (named, named)


def test_another_day_or_facility_does_not_count(admin_client, ask):
    ask()
    ask(on=31)
    ask(at=facility(admin_client, "Pavilion"))
    assert set(notes(admin_client).values()) == {""}


@pytest.mark.parametrize(("status", "told", "named"), [
    ("pending", True, True),
    ("unconfirmed", True, False),
    ("cancelled", False, False),
    ("approved", False, False),
    ("declined", False, False),
])
def test_who_is_told_and_who_is_named(admin_client, ask, status, told, named):
    """`told`: a reservation that can be approved. `named`: a request that waits for staff."""
    one, waiting = ask(status=status), ask()
    seen = notes(admin_client)
    assert (bool(seen[one]), bool(seen[waiting])) == (told, named)


def test_requests_for_today_count_and_those_for_past_days_do_not(admin_client, ask):
    today = [ask(on=0), ask(on=0)]
    past = [ask(on=-1), ask(on=-1)]
    seen = notes(admin_client)
    assert all(seen[i] for i in today)
    assert [seen[i] for i in past] == ["", ""]


def test_staff_may_still_approve_and_the_answer_names_who_lost_the_time(admin_client, ask):
    one, other = ask(), ask()
    asked = question(admin_client.patch(f"{URL}/reservations/{one}", json={"status": "approved"}))
    assert (asked["title"], asked["because"][-1], asked["reason"]) == (
        "Approve reservation RES-1 all the same?", "RES-2 (sent later) also asks for this time.", "Why it is approved all the same")
    approved = ok(agree(admin_client, "PATCH", f"{URL}/reservations/{one}", reason="They asked first", json={"status": "approved"}))
    assert sql("SELECT summary FROM core_audit_log ORDER BY id DESC LIMIT 1")[0].endswith("; approved over a clash: They asked first")
    assert (approved["status"], approved["other_requests"]) == ("approved", "RES-2 (sent later) also asks for this time.")
    assert notes(admin_client) == {one: "", other: ""}
    assert admin_client.patch(f"{URL}/reservations/{other}", json={"status": "approved"}).status_code == 409


def test_the_assistant_is_told_before_and_after_it_approves(admin_client, ask):
    one, other = ask(), ask()
    listed = {r["id"]: r["other_requests"] for r in done("list_facility_reservations")["reservations"]}
    assert listed == {one: "RES-2 (sent later) also asks for this time.", other: "RES-1 (sent earlier) also asks for this time."}
    decided = agreed("decide_facility_reservation", reservation_id=other, status="approved", reason="A school asked")
    assert decided["other_requests"] == "RES-1 (sent earlier) also asks for this time."
