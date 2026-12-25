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

"""What a person is shown before confirming a change, and when there is nothing to confirm."""

import pytest
from app.ai_assistant.action_text import describe_action_values
from app.ai_assistant.confirmations import propose_action
from app.ai_assistant.proposals import action_details, with_defaults

from tests.support.assistant import ADMIN, refused, sql

pytestmark = pytest.mark.usefixtures("api_app")

NOT_FOUND = "Record not found. Use the matching list or search tool to find its ID or exact title."


def propose(tool, **args):
    pending = []
    return propose_action(tool, args, ADMIN, pending), pending


def test_lists_are_shown_as_data():
    assert describe_action_values({"fields": [{"key": "name"}]}) == 'fields: [{"key": "name"}]'


def test_values_that_were_not_given_are_not_listed():
    assert action_details({"a": None, "b": "", "c": [], "note": "Mow"}) == [{"label": "Note", "value": "Mow"}]


@pytest.mark.parametrize(("typed", "read"), [("no", False), ("False", False), ("yes", True), ("maybe", None)])
def test_a_yes_or_no_typed_as_a_word(typed, read):
    assert with_defaults("update_directory_entry", {"is_public": typed})["is_public"] is read


@pytest.mark.parametrize(("tool", "args"), [
    ("update_page", {"title_match": "No such page"}),
    ("update_blog_post", {"title_match": "No such post"}),
    ("update_directory_entry", {"name_match": "Nobody"}),
    # A question can only be found by its ID.
    ("update_faq", {"answer": "Yes"}),
])
def test_a_change_to_a_record_that_is_not_there_is_not_proposed(tool, args):
    told, pending = propose(tool, **args)
    assert (told, pending) == ({"ok": False, "error": NOT_FOUND}, [])


def add_contact(name):
    return sql("INSERT INTO city_directory_entries (name) VALUES (%s) RETURNING id", name)[0][0]


def test_a_contact_can_be_named_instead_of_numbered():
    number = add_contact("Pat Clerk")
    told, pending = propose("update_directory_entry", name_match="pat clerk", phone="555-0100")
    assert told["ok"], told
    assert pending[0]["args"]["entry_id"] == number


def test_a_name_that_two_records_have_is_not_guessed_at():
    add_contact("Pat Clerk")
    add_contact("Pat Clerk")
    told, pending = propose("update_directory_entry", name_match="Pat Clerk", phone="555-0100")
    assert (told.get("error"), pending) == ("More than one record matches 'Pat Clerk'; use entry_id", [])


def test_a_new_page_needs_a_title_before_it_is_proposed():
    told, pending = propose("create_page", title="  ", body="Plow")
    assert (told, pending) == ({"ok": False, "error": "A title is required for the page"}, [])


def test_a_page_with_a_blank_title_is_not_created():
    assert refused("create_page", title="  ", body="Plow") == "Page title is required"
    assert sql("SELECT 1 FROM city_pages WHERE body = 'Plow'") == []


def test_a_case_that_does_not_exist_is_named_in_the_refusal():
    assert refused("update_complaint", complaint_number="CMP-0", status="resolved") == "Complaint CMP-0 not found"
