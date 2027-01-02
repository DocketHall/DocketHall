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
"""A renter must accept the rental agreement of a facility before they can ask for it."""

import pytest

from tests.support.days import day
from tests.support.payments import ok, sql, uid

URL = "/api/calendar"
WORDS = "1. Leave the hall clean.\n2. No open fires."


@pytest.fixture()
def hall(admin_client):
    return ok(admin_client.post(f"{URL}/facilities", json={"name": f"Hall {uid()}", "agreement": f"  {WORDS}\n"}), 201)


def _ask(client, hall, **more):
    return client.post(f"{URL}/reservations/public", json={
        "facility_id": hall["id"], "event_date": day(30), "requester_name": "Sam", "requester_phone": "651-555-0100", **more})


def test_the_public_page_shows_the_agreement(anon_client, hall):
    [shown] = [f for f in ok(anon_client.get(f"{URL}/facilities/public"))["facilities"] if f["id"] == hall["id"]]
    assert shown["agreement"] == WORDS


def test_a_request_needs_the_agreement(anon_client, hall):
    refused = _ask(anon_client, hall)
    assert refused.status_code == 400 and "accept it" in refused.text
    assert sql("SELECT count(*) FROM facility_reservations WHERE facility_id = %s", hall["id"])[0] == 0


def test_nobody_accepts_words_they_did_not_see(anon_client, hall):
    refused = _ask(anon_client, hall, agreement="1. Leave the hall clean.")
    assert refused.status_code == 409 and "changed meanwhile" in refused.text


def test_the_words_are_kept_as_they_were_accepted(admin_client, anon_client, hall):
    ok(_ask(anon_client, hall, agreement=WORDS, event_date=day(40), requester_name="Lee"), 201)
    made = ok(_ask(anon_client, hall, agreement=WORDS), 201)
    ok(admin_client.patch(f"{URL}/facilities/{hall['id']}", json={"agreement": "New words"}))
    kept = ok(admin_client.get(f"{URL}/reservations/{made['id']}/agreement"))
    assert (kept["agreement"], kept["requester_name"], kept["reservation_number"]) == (WORDS, "Sam", made["reservation_number"])
    [listed] = [r for r in ok(admin_client.get(f"{URL}/reservations")) if r["id"] == made["id"]]
    assert listed["agreed_at"] == kept["agreed_at"]


def test_staff_can_enter_a_request_that_was_signed_on_paper(admin_client, hall):
    made = ok(_ask(admin_client, hall), 201)
    missing = admin_client.get(f"{URL}/reservations/{made['id']}/agreement")
    assert missing.status_code == 404 and "No accepted rental agreement" in missing.text


def test_without_an_agreement_nothing_is_stored(admin_client, anon_client):
    plain = ok(admin_client.post(f"{URL}/facilities", json={"name": f"Hall {uid()}"}), 201)
    made = ok(_ask(anon_client, plain, agreement="Words of another hall"), 201)
    assert admin_client.get(f"{URL}/reservations/{made['id']}/agreement").status_code == 404
