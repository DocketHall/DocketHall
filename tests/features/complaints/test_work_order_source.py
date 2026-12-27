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
from tests.support.questions import agree, question

URL = "/api/complaints/work-orders"


def test_a_work_order_must_point_to_a_real_complaint(admin_client):
    before = sql("SELECT count(*) FROM public_works_orders")
    assert admin_client.post(URL, json={"description": "Hole", "source_complaint_id": 999999}).status_code == 400
    assert sql("SELECT count(*) FROM public_works_orders") == before
    case = ok(admin_client.post("/api/complaints", json={"conduct_description": "Hole in the road"}))["id"]
    ok(admin_client.post(URL, json={"description": "Hole", "source_complaint_id": case}), 201)


def test_a_second_work_order_for_a_complaint_asks_first(admin_client):
    """Pressing the button again used to send a second crew."""
    case = ok(admin_client.post("/api/complaints", json={"conduct_description": "Hole in the road"}))
    body = {"description": "Hole", "source_complaint_id": case["id"]}
    first = ok(admin_client.post(URL, json=body), 201)
    ok(admin_client.patch(f"{URL}/{first['id']}", json={"status": "in_progress"}))
    asked = question(admin_client.post(URL, json=body))
    assert (asked["title"], asked["because"]) == (
        f"Create another work order for complaint {case['complaint_number']}?",
        [f"{first['work_order_number']} was made from it already, and is in progress."])
    shown = [{"id": first["id"], "work_order_number": first["work_order_number"], "status": "in_progress"}]
    assert ok(admin_client.get(f"/api/complaints/{case['id']}"))["work_orders"] == shown
    [listed] = [c for c in ok(admin_client.get("/api/complaints"))["items"] if c["id"] == case["id"]]
    assert listed["work_orders"] == shown
    second = ok(agree(admin_client, "POST", URL, json=body), 201)
    for order in (first, second):
        sql("UPDATE public_works_orders SET status = 'cancelled' WHERE id = %s", order["id"])
    ok(admin_client.post(URL, json=body), 201)


def test_other_work_orders_ask_nothing(admin_client):
    for _ in range(2):
        ok(admin_client.post(URL, json={"description": "Hole"}), 201)
