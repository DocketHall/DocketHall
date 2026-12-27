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

"""A fee written as text means the same amount at registration and at checkout."""

import json

import pytest
from app import stripe_api
from app import money

from tests.support.paths import REPO
from tests.support.payments import ok, sql, uid


@pytest.mark.parametrize("case", json.loads((REPO / "tests/fixtures/fee_texts.json").read_text()), ids=lambda c: c["text"] or "empty")
def test_what_a_fee_text_charges_and_whether_it_can_be_saved(case):
    assert money.parse_fee_cents(case["text"]) == case["cents"]
    assert money._is_clear_fee(case["text"]) == case["saves"]


@pytest.mark.parametrize("case", json.loads((REPO / "tests/fixtures/shown_fees.json").read_text()), ids=lambda c: c["text"] or "empty")
def test_how_a_fee_text_is_shown(case):
    assert money.shown_fee(case["text"]) == case["shown"]


@pytest.fixture()
def charged(monkeypatch):
    """The amounts, in cents, that checkout asked Stripe to collect."""
    sent = []
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", "whsec_test", "usd"))

    def fake(method, path, key, form_data=None, **_):
        sent.append(int(form_data["line_items[0][price_data][unit_amount]"]))
        return {"id": "cs_test", "url": "https://checkout.stripe.example/s"}

    monkeypatch.setattr(stripe_api, "stripe_request", fake)
    return sent


def _program(admin, fee="$0.00"):
    return admin.post("/api/calendar/programs", json={"title": f"Camp {uid()}", "start_date": "2099-06-01", "fee_amount": fee})


def _register_and_pay(anon, program_id):
    reg = ok(anon.post(f"/api/calendar/programs/{program_id}/register", json={
        "participant_name": "Kid", "contact_phone": "555-0100"}), 201)
    res = anon.post("/api/payments/checkout", json={
        "item_type": "program_registration", "item_id": reg["id"], "reference_number": reg["registration_number"]})
    return reg["payment_status"], res.status_code


@pytest.mark.parametrize("fee,registered,checkout,cents", [
    # Saved before such text was refused, so it is written straight to the database.
    ("Free for 12 and under", "waived", 400, []),
    (".50", "unpaid", 200, [50]),
])
def test_registration_and_checkout_agree(admin_client, anon_client, charged, fee, registered, checkout, cents):
    program = ok(_program(admin_client), 201)["id"]
    sql("UPDATE recreation_programs SET fee_amount = %s WHERE id = %s", fee, program)
    assert _register_and_pay(anon_client, program) == (registered, checkout)
    assert charged == cents


def _refused(res, field):
    assert res.status_code == 400, res.text
    assert res.json()["detail"][0]["loc"] == ["body", field]


def test_a_program_fee_that_cannot_be_read_is_not_saved(admin_client):
    _refused(_program(admin_client, "Free for 12 and under"), "fee_amount")
    program = ok(_program(admin_client, "Free"), 201)["id"]
    _refused(admin_client.patch(f"/api/calendar/programs/{program}", json={"fee_amount": "Call us"}), "fee_amount")
    assert sql("SELECT fee_amount FROM recreation_programs WHERE id = %s", program) == ("Free",)


def test_a_stored_program_fee_does_not_block_other_changes(admin_client):
    program = ok(_program(admin_client), 201)["id"]
    sql("UPDATE recreation_programs SET fee_amount = 'Call us' WHERE id = %s", program)
    ok(admin_client.patch(f"/api/calendar/programs/{program}", json={"title": "New", "fee_amount": "Call us"}))


@pytest.mark.parametrize("field,bad", [
    ("daily_fee", "Call us"),
    ("daily_fee", "$50.00 + $20.00 deposit"),  # the deposit has its own field
    ("hourly_fee", "$10 per hour"),
    ("deposit_amount", "$100 refundable"),
])
def test_a_facility_fee_that_cannot_be_read_is_not_saved(admin_client, field, bad):
    _refused(admin_client.post("/api/calendar/facilities", json={"name": f"Hall {uid()}", field: bad}), field)
    made = ok(admin_client.post("/api/calendar/facilities", json={"name": f"Hall {uid()}", field: "Free"}), 201)
    path = f"/api/calendar/facilities/{made['id']}"
    _refused(admin_client.patch(path, json={field: bad}), field)
    sql(f"UPDATE reservable_facilities SET {field} = %s WHERE id = %s", bad, made["id"])
    ok(admin_client.patch(path, json={"description": "By the lake", field: bad}))


def test_a_reservation_fee_that_cannot_be_read_is_not_saved(admin_client):
    hall = ok(admin_client.post("/api/calendar/facilities", json={"name": f"Hall {uid()}"}), 201)["id"]
    res_id = sql(
        "INSERT INTO facility_reservations (reservation_number, facility_id, facility_name, event_date, requester_name, fee_amount) "
        "VALUES ('RES-F-1', %s, 'Hall', CURRENT_DATE + 30, 'Pat', 'Call us') RETURNING id", hall)[0]
    path = f"/api/calendar/reservations/{res_id}"
    ok(admin_client.patch(path, json={"staff_notes": "Phoned", "fee_amount": "Call us"}))
    _refused(admin_client.patch(path, json={"fee_amount": "Free for members"}), "fee_amount")
    ok(admin_client.patch(path, json={"fee_amount": "$50.00 + $100.00 deposit"}))
