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

from zoneinfo import ZoneInfo

import pytest

from tests.support.payments import ok, sql


@pytest.fixture()
def request_number(anon_client):
    ok(anon_client.post("/api/records/requests/public", json={"requester_name": "Pat", "subject": "Budget"}), 201)
    return sql("UPDATE public_records_requests SET due_date = '2099-01-31' RETURNING id")[0]


def saved():
    return str(sql("SELECT due_date FROM public_records_requests")[0] or "")


@pytest.mark.parametrize("date", ["soon", "2099-02-30", "02/30/2099"])
def test_something_that_is_not_a_date_is_refused(admin_client, request_number, date):
    assert admin_client.patch(f"/api/records/requests/{request_number}", json={"due_date": date}).status_code == 400
    assert saved() == "2099-01-31"


def test_a_new_date_is_saved(admin_client, request_number):
    ok(admin_client.patch(f"/api/records/requests/{request_number}", json={"due_date": " 2099-03-01 "}))
    assert saved() == "2099-03-01"


@pytest.mark.parametrize(("date", "accepted"), [("2026-03-01", False), ("2026-03-02", True)])
def test_a_due_date_is_not_before_the_day_the_request_came_in(admin_client, request_number, monkeypatch, date, accepted):
    monkeypatch.setattr("app.modules.records.requests.city_timezone", lambda conn: ZoneInfo("America/Chicago"))
    # Already the 3rd in London, but late on the 2nd in the city.
    sql("UPDATE public_records_requests SET created_at = '2026-03-03T03:00:00Z'")
    res = admin_client.patch(f"/api/records/requests/{request_number}", json={"due_date": date})
    if accepted:
        ok(res)
        assert saved() == date
        return
    assert res.status_code == 400
    (problem,) = res.json()["detail"]
    assert problem["loc"][-1] == "due_date" and "2 Mar 2026" in problem["msg"]
    assert saved() == "2099-01-31"


def test_an_early_due_date_saved_before_does_not_stop_other_changes(admin_client, request_number):
    sql("UPDATE public_records_requests SET due_date = '2020-01-01'")
    ok(admin_client.patch(f"/api/records/requests/{request_number}", json={"due_date": "2020-01-01", "assigned_to": "Lee"}))
    ok(admin_client.patch(f"/api/records/requests/{request_number}", json={"due_date": ""}))
    assert saved() == ""


def test_a_due_date_is_compared_with_its_own_request(admin_client, anon_client, request_number):
    ok(anon_client.post("/api/records/requests/public", json={"requester_name": "Kim", "subject": "Maps"}), 201)
    sql("UPDATE public_records_requests SET created_at = '2020-01-01T12:00:00Z' WHERE id <> %s", request_number)
    sql("UPDATE public_records_requests SET created_at = '2026-03-02T18:00:00Z' WHERE id = %s", request_number)
    res = admin_client.patch(f"/api/records/requests/{request_number}", json={"due_date": "2026-02-01"})
    assert res.status_code == 400, res.text
