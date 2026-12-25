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


"""What the assistant does to agendas and their items, and what it says when it cannot."""

import pytest

from tests.support.agendas import get_agenda, make_agenda
from tests.support.assistant import done, refused, sql

pytestmark = pytest.mark.usefixtures("admin_client")
MISSING = 999999


@pytest.fixture()
def agenda(admin_client):
    return make_agenda(admin_client, "One", "Two")


def titles(client, agenda_id):
    return [i["title"] for i in get_agenda(client, agenda_id)["items"]]


@pytest.mark.parametrize("tool,args", [
    ("add_agenda_item_attachment", {"title": "Memo", "content": "Text"}),
    ("add_agenda_item", {"title": "Three"}),
    ("update_agenda_item", {"item_id": 1, "title": "Changed"}),
])
def test_an_agenda_that_does_not_exist_is_named_in_the_refusal(tool, args):
    assert refused(tool, agenda_id=MISSING, **args) == f"Agenda #{MISSING} not found"


def test_an_attachment_needs_an_item_and_some_text(admin_client, agenda):
    empty = make_agenda(admin_client)["id"]
    assert refused("add_agenda_item_attachment", agenda_id=empty, title="Memo", content="Text") == (
        f"No agenda item found on agenda #{empty}. Add an agenda item first."
    )
    assert refused("add_agenda_item_attachment", agenda_id=agenda["id"], title="Memo", content="  ") == (
        "Attachment content cannot be empty"
    )


def test_a_new_item_goes_to_the_end_of_its_section(admin_client, agenda):
    done("add_agenda_item", agenda_id=agenda["id"], title="Three", section_name="Consent")
    assert titles(admin_client, agenda["id"]) == ["One", "Two", "Three"]
    done("add_agenda_item", agenda_id=agenda["id"], title="Four", section_name="new business")
    assert titles(admin_client, agenda["id"]) == ["One", "Two", "Four", "Three"]


def test_changing_an_item_needs_an_item_and_something_to_change(agenda):
    assert refused("update_agenda_item", agenda_id=agenda["id"], item_id=MISSING, title="Changed") == (
        f"Agenda item #{MISSING} not found on agenda #{agenda['id']}"
    )
    item = agenda["items"][0]["id"]
    assert refused("update_agenda_item", agenda_id=agenda["id"], item_id=item) == "No fields provided to update"


@pytest.mark.parametrize("missing", ["keep_item_id", "remove_item_id"])
def test_merging_needs_both_items(admin_client, agenda, missing):
    ids = {"keep_item_id": agenda["items"][0]["id"], "remove_item_id": agenda["items"][1]["id"], missing: MISSING}
    assert refused("merge_agenda_items", agenda_id=agenda["id"], title="Both", **ids) == (
        f"Both items (#{ids['keep_item_id']}, #{ids['remove_item_id']}) must exist on agenda #{agenda['id']}"
    )
    assert titles(admin_client, agenda["id"]) == ["One", "Two"]


def test_an_item_is_archived_only_from_its_own_agenda(admin_client, agenda):
    other = make_agenda(admin_client)["id"]
    item = agenda["items"][0]["id"]
    assert refused("archive_item_to_records", agenda_id=other, item_id=item) == f"Item #{item} not found on agenda #{other}"
    assert sql("SELECT count(*) FROM repository_documents WHERE title = 'One'") == [(0,)]


def test_an_agenda_search_needs_words():
    assert refused("search_agendas", query="  ") == "query is required"
