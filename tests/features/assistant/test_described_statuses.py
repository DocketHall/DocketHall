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
"""The statuses a tool's description offers the model are ones the city can store."""
import re

import pytest

from app.ai_assistant.catalog import all_tools
from app.modules.permits import schema as permits
from app.modules.records import schema as records
from app.payments import schema as payments


def _described(tool_name, argument):
    tool, = [tool for tool in all_tools() if tool.name == tool_name]
    text = tool.parameters["properties"][argument]["description"].split(":", 1)[1]
    return set(re.findall(r"[a-z_]+", text)) - {"or", "none"}


def _stored(tables, constraint):
    allowed = re.search(constraint + r" CHECK \(\w+ IN \((.*?)\)\)", tables, re.DOTALL)
    assert allowed
    return set(re.findall(r"'(\w+)'", allowed[1]))


@pytest.mark.parametrize(("tool", "argument", "tables", "constraint"), [
    ("update_foia_request", "status", records.TABLES, "public_records_requests_status_allowed"),
    ("update_bill", "dispute_status", payments.TABLES, "municipal_bills_dispute_status_allowed"),
])
def test_a_tool_offers_every_status(tool, argument, tables, constraint):
    assert _described(tool, argument) == _stored(tables, constraint)


def test_the_permit_tool_offers_only_stored_statuses():
    assert _described("update_permit_status", "status") <= _stored(permits.TABLES, "permits_status_allowed")
