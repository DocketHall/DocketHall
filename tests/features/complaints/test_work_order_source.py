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
from tests.support.payments import ok, sql

URL = "/api/complaints/work-orders"


def test_a_work_order_must_point_to_a_real_complaint(admin_client):
    before = sql("SELECT count(*) FROM public_works_orders")
    assert admin_client.post(URL, json={"description": "Hole", "source_complaint_id": 999999}).status_code == 400
    assert sql("SELECT count(*) FROM public_works_orders") == before
    case = ok(admin_client.post("/api/complaints", json={"conduct_description": "Hole in the road"}))["id"]
    ok(admin_client.post(URL, json={"description": "Hole", "source_complaint_id": case}), 201)
