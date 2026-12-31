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

"""What a form refuses because it cannot be right: a phone nobody could dial, a date that has not come."""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.values.civic_time import city_today
from app.values.phone_numbers import validate_optional_phone


@pytest.mark.parametrize("phone", [
    "651-555-0100", "(651) 555-0100", "+1 651 555 0100", "651.555.0100 ext. 12", "555-0100 x4", "6515550100", "",  "   ",
])
def test_a_phone_number_as_people_write_it_is_kept(phone):
    assert validate_optional_phone(phone) == phone.strip()


@pytest.mark.parametrize("phone", ["call me", "x", "12345", "none", "651-555-0100 after 5pm", "1" * 16])
def test_text_that_cannot_be_dialed_is_refused(phone):
    with pytest.raises(ValueError, match="phone number"):
        validate_optional_phone(phone)


def _blamed(res):
    assert res.status_code in (400, 422), res.text
    return [part["loc"][-1] for part in res.json()["detail"]]


@pytest.mark.db
def test_a_complaint_says_which_field_is_wrong(anon_client):
    tomorrow = (city_today() + timedelta(days=1)).isoformat()
    res = anon_client.post("/api/complaints/public", json={"conduct_description": "Tall grass", "date_observed": tomorrow})
    assert _blamed(res) == ["date_observed"]
    assert "future" in res.json()["detail"][0]["msg"]

    res = anon_client.post("/api/complaints/public", json={"conduct_description": "Tall grass", "complainant_phone": "call me"})
    assert _blamed(res) == ["complainant_phone"]

    today = city_today().isoformat()
    res = anon_client.post("/api/complaints/public", json={
        "conduct_description": "Tall grass", "date_observed": today, "complainant_phone": "651-555-0100",
    })
    assert res.status_code == 200, res.text


@pytest.mark.db
def test_a_records_request_refuses_a_phone_that_cannot_be_dialed(anon_client):
    res = anon_client.post("/api/records/requests/public", json={"requester_name": "Pat", "subject": "Road contracts", "requester_phone": "x"})
    assert _blamed(res) == ["requester_phone"]
