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

"""The assistant shows unfinished agendas only to agenda managers, and leaves finished ones alone."""

import pytest

from tests.support.agendas import finalize, get_agenda, make_agenda
from tests.support.payments import sql


def _tool(name, permission="agendas.manage", **args):
    from app import ai_assistant

    clerk = {"id": 1, "username": "clerk", "role": "non_admin_staff", "permissions": [permission]}
    return ai_assistant._execute_tool(name, args, clerk)[0]


@pytest.mark.parametrize(("permission", "titles"), [
    ("agendas.manage", {"Culvert plan", "Culvert vote"}),
    ("agendas.submit", {"Culvert vote"}),
])
def test_only_agenda_managers_find_drafts(admin_client, permission, titles):
    make_agenda(admin_client, title="Culvert plan")
    finalize(admin_client, make_agenda(admin_client, title="Culvert vote")["id"])
    found = _tool("search_agendas", permission, query="Culvert")
    assert {a["title"] for a in found["agendas"]} == titles


@pytest.mark.parametrize("mark", ["warn_on_leave", "is_final"])
def test_an_agenda_in_a_final_category_named_by_the_city_cannot_be_changed(admin_client, mark):
    sql("INSERT INTO agenda_preferences (id) VALUES (1) ON CONFLICT DO NOTHING")
    agenda = make_agenda(admin_client, "Budget")
    item = agenda["items"][0]["id"]
    sql("UPDATE agenda_preferences SET categories = %s::jsonb", f'[{{"name": "Adopted", "{mark}": true}}]')
    sql("UPDATE agendas SET status = 'Adopted', finalized_at = NULL WHERE id = %s", agenda["id"])
    for tool, args in (("add_agenda_item", {"title": "Late item"}), ("update_agenda_item", {"item_id": item, "title": "New title"})):
        res = _tool(tool, agenda_id=agenda["id"], **args)
        assert "is finalized and cannot be modified" in res["error"], (tool, res)
    assert [i["title"] for i in get_agenda(admin_client, agenda["id"])["items"]] == ["Budget"]
