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

"""Who is turned away before the staff assistant does anything."""

import pytest

from tests.support.integrations import staff
from tests.support.payments import ok

ASKING = [("/api/ai/command/stream", {"prompt": "Hello"}), ("/api/ai/confirm", {"pending_actions": [{"tool": "create_page", "confirm_token": "token-1234567890"}]})]


def test_someone_not_signed_in_is_asked_to_sign_in(anon_client):
    res = anon_client.get("/api/ai/status")
    assert (res.status_code, res.json()["detail"]) == (401, "Not authenticated")


@pytest.mark.parametrize(("path", "body"), ASKING)
def test_nothing_is_asked_or_confirmed_while_the_assistant_is_off(admin_client, path, body):
    ok(admin_client.patch("/api/modules/admin/ai_assistant", json={"enabled": False}))
    res = admin_client.post(path, json=body)
    assert res.status_code == 403, res.text
    assert res.json()["detail"] == "AI Admin Assistant module is disabled. Enable it in Manage Modules."


def test_a_council_member_gets_only_the_tools_of_their_permissions(admin_client):
    """What the member may propose is there. What only staff may change is not."""
    from app.ai_assistant.catalog import allowed_tools_for_user
    from app.auth.roles import effective_permissions

    ok(admin_client.patch("/api/modules/admin/ai_assistant", json={"enabled": True}))
    assert staff(role="council_member").get("/api/ai/status").status_code == 403
    assert ok(staff("assistant.use", role="council_member").get("/api/ai/status"))["enabled"] is True
    member = {"id": 1, "username": "member", "role": "council_member", "permissions": effective_permissions("council_member", ["assistant.use"])}
    offered = {tool["name"] for tool in allowed_tools_for_user(member)}
    assert {"search_agendas", "propose_agenda_item"} <= offered
    assert not offered & {"create_agenda", "finalize_agenda", "update_agenda_item", "create_utility_bill", "list_utility_bills"}
