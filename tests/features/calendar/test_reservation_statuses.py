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

"""The assistant, the staff screen and the database use the same words for a reservation's status."""

import re
from typing import get_args

import pytest

from app.modules.reservations import handlers, queries, schema, tools
from app.modules.reservations.models import RESERVATION_STATUSES, ReservationPatch
from app.registry.tool_call import ToolCall


def _described(name):
    tool, = [tool for tool in tools.TOOLS if tool.name == name]
    return set(re.findall(r"'(\w+)'", tool.parameters["properties"]["status"]["description"]))


def test_the_tools_name_the_statuses_that_are_stored():
    stored = re.search(r"facility_reservations_status_allowed CHECK \(status IN \((.*?)\)\)", schema.TABLES, re.DOTALL)
    assert stored and set(re.findall(r"'(\w+)'", stored[1])) == set(RESERVATION_STATUSES) == _described("list_facility_reservations")
    chosen = set(get_args(get_args(ReservationPatch.model_fields["status"].annotation)[0]))
    assert _described("decide_facility_reservation") == chosen == {"approved", "declined", "cancelled", "restored"}


@pytest.mark.parametrize(("asked", "searched"), [("denied", "declined"), ("Declined", "declined"), ("all", ""), (None, "")])
def test_the_assistant_searches_for_the_stored_status(monkeypatch, asked, searched):
    asked_for = []
    monkeypatch.setattr(queries, "search_reservations", lambda _conn, _text, status, **_: asked_for.append(status) or [])
    monkeypatch.setattr(handlers, "city_today", lambda _conn: None)  # nothing here has opened the database
    call = ToolCall(conn=None, name="list_facility_reservations", args={"status": asked}, user={}, username="clerk")
    assert handlers.list_facility_reservations_tool(call)[0]["ok"]
    assert asked_for == [searched]
