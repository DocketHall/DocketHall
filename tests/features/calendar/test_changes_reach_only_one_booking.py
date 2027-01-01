"""A change or a look-up reaches the facility, reservation, program or registration it names, and no other."""

from datetime import date

import pytest

from app.db import pool
from app.modules.reservations import program_queries, queries
from tests.support.rows import add_row, column

DAY = date(2090, 6, 1)


def call(function, *args, **kwargs):
    with pool.connection() as conn:
        return function(conn, *args, **kwargs)


def reserve(hall, number, **fields) -> int:
    return add_row("facility_reservations", facility_id=hall, reservation_number=number, event_date=DAY, requester_name="Pat", **fields)


def register(program, number, **fields) -> int:
    return add_row("program_registrations", program_id=program, registration_number=number, **{"participant_name": "Kim", **fields})


@pytest.fixture()
def halls(api_client):
    return [add_row("reservable_facilities", name=f"Hall {n}") for n in range(2)]


@pytest.fixture()
def programs(api_client):
    return [add_row("recreation_programs", title=f"Camp {n}", start_date=DAY) for n in range(2)]


# ------------------------------------------------------------------ facilities and reservations


def test_each_facility_is_found_by_its_own_number(halls):
    assert [call(queries.facility_name, n) for n in halls] == ["Hall 0", "Hall 1"]
    for find in (queries.active_facility, queries.lock_facility):
        assert [call(find, n)["name"] for n in halls] == ["Hall 0", "Hall 1"]
    assert call(queries.active_facility, add_row("reservable_facilities", name="Closed", is_active=False)) is None


def test_each_reservation_is_found_by_its_own_number(halls):
    made = [reserve(hall, f"RES-{n}", fee_cents=n * 100) for n, hall in enumerate(halls)]
    assert [call(queries.facility_of_reservation, n) for n in made] == halls
    assert [call(queries.reservation_by_number, f"RES-{n}")["id"] for n in range(2)] == made
    assert [call(queries.lock_reservation, n)["reservation_number"] for n in made] == ["RES-0", "RES-1"]
    assert [call(queries.lock_unpaid, n) for n in made] == [0, 100]
    assert [call(queries.reservation_to_pay, n)["reference_number"] for n in made] == ["RES-0", "RES-1"]


def test_a_facility_counts_only_what_was_asked_for_there(halls):
    waiting = reserve(halls[0], "RES-0")
    paid = reserve(halls[1], "RES-1", status="approved", payment_status="paid")
    assert [call(queries.has_paid_reservation, hall) for hall in halls] == [False, True]
    assert [call(queries.count_pending_for_facility, hall) for hall in halls] == [1, 0]
    assert [[row["id"] for row in call(queries.reservations_of, hall)] for hall in halls] == [[waiting], [paid]]
    assert [[row["id"] for row in call(queries.pending_on, hall, DAY, 0)] for hall in halls] == [[waiting], []]
    assert call(queries.pending_on, halls[0], DAY, waiting) == []
    assert [[row["id"] for row in call(queries.reservations_on, hall, DAY, ["pending", "approved"])] for hall in halls] == [[waiting], [paid]]


def test_only_a_request_that_waits_for_its_link_expires(halls):
    past = {"confirm_expires_at": "2020-01-01"}
    kept = [reserve(halls[0], "RES-0", status="pending", contact_verified=False, **past), reserve(halls[0], "RES-1", status="pending")]
    reserve(halls[0], "RES-2", status="unconfirmed", **past)
    call(queries.delete_expired_requests)
    assert column("facility_reservations", "id") == kept
    assert call(queries.count_pending_for_facility, halls[0]) == 1


def test_one_device_is_counted_apart_from_the_others(halls):
    reserve(halls[0], "RES-0", client_key="mine")
    reserve(halls[1], "RES-1", client_key="mine")
    reserve(halls[1], "RES-2", client_key="theirs")
    assert tuple(call(queries.count_pending_from_client, halls[0], "mine")) == (1, 2)


def test_deleting_a_reservation_or_a_facility_leaves_the_others(halls):
    made = [reserve(hall, f"RES-{n}") for n, hall in enumerate(halls)]
    beside = reserve(halls[0], "RES-2")
    call(queries.delete_reservation, beside)
    assert column("facility_reservations", "id") == made
    call(queries.delete_facility, halls[1])
    assert (column("reservable_facilities", "id"), column("facility_reservations", "id")) == (halls[:1], made[:1])


def test_an_emailed_link_opens_only_the_request_it_was_sent_for(halls):
    for n, hall in enumerate(halls):
        reserve(hall, f"RES-{n}", status="unconfirmed", confirm_token_hash=f"hash-{n}", confirm_expires_at="2090-01-01")
    for find in (queries.unconfirmed_request, queries.lock_unconfirmed_request):
        assert [call(find, f"hash-{n}")["reservation_number"] for n in range(2)] == ["RES-0", "RES-1"]
    assert [call(queries.lock_facility_of_request, f"hash-{n}")["id"] for n in range(2)] == halls


# ------------------------------------------------------------------ programs and registrations


def test_each_program_is_found_by_its_own_number(programs):
    assert [call(program_queries.program_title, n) for n in programs] == ["Camp 0", "Camp 1"]
    for find in (program_queries.program_with_counts, program_queries.lock_program):
        assert [call(find, n)["title"] for n in programs] == ["Camp 0", "Camp 1"]


def test_each_registration_is_found_by_its_own_number(programs):
    made = [register(program, f"REG-{n}", fee_cents=n * 100) for n, program in enumerate(programs)]
    assert [call(program_queries.program_of_registration, n) for n in made] == programs
    assert [call(program_queries.lock_registration, n)["registration_number"] for n in made] == ["REG-0", "REG-1"]
    assert [call(program_queries.lock_unpaid, n) for n in made] == [0, 100]
    settled = [register(programs[0], "REG-2", payment_status="paid"), register(programs[0], "REG-3", status="cancelled", contact_phone="555-0100")]
    assert [call(program_queries.lock_unpaid, n) for n in settled] == [None, None]
    assert call(program_queries.count_for_contact, programs[0], "", "555-0100") == 0
    assert [call(program_queries.registration_to_pay, n)["reference_number"] for n in made] == ["REG-0", "REG-1"]


def test_a_program_lists_and_counts_only_its_own_registrations(programs):
    fields = {"client_key": "device", "contact_phone": "555-0100"}
    first = register(programs[0], "REG-0", **fields)
    register(programs[1], "REG-1", payment_status="paid", contact_email="kim@example.com", **fields)
    waiting = register(programs[1], "REG-2", status="waitlisted", **fields)
    numbers = {name: [[row["registration_number"] for row in call(getattr(program_queries, name), n, *more)] for n in programs]
               for name, more in (("roster", ()), ("active_registrants", ()), ("registrations_of_program", (10, 0)))}
    assert numbers == {name: [["REG-0"], ["REG-1", "REG-2"]] for name in numbers}
    assert [call(program_queries.count_all_registrations, n) for n in programs] == [1, 2]
    assert [call(program_queries.count_registrations, n, "confirmed") for n in programs] == [1, 1]
    assert [call(program_queries.has_paid_registration, n) for n in programs] == [False, True]
    assert [call(program_queries.count_from_client, n, "device") for n in programs] == [1, 2]
    assert call(program_queries.count_from_client, programs[1], "another") == 0
    assert [call(program_queries.count_unconfirmed_from_client, n, "device") for n in programs] == [1, 1]
    assert call(program_queries.count_unconfirmed_from_client, programs[1], "another") == 0
    assert [call(program_queries.count_with_phone_only, n) for n in programs] == [1, 1]
    assert [call(program_queries.count_for_contact, n, "", "555-0100") for n in programs] == [1, 1]
    assert [[row["id"] for row in call(program_queries.lock_waitlist, n, None, None)] for n in programs] == [[], [waiting]]
    assert call(program_queries.lock_waitlist, programs[1], None, waiting) == []
    assert call(program_queries.is_registered, programs[0], "kim", "", "555-0100")
    call(program_queries.delete_program, programs[1])
    assert (column("recreation_programs", "id"), column("program_registrations", "id")) == (programs[:1], [first])


def test_time_runs_out_in_one_program_at_a_time(programs):
    for n, program in enumerate(programs):
        register(program, f"REG-{n}", hold_expires_at="2020-01-01")
    register(programs[1], "REG-2")
    call(program_queries.renew_holds, programs[1], 5)
    assert [held and held.year == 2020 for held in column("program_registrations", "hold_expires_at")] == [True, False, None]
    call(program_queries.renew_holds, programs[1], -5)
    assert [row["registration_number"] for row in call(program_queries.cancel_expired_holds, programs[1])] == ["REG-1"]
    assert column("program_registrations", "status") == ["confirmed", "cancelled", "confirmed"]


def test_an_emailed_link_keeps_only_its_own_place(programs):
    for n in range(2):
        register(programs[1], f"REG-{n}", confirm_token_hash=f"hash-{n}", confirm_expires_at="2090-01-01")
    assert call(program_queries.confirm_by_token, programs[0], "hash-1", days_to_pay=5) is None
    register(programs[1], "REG-2")
    assert call(program_queries.confirm_by_token, programs[1], "", days_to_pay=5) is None
    kept = call(program_queries.confirm_by_token, programs[1], "hash-1", days_to_pay=5)
    assert (kept["registration_number"], kept["title"]) == ("REG-1", "Camp 1")
    assert column("program_registrations", "contact_verified") == [False, True, False]


def test_a_link_is_refused_only_to_a_participant_who_keeps_another_place(programs):
    def asked(number, name="Kim", email="kim@example.com", **fields):
        register(programs[0], number, participant_name=name, contact_email=email, **fields)

    asked("REG-0", confirmed_at="2026-01-01")
    asked("REG-1", confirm_token_hash="same")
    asked("REG-2", confirm_token_hash="other name", name="Lou")
    asked("REG-3", confirm_token_hash="other address", email="lou@example.com")
    asked("REG-4", confirm_token_hash="used", confirmed_at="2026-01-01")
    asked("REG-5", confirm_token_hash="paid", name="Ann", payment_status="paid")
    refused = [link for link in ("same", "other name", "other address", "used", "paid", "unknown") if call(program_queries.has_kept_another_place, programs[0], link)]
    assert refused == ["same"]
    assert not call(program_queries.has_kept_another_place, programs[1], "same")
