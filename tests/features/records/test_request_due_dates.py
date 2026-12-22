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

"""The date by which a public records request must be answered."""

import pytest

from tests.support.payments import ok, sql


@pytest.fixture()
def request_number(anon_client):
    ok(anon_client.post("/api/records/requests/public", json={"requester_name": "Pat", "subject": "Budget"}), 201)
    return sql("UPDATE public_records_requests SET due_date = '2099-01-31' RETURNING id")[0]


def saved():
    return sql("SELECT due_date FROM public_records_requests")[0]


@pytest.mark.parametrize("date", ["soon", "2099-02-30", "02/01/2099"])
def test_something_that_is_not_a_date_is_refused(admin_client, request_number, date):
    assert admin_client.patch(f"/api/records/requests/{request_number}", json={"due_date": date}).status_code == 400
    assert saved() == "2099-01-31"


def test_a_new_date_is_saved(admin_client, request_number):
    ok(admin_client.patch(f"/api/records/requests/{request_number}", json={"due_date": " 2099-03-01 "}))
    assert saved() == "2099-03-01"
