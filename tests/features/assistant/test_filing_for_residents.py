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


"""Who may use the staff assistant, and whose name is on what it files."""

import pytest

from tests.support.payments import make_permit, sql
from tests.support.platform import nothing_leaves_this_computer, outside_calls_blocked  # noqa: F401
from tests.support.platform import sign_up

pytestmark = pytest.mark.usefixtures("api_client")


@pytest.mark.parametrize("role", ["applicant", "read_only"])
@pytest.mark.parametrize("path", ["command", "command/stream"])
def test_residents_and_viewers_cannot_use_the_staff_assistant(role, path):
    assert sign_up(role).post(f"/api/ai/{path}", json={"prompt": "Hello"}).status_code == 403


@pytest.mark.parametrize(("permission", "channel"), [("complaints.manage", "oral"), ("complaints.submit", "written")])
def test_a_complaint_is_marked_by_who_filed_it(permission, channel):
    from app import ai_assistant

    user = sign_up("non_admin_staff", permission).user
    done, _ = ai_assistant._execute_tool("create_complaint", {"description": "Tall grass", "property_address": "1 Elm St", "complainant_name": "Pat"},
                                         {**user, "permissions": [permission]})
    assert done["ok"], done
    assert sql("SELECT intake_channel FROM complaints WHERE id = %s", done["complaint_id"])[0] == channel


def test_a_permit_belongs_to_the_person_who_asked_for_it(admin_client):
    from app import ai_assistant

    kind, use = sql("SELECT t.name, u.name FROM permits p JOIN permit_types t ON t.id = p.permit_type_id "
                    "JOIN permit_uses u ON u.id = p.permit_use_id WHERE p.id = %s", make_permit(admin_client, admin_client)["id"])
    user = sign_up("applicant").user
    done, _ = ai_assistant._execute_tool("create_permit", {"permit_type_name": kind, "permit_use_name": use, "applicant_name": "Pat", "property_address": "1 Elm St",
                                                          "description": "Fence"}, {**user, "permissions": ["permits.submit"]})
    assert done["ok"], done
    assert sql("SELECT applicant_user_id FROM permits WHERE property_address = '1 Elm St' ORDER BY id DESC LIMIT 1")[0] == user["id"]
