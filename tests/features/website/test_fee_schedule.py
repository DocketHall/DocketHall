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
"""The public fee schedule: what the modules charge, and what staff list beside it."""
import pytest

from tests.support.integrations import staff
from tests.support.payments import ok, sql
from tests.support.questions import agree

COPIES = {"name": "Copies", "fee": "25 cents per page", "category": "Administration", "note": "Black and white"}


@pytest.fixture
def groups(anon_client):
    return lambda: {g["title"]: {line["name"]: line for line in g["lines"]} for g in ok(anon_client.get("/api/fees/public"))["groups"]}


def test_a_fee_that_staff_list_is_on_the_schedule_until_it_is_hidden(admin_client, groups):
    fee = ok(admin_client.post("/api/fees", json=COPIES), 201)
    assert groups()["Administration"] == {"Copies": {"name": "Copies", "fee": "25 cents per page", "note": "Black and white", "path": ""}}

    changed = ok(admin_client.patch(f"/api/fees/{fee['id']}", json={"fee": " $0.50 ", "category": " "}))
    assert (changed["fee"], changed["category"], changed["note"]) == ("$0.50", "Other fees", "Black and white")
    assert groups()["Other fees"]["Copies"]["fee"] == "$0.50"

    ok(admin_client.patch(f"/api/fees/{fee['id']}", json={"is_public": False}))
    assert "Other fees" not in groups()
    assert [f["name"] for f in ok(admin_client.get("/api/fees"))] == ["Copies"]
    ok(admin_client.post("/api/fees", json={"name": "Maps", "fee": "$5.00"}), 201)
    ok(agree(admin_client, "DELETE", f"/api/fees/{fee['id']}"))
    assert [f["name"] for f in ok(admin_client.get("/api/fees"))] == ["Maps"]
    assert admin_client.patch(f"/api/fees/{fee['id']}", json={"fee": "$1.00"}).status_code == 404
    assert admin_client.delete(f"/api/fees/{fee['id']}").status_code == 404


def test_only_staff_of_the_pages_change_fees(admin_client):
    ok(admin_client.post("/api/fees", json=COPIES), 201)
    assert staff("blog.manage").get("/api/fees").status_code == 403
    assert staff("blog.manage").post("/api/fees", json=COPIES).status_code == 403
    assert len(ok(staff("pages.manage").get("/api/fees"))) == 1


def test_the_search_finds_a_fee_unless_it_is_hidden(admin_client, anon_client):
    def found():
        return [(h["title"], h["subtitle"], h["tab"]) for h in ok(anon_client.get("/api/public/search?q=copies"))["results"] if h["module_id"] == "fees"]

    fee = ok(admin_client.post("/api/fees", json=COPIES), 201)
    assert found() == [("Copies", "25 cents per page", "fees")]
    ok(admin_client.patch(f"/api/fees/{fee['id']}", json={"is_public": False}))
    assert found() == []


def test_a_rental_is_listed_at_the_price_it_is_charged(admin_client, groups):
    hall = {"name": "Oak Hall", "daily_fee": "75", "hourly_fee": "25", "deposit_amount": "100"}
    made = ok(admin_client.post("/api/calendar/facilities", json=hall), 201)
    free = ok(admin_client.post("/api/calendar/facilities", json={"name": "Porch"}), 201)
    shown = groups()["Facility rentals"]
    assert shown["Oak Hall"] == {
        "name": "Oak Hall", "fee": "$75.00 per day or $25.00 per hour", "note": "And a deposit of $100.00, which is given back",
        "path": f"/reserve/facility-{made['id']}",
    }
    assert (shown["Porch"]["fee"], shown["Porch"]["note"]) == ("Free", "")

    ok(admin_client.patch(f"/api/calendar/facilities/{free['id']}", json={"hourly_fee": "10"}))
    assert groups()["Facility rentals"]["Porch"]["fee"] == "$10.00 per hour"


def test_a_permit_is_listed_as_its_own_page_words_it(admin_client, anon_client, groups):
    kind = ok(admin_client.post("/api/permits/admin/types", json={"name": "Building"}), 201)
    for name, fee in (("Fence", "60"), ("Shed", "0")):
        ok(admin_client.post("/api/permits/admin/uses", json={"permit_type_id": kind["id"], "name": name, "fee_amount": fee}), 201)
    catalog = ok(anon_client.get("/api/permits/public/catalog"))
    items = [u for u in catalog["uses"] if u["permit_type_id"] == kind["id"]]
    shown = groups()["Building"]
    assert set(shown) == {"Fence", "Shed"} and "$60" in shown["Fence"]["fee"]
    assert {name: (line["fee"], line["path"]) for name, line in shown.items()} == {
        u["name"]: (u["apply_fee_text"], f"/permits/{u['id']}") for u in items
    }


def test_a_hidden_section_keeps_its_fees_to_itself(admin_client, groups):
    ok(admin_client.post("/api/calendar/facilities", json={"name": "Oak Hall", "daily_fee": "75"}), 201)
    assert "Facility rentals" in groups()
    sql("INSERT INTO site_settings (id) VALUES (1) ON CONFLICT DO NOTHING")
    sql("UPDATE site_settings SET home_hidden_cards = '[\"reservations\"]'::jsonb")
    assert "Facility rentals" not in groups()
