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


"""Work orders: statuses typed in any form, links that must exist, numbers nobody can guess, and a history of changes."""

import re

import pytest

from app.values.civic_time import city_today

from tests.support.complaints import audits, during
from tests.support.outbox import mail_settings
from tests.support.payments import ok, sql
from tests.support.questions import agree, question

URL = "/api/complaints/work-orders"


def make_order(admin, **fields):
    return ok(admin.post(URL, json={"description": "Hole", **fields}), 201)


def test_a_status_counts_however_it_is_typed(admin_client, monkeypatch):
    told = []
    monkeypatch.setattr("app.messages.webhooks.dispatch_webhook_event", lambda event, data, **_: told.append(event))
    monkeypatch.setattr("app.messages.mail.send_direct_email", lambda to, *a, **kw: told.append(to))
    asset = ok(admin_client.post("/api/complaints/assets", json={"name": "Hydrant", "maintenance_interval_days": 30}), 201)["id"]
    order = make_order(admin_client, asset_record_id=asset, reporter_email="pat@example.com")
    told.clear()
    done = ok(admin_client.patch(f"{URL}/{order['id']}", json={"status": " Completed ", "priority": " HIGH "}))
    assert (done["status"], done["priority"]) == ("completed", "high")
    assert done["completed_at"]
    assert told == ["work_order.completed", ["pat@example.com"]]
    assert sql("SELECT last_maintained_at FROM municipal_assets WHERE id = %s", asset) == (city_today(),)


@pytest.mark.parametrize("change", [{"status": "vanished"}, {"priority": "someday"}, {"asset_record_id": 999999}])
def test_an_order_cannot_be_changed_to_something_unknown(admin_client, change):
    order = make_order(admin_client)
    assert admin_client.patch(f"{URL}/{order['id']}", json=change).status_code == 400
    assert order in ok(admin_client.get(URL))


@pytest.mark.parametrize("existing", [False, True], ids=["new order", "existing order"])
def test_an_asset_deleted_at_the_same_moment_cannot_be_linked(admin_client, existing):
    asset = ok(admin_client.post("/api/complaints/assets", json={"name": "Hydrant"}), 201)["id"]
    if existing:
        url, link = f"{URL}/{make_order(admin_client)['id']}", admin_client.patch
    else:
        url, link = URL, admin_client.post
    body = {"description": "Leak", "asset_record_id": asset}
    assert during("DELETE FROM municipal_assets WHERE id = %s", (asset,), lambda: link(url, json=body))[0].status_code == 400


def test_changes_are_recorded(admin_client):
    order = make_order(admin_client)["id"]
    ok(admin_client.patch(f"{URL}/{order}", json={"assigned_crew": "Streets"}))
    ok(agree(admin_client, "DELETE", f"{URL}/{order}"))
    assert audits("complaints.wo") == [
        ("admin", f"complaints.wo_{what}", "public_works_orders", str(order)) for what in ("create", "update", "delete")]


def test_a_public_request_gets_a_number_that_cannot_be_guessed(anon_client):
    made = [ok(anon_client.post(f"{URL}/public", json={"description": "Hole"}), 201) for _ in range(3)]
    parts = [re.fullmatch(r"WO-\d{4}-(\d{4,})-([0-9A-F]{8})", m["work_order_number"]).groups() for m in made]
    assert [int(number) for number, _ in parts] == [m["id"] for m in made]
    assert len({random for _, random in parts}) == 3


def test_orders_can_be_listed_by_status_and_looked_up_by_number(admin_client, anon_client):
    first, second = make_order(admin_client, location="Oak Ave"), make_order(admin_client)
    ok(admin_client.patch(f"{URL}/{first['id']}", json={"status": "in_progress", "completion_notes": " Digging "}))
    assert [o["id"] for o in ok(admin_client.get(URL))] == [second["id"], first["id"]]
    assert [o["completion_notes"] for o in ok(admin_client.get(URL, params={"status": " In_Progress "}))] == ["Digging"]

    shown = ok(anon_client.get(f"{URL}/public-lookup", params={"work_order_number": first["work_order_number"].lower()}))
    assert (shown["status"], shown["location"]) == ("in_progress", "Oak Ave")
    # Staff's answer is shown, and nothing else that only staff may see.
    assert shown["completion_notes"] == "Digging"
    assert set(shown) == {"work_order_number", "category", "location", "priority", "status", "assigned_crew",
                          "completion_notes", "completed_at", "created_at"}
    assert [anon_client.get(f"{URL}/public-lookup", params={"work_order_number": n}).status_code for n in ("", "WO-0")] == [400, 404]
    assert admin_client.patch(f"{URL}/999999", json={"status": "open"}).status_code == 404


def test_orders_are_found_by_what_they_say(admin_client):
    from app.modules.complaints.work_orders import find_orders
    from app.db import pool

    first, second = make_order(admin_client, location="Oak Ave"), make_order(admin_client, description="Oak branch down")
    ok(admin_client.patch(f"{URL}/{first['id']}", json={"status": "assigned"}))
    with pool.connection() as conn:
        assert [o["id"] for o in find_orders(conn, "", 15, text=" oak ")] == [second["id"], first["id"]]
        assert [o["id"] for o in find_orders(conn, "ASSIGNED", 15, text="oak")] == [first["id"]]
        assert find_orders(conn, "", 15, text="elm") == []


@pytest.mark.parametrize("status", ["in_progress", "completed", "cancelled"])
def test_the_email_to_a_reporter_repeats_nothing_they_typed(admin_client, anon_client, monkeypatch, status):
    """Anyone can enter someone else's address, so the city must not pass on their words."""
    told = []
    monkeypatch.setattr("app.messages.mail.send_direct_email", lambda to, subject, body, **_: told.append((to, subject, body)))
    typed = {key: f"Visit {key}.evil.example" for key in ("reporter_name", "location", "description", "category")}
    order = ok(anon_client.post(f"{URL}/public", json={**typed, "reporter_email": "pat@example.com"}), 201)
    told.clear()  # the receipt, which tests/features/complaints/test_receipts.py covers
    ok(agree(admin_client, "PATCH", f"{URL}/{order['id']}", json={"status": status, "completion_notes": "Crew is booked"}))
    [(to, subject, body)] = told
    assert to == ["pat@example.com"]
    assert "evil.example" not in subject + body
    assert order["work_order_number"] in subject and order["work_order_number"] in body
    said = {"in_progress": "has started work on", "completed": "has finished the work for", "cancelled": "has cancelled"}
    assert said[status] in body and "Crew is booked" in body
    ok(admin_client.patch(f"{URL}/{order['id']}", json={"status": status, "assigned_crew": "Crew 2"}))
    assert len(told) == 1, "saved again with the same status, nothing new has happened"


@pytest.mark.parametrize("pin,line", [
    ({"latitude": 45.5, "longitude": -92.25}, "Map pin: https://www.openstreetmap.org/?mlat=45.5&mlon=-92.25&zoom=18"),
    ({}, None),
    ({"latitude": 45.5}, None),
    ({"longitude": -92.25}, None),
])
def test_staff_are_emailed_where_the_pin_is(anon_client, monkeypatch, pin, line):
    told = []
    monkeypatch.setattr(
        "app.modules.complaints.work_orders.send_notification_email", lambda key, subject, body, **_: told.append(body)
    )
    ok(anon_client.post(f"{URL}/public", json={"description": "Broken bench", **pin}), 201)
    [body] = told
    if line:
        assert f"\n{line}\n" in body
    else:
        assert "Map pin" not in body


ASSETS = "/api/complaints/assets"


def make_asset(admin, tag):
    return ok(admin.post(ASSETS, json={"name": "Hydrant", "asset_tag": tag}), 201)["id"]


def test_an_order_cannot_name_an_asset_that_does_not_exist(admin_client):
    make_asset(admin_client, "HYD-1")
    order = make_order(admin_client)
    for res in (admin_client.post(URL, json={"description": "Leak", "asset_id": "HYD-9"}),
                admin_client.patch(f"{URL}/{order['id']}", json={"asset_id": "HYD-9"})):
        [problem] = res.json()["detail"]
        assert (res.status_code, problem["loc"][-1]) == (400, "asset_id")
        assert problem["msg"].startswith("No asset has the tag “HYD-9”")
    assert sql("SELECT array_agg(asset_id) FROM public_works_orders") == ([""],)


def test_typing_a_tag_links_the_asset_and_clearing_it_unlinks_it(admin_client):
    hydrant = make_asset(admin_client, "HYD-1")
    pump = make_asset(admin_client, "Pump-2")
    named = lambda o: (o["asset_id"], o["asset_record_id"])  # noqa: E731
    order = make_order(admin_client, asset_id=" HYD-1 ")
    assert named(order) == ("HYD-1", hydrant)
    change = lambda **fields: named(ok(admin_client.patch(f"{URL}/{order['id']}", json=fields)))  # noqa: E731
    assert change(asset_id="hyd-1") == ("HYD-1", hydrant)
    assert change(asset_id=" PUMP-2") == ("Pump-2", pump)
    assert change(assigned_crew="Streets") == ("Pump-2", pump)
    assert change(asset_record_id=hydrant) == ("HYD-1", hydrant)
    assert change(asset_id="") == ("", None)


def test_cancelling_asks_and_every_change_says_who_was_emailed(admin_client, anon_client):
    mail_settings()
    order = ok(anon_client.post(f"{URL}/public", json={"description": "Hole", "reporter_email": "pat@example.com"}), 201)
    url = f"{URL}/{order['id']}"
    assert ok(admin_client.patch(url, json={"status": "assigned"}))["told"] == ""
    assert ok(admin_client.patch(url, json={"status": "in_progress"}))["told"] == "pat@example.com was emailed."
    no_notes = "There are no Completion / Staff Notes, so whoever reported it is not told why. To give a reason, write it there first."
    asked = question(admin_client.patch(url, json={"status": "cancelled"}))
    assert asked["title"] == f"Cancel work order {order['work_order_number']}?"
    assert asked["because"] == ["pat@example.com is emailed that the work was cancelled.", no_notes]
    assert question(admin_client.patch(url, json={"status": "cancelled", "completion_notes": "Twice"}))["because"] == asked["because"][:1]
    assert sql("SELECT status FROM public_works_orders WHERE id = %s", order["id"]) == ("in_progress",)
    assert ok(agree(admin_client, "PATCH", url, json={"status": "cancelled"}))["told"] == "pat@example.com was emailed."
    assert ok(admin_client.patch(url, json={"status": "cancelled"}))["told"] == ""


def test_a_work_order_that_staff_made_names_nobody_when_it_is_cancelled(admin_client):
    order = ok(admin_client.post(URL, json={"description": "Hole", "completion_notes": "Twice"}), 201)
    url = f"{URL}/{order['id']}"
    ok(admin_client.patch(url, json={"completion_notes": "Twice"}))
    assert question(admin_client.patch(url, json={"status": "cancelled"}))["because"] == []
