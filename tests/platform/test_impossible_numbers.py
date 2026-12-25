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

"""Requests that need a utility account and its bills take the account first, so they cannot block each other forever."""
import pytest


@pytest.mark.parametrize("number", ["NaN", "Infinity", "-Infinity"])
def test_a_number_that_json_cannot_hold_is_refused_and_named(admin_client, number):
    res = admin_client.post("/api/payments/bills/apply-late-fees", headers={"Content-Type": "application/json"},
                            content=f'{{"bill_type": "utility", "percent_fee": {number}}}')
    assert res.status_code == 422
    assert ["body", "percent_fee"] in [e["loc"] for e in res.json()["detail"]]


def test_other_mistakes_name_the_field_without_repeating_what_was_sent(admin_client):
    res = admin_client.post("/api/payments/bills/apply-late-fees", json={"bill_type": "utility", "percent_fee": 51})
    assert res.status_code == 422
    [error] = res.json()["detail"]
    assert error["loc"] == ["body", "percent_fee"] and error["msg"]
    assert set(error) == {"type", "loc", "msg"}


def test_a_large_wrong_body_gets_a_short_answer(admin_client):
    res = admin_client.post("/api/payments/bills/apply-late-fees", json=[[]] * 100_000)
    assert res.status_code == 422
    assert len(res.content) < 20_000
