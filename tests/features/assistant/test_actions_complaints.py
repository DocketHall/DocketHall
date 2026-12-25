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


"""Complaints and work orders logged and changed through the assistant."""

import pytest

from app.ai_assistant.proposals import with_defaults
from tests.support.assistant import done, refused, sql


@pytest.mark.parametrize("args,anonymous", [
    ({}, True),
    ({"complainant_name": "Pat"}, False),
    ({"is_anonymous": False}, False),
    ({"is_anonymous": True, "complainant_name": "Pat"}, True),
])
def test_a_complaint_without_a_name_is_anonymous_unless_said_otherwise(args, anonymous):
    assert with_defaults("create_complaint", args)["is_anonymous"] is anonymous


def test_a_named_person_can_stay_anonymous(admin_client):
    made = done("create_complaint", description="Noise", complainant_name="Pat", is_anonymous=True)
    assert sql("SELECT is_anonymous FROM complaints WHERE id = %s", made["complaint_id"]) == [(True,)]


@pytest.mark.parametrize("tool,number", [("update_complaint", "complaint_number"), ("update_work_order", "work_order_number")])
def test_a_change_with_nothing_in_it_is_refused(admin_client, tool, number):
    assert refused(tool, **{number: "NONE-1"}) == "No fields provided to update"
