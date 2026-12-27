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


"""The assistant can only have form answers forwarded to real email addresses."""

from tests.support.payments import ok, sql
from tests.support.questions import agree


def test_forwarding_addresses_are_checked(admin_client):
    from app import ai_assistant

    admin = {"id": 1, "username": "admin", "role": "admin", "permissions": ["*"]}
    form = ok(agree(admin_client, "POST", "/api/forms", json={"title": "Survey", "fields": [{"label": "Note"}]}), 201)["id"]

    def forward_to(addresses):
        res = ai_assistant.execute_tool("update_form", {"form_id": form, "forward_emails": addresses}, admin)[0]
        return res["ok"], sql("SELECT forward_emails FROM city_forms WHERE id = %s", form)[0]

    assert forward_to("clerk@example.com, broken@") == (False, "")
    assert forward_to(", ".join(f"clerk{n}@example.com" for n in range(11))) == (False, "")
    assert forward_to("clerk@example.com,chief@example.com") == (True, "clerk@example.com, chief@example.com")
