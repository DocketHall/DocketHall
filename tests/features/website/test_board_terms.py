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
"""Terms on a board that end soon or have ended: on the roster, and under the bell of who keeps it."""

import pytest

from tests.support.days import day
from tests.support.integrations import staff
from tests.support.payments import ok, sql

SEATS = "/api/directory/boards"


def add(client, name, end, **fields):
    return ok(client.post(SEATS, json={"board_name": "Planning", "seat_name": "Seat", "member_name": name, "term_end": end, **fields}), 201)


def waiting(client):
    items = ok(client.get("/api/notifications/pending"))["items"]
    return [(i["badge"], i["title"]) for i in items if i["key"].startswith("board-term-")]


@pytest.fixture(autouse=True)
def empty(admin_client):
    sql("DELETE FROM city_board_members")


@pytest.mark.parametrize(("end", "state", "badge"), [
    (61, "", None), (60, "ending", "Term Ends Soon"), (0, "ending", "Term Ends Soon"), (-1, "ended", "Term Ended"), (-900, "ended", "Term Ended"),
])
def test_when_a_term_ends_soon_or_has_ended(admin_client, end, state, badge):
    assert add(admin_client, "Pat", day(end))["term_state"] == state
    assert [s["term_state"] for s in ok(admin_client.get(SEATS))] == [state]
    assert waiting(admin_client) == ([(badge, "Planning: Pat")] if badge else [])


def test_no_term_ends_in_a_vacant_seat_or_without_a_day(admin_client):
    assert add(admin_client, "Pat", day(-1), is_vacant=True)["term_state"] == ""
    assert add(admin_client, "Sam", "")["term_state"] == ""
    assert waiting(admin_client) == []


def test_a_new_term_ends_the_warning(admin_client):
    seat = add(admin_client, "Pat", day(-1))
    assert ok(admin_client.patch(f"{SEATS}/{seat['id']}", json={"term_end": day(700)}))["term_state"] == ""
    assert waiting(admin_client) == []


def test_only_who_keeps_the_roster_is_told(admin_client, anon_client):
    add(admin_client, "Pat", day(5))
    assert waiting(staff("directory.manage")) == [("Term Ends Soon", "Planning: Pat")]
    assert waiting(staff("notices.manage")) == []
    assert "term_state" not in ok(anon_client.get("/api/directory/public"))["boards"][0]
