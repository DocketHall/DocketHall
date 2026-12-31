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

"""Web addresses made from titles: plain letters, and nothing already saved moves."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.modules.spots.links import default_link_name, period_link_name
from app.modules.reservations.links import facility_path, program_path
from app.registry.reserve_links import is_link_name
from app.values.slugs import slugify
from tests.support.payments import ok, sql
from tests.support.questions import agree

CASES = json.loads((Path(__file__).parents[3] / "web/src/core/__tests__/slugCases.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize(("text", "slug"), CASES)
def test_server_and_browser_make_the_same_address(text, slug):
    assert slugify(text, tag_lost=False) == slug


@pytest.mark.parametrize("max_len", [60, 64, 80])
def test_a_shortened_address_does_not_end_in_a_hyphen(max_len):
    assert slugify("a" * (max_len - 1) + " tail", "page", max_len) == "a" * (max_len - 1)


def test_titles_in_other_scripts_get_different_addresses():
    made = [slugify(t, "page", 60) for t in ("日本語", "中文", "Парк 2026", "Сад 2026")]
    assert len(set(made)) == 4
    assert made[0].startswith("page-") and made[2].startswith("2026-")
    assert slugify("日本語", "page", 60) == made[0]
    assert slugify("!!!", "page", 60) == "page"
    assert len(slugify("x" * 100 + "日", "page", 60)) == 60


def test_printed_reservation_addresses_still_open():
    # The page reads only the kind and ID, so an old name part such as caf-hall still works.
    assert facility_path(3, "Café Hall") == "/reserve/facility-3-cafe-hall"
    assert program_path(7, "日本語") == "/reserve/program-7"
    assert period_link_name("", "Café Racks 2030") == "caf-racks"
    assert period_link_name("", "日本 2030") == "spots"
    assert period_link_name("caf-racks", "Anything") == "caf-racks"


def test_new_seasons_in_other_scripts_do_not_share_a_page():
    one, two = default_link_name("日本 2031"), default_link_name("中国 2031")
    assert one != two and is_link_name(one) and is_link_name(two)
    assert default_link_name("日本 2032") == one


@pytest.mark.parametrize(
    ("path", "kind"), [("/api/forms", "form"), ("/api/pages", "page"), ("/api/docs", "guide"), ("/api/gallery/albums", None)]
)
def test_new_records_drop_accents(admin_client, path, kind):
    # A published form needs a question; the other kinds take no notice of it.
    fields = [{"label": "Name"}]
    res = agree(admin_client, "POST", path, json={"title": "Fête at the Café!", "body": "Text", "fields": fields})
    assert ok(res, 201)["slug"] == "fete-at-the-cafe"
    if kind:
        first = ok(agree(admin_client, "POST", path, json={"title": "日本語", "body": "Text", "fields": fields}), 201)["slug"]
        second = ok(agree(admin_client, "POST", path, json={"title": "中文", "body": "Text", "fields": fields}), 201)["slug"]
        assert first.startswith(f"{kind}-") and second.startswith(f"{kind}-") and first != second


@pytest.mark.parametrize("saved", ["cafe-", "old-address"])
def test_editing_a_help_page_keeps_its_saved_address(admin_client, saved):
    made = ok(admin_client.post("/api/docs", json={"title": "Hours", "body": "Text"}), 201)
    sql("UPDATE core_help_guides SET slug = %s WHERE slug = %s", saved, made["slug"])
    url = f"/api/docs/{saved}"
    assert ok(admin_client.put(url, json={"title": "New hours", "slug": saved, "body": "Text"}))["slug"] == saved
    assert ok(admin_client.put(url, json={"title": "New hours", "slug": "Café Hours", "body": "Text"}))["slug"] == "cafe-hours"


def _season(admin, name):
    made = ok(admin.post("/api/calendar/spots/maps", json={"name": f"Room for {name}"}), 201)
    body = {
        "name": name, "sales_open_at": "2020-03-01T08:00", "starts_at": "2031-04-01T00:00",
        "ends_at": "2031-10-31T23:59", "price_cents": 4000, "map_ids": [made["id"]],
    }
    return ok(admin.post("/api/calendar/spots/periods", json=body), 201), body


def test_a_period_without_a_stored_link_name_keeps_its_address(admin_client):
    period, body = _season(admin_client, "Café Racks 2031")
    assert period["link_name"] == "cafe-racks"
    sql("UPDATE spot_periods SET link_name = '' WHERE id = %s", period["id"])
    url = f"/api/calendar/spots/periods/{period['id']}"
    assert ok(admin_client.put(url, json=body))["link_name"] == "caf-racks"
    # Next year's season, entered by hand, joins the same page.
    assert _season(admin_client, "Café Racks 2032")[0]["link_name"] == "caf-racks"
    assert _season(admin_client, "Café Lockers 2032")[0]["link_name"] == "cafe-lockers"


@pytest.mark.parametrize("typed", ["café-hours", "Café-Hours"])
def test_the_assistant_finds_a_page_by_an_accented_address(admin_client, typed):
    from app.registry.tool_helpers import find_cms_record
    from app.db import pool

    made = ok(agree(admin_client, "POST", "/api/pages", json={"title": "Opening times", "body": "Text"}), 201)
    sql("UPDATE city_pages SET slug = 'café-hours' WHERE id = %s", made["id"])
    with pool.connection() as conn:
        assert find_cms_record(conn, "city_pages", None, typed)[0] == made["id"]
