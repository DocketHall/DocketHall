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


"""Guessing the number of a complaint, work order, records request, reservation or registration, at every address that takes one."""

from datetime import date, timedelta

import pytest

from app.limits import lookup_guard
from tests.support.payments import make_registration, ok, uid
from tests.support.questions import agree


@pytest.fixture()
def came_from(monkeypatch):
    """The address that requests come from. Rate limiting is off: these limits hold anyway."""
    address = ["203.0.113.1"]
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    monkeypatch.setattr(lookup_guard, "get_client_ip", lambda _request: address[-1])
    return address.append


@pytest.fixture(params=["complaint", "complaint file", "work order", "records request", "records file", "reservation", "registration"])
def lookup(request, admin_client, anon_client):
    """(look up a number, a real number, the answer to a wrong one, the answer to the real one)"""
    def get(url, **params):
        return lambda number: anon_client.get(url.format(number=number), params={k: number for k in params})

    if request.param.startswith("complaint"):
        case = ok(anon_client.post("/api/complaints/public", json={"conduct_description": "Tall grass"}))
        number = case["complaint_number"]
        if request.param == "complaint":
            return get("/api/complaints/public-lookup", number=1), number, 404, 200
        files = {"file": ("a.txt", b"evidence", "text/plain")}
        doc = ok(agree(admin_client, "POST", f"/api/complaints/{case['id']}/documents", data={"is_confidential": "false"}, files=files))["documents"][0]
        return get(f"/api/complaints/documents/{doc['id']}/download", complaint_number=1), number, 403, 200
    if request.param == "work order":
        order = ok(admin_client.post("/api/complaints/work-orders", json={"description": "Hole"}), 201)
        return get("/api/complaints/work-orders/public-lookup", work_order_number=1), order["work_order_number"], 404, 200
    if request.param == "registration":
        url = get("/api/calendar/programs/registrations/public-lookup", registration_number=1)
        return url, make_registration(admin_client, anon_client)["number"], 404, 200
    if request.param == "reservation":
        hall = ok(admin_client.post("/api/calendar/facilities", json={"name": f"Hall {uid()}"}), 201)["id"]
        booked = ok(anon_client.post("/api/calendar/reservations/public", json={
            "facility_id": hall, "event_date": (date.today() + timedelta(days=60)).isoformat(), "event_title": "Party",
            "requester_name": "Pat", "requester_phone": "555-010-0100"}), 201)
        return get("/api/calendar/reservations/public-lookup", reservation_number=1), booked["reservation_number"], 404, 200
    asked = ok(anon_client.post("/api/records/requests/public", json={
        "requester_name": "Pat", "requester_email": "pat@example.com", "subject": "Budget", "description": "2026"}), 201)
    if request.param == "records request":
        return get("/api/records/requests/public-lookup", request_number=1), asked["request_number"], 404, 200
    return get("/api/records/requests/public-download/{number}"), asked["request_number"], 404, 404  # nothing to download yet


def wrong_numbers(number, count):
    """Numbers of the right form that belong to nothing."""
    stem, code = number.rsplit("-", 1)
    return [f"{stem}-{n:0{len(code)}X}" for n in range(count)]


def test_one_address_can_guess_only_so_often(lookup, came_from):
    look_up, number, wrong, right = lookup
    assert look_up(f" {number.lower()} ").status_code == right
    assert [look_up(n).status_code for n in wrong_numbers(number, 15)] == [wrong] * 15
    refused = look_up(number)
    assert refused.status_code == 429 and "minutes" in refused.json()["detail"]
    assert 0 < int(refused.headers["retry-after"]) <= 901
    came_from("203.0.113.2")
    assert look_up(number).status_code == right


def test_a_number_without_its_random_part_finds_nothing_and_costs_nothing(lookup, came_from):
    look_up, number, wrong, right = lookup
    for _ in range(16):
        assert look_up(number.rsplit("-", 1)[0]).status_code == wrong
    assert look_up(number).status_code == right


def test_sample_work_orders_have_numbers_nobody_can_guess(api_client, anon_client):
    from app.db import pool
    from app.modules.complaints.schema import add_demo_data

    with pool.connection() as conn:
        add_demo_data(conn)
        numbers = [r["work_order_number"] for r in conn.execute("SELECT work_order_number FROM public_works_orders").fetchall()]
    assert len(numbers) == 2
    for number in numbers:
        ok(anon_client.get("/api/complaints/work-orders/public-lookup", params={"work_order_number": number}))
