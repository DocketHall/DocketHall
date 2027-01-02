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

"""Text that must be there is not only spaces, is stored without them around it, and may be left out of a change."""

import pytest
from pydantic import BaseModel, ValidationError

from app.values.bounded_types import Email, RequiredText
from app.values.field_errors import first_problem
from tests.support.payments import ok
from tests.support.questions import agree

# Where it used to be saved, or refused in words of its own.
PLACES = [
    ("/api/pages", {"title": "Trails", "is_public": False}, "title"),
    ("/api/fees", {"name": "Copies", "fee": "$0.25"}, "name"),
    ("/api/fees", {"name": "Copies", "fee": "$0.25"}, "fee"),
    ("/api/pages/quick-links", {"label": "Pay a bill", "url": "/pay"}, "label"),
    ("/api/forms", {"title": "Block party", "is_public": False}, "title"),
    ("/api/directory/contacts", {"name": "Clerk"}, "name"),
    ("/api/directory/faqs", {"question": "When is trash day?", "answer": "Monday"}, "question"),
    ("/api/calendar/facilities", {"name": "Lodge"}, "name"),
    ("/api/calendar/programs", {"title": "Swim", "start_date": "2099-06-01"}, "title"),
    ("/api/gallery/albums", {"title": "Parade"}, "title"),
    ("/api/permits/admin/types", {"name": "Fence"}, "name"),
    ("/api/permits/compliance-programs", {"property_address": "1 Elm St"}, "property_address"),
]


@pytest.mark.parametrize(("path", "body", "field"), PLACES, ids=[path for path, _, _ in PLACES])
def test_a_name_of_only_spaces_is_refused_the_same_way_everywhere(admin_client, path, body, field):
    problem = {"loc": ["body", field], "msg": "String should have at least 1 character", "type": "string_too_short"}
    blank = admin_client.post(path, json={**body, field: "   "})
    assert (blank.status_code, blank.json()["detail"]) == (422, [problem])
    made = ok(agree(admin_client, "POST", path, json={**body, field: f"  {body[field]} "}), 201)
    assert made[field] == body[field]
    changed = admin_client.patch(f"{path}/{made['id']}", json={field: "   "})
    assert (changed.status_code, changed.json()["detail"]) == (422, [problem])


class _Form(BaseModel):
    title: RequiredText
    email: Email = ""


@pytest.mark.parametrize(("sent", "words"), [
    ({}, "title: This is required"), ({"title": " "}, "title: This is required"),
    ({"title": "Trails", "email": "pat"}, "email: Please enter a valid email address"),
])
def test_the_assistant_hears_which_text_is_missing_in_plain_words(sent, words):
    with pytest.raises(ValidationError) as refused:
        _Form(**sent)
    assert first_problem(refused.value) == words
