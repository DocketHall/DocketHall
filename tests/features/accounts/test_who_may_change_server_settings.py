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


"""Who is told they may manage the server, what the support account looks like, and which record a change is filed under."""

import pytest
from fastapi import HTTPException

from tests.support.accounts import make_user, request_to, sign_in
from tests.support.payments import ok


def test_only_an_administrator_is_told_they_may_manage_the_server(api_client, monkeypatch):
    monkeypatch.setenv("MANAGED_HOSTING", "false")
    assert ok(sign_in(make_user("applicant")["username"]).get("/api/me"))["can_manage_infra"] is False
    assert ok(sign_in(make_user("admin")["username"]).get("/api/me"))["can_manage_infra"] is True


@pytest.mark.parametrize(("managed", "many_cities", "city", "support", "refusal"), [
    (False, False, "default", False, None),
    (False, False, "elmwood", False, None),
    (False, True, "default", False, None),
    (False, True, None, False, None),
    (False, True, "elmwood", False, "platform administrator"),
    (False, True, "elmwood", True, None),
    (True, False, "default", False, "hosting provider"),
    (True, False, "default", True, None),
])
def test_server_settings_belong_to_whoever_runs_the_server(monkeypatch, managed, many_cities, city, support, refusal):
    from app import tenancy
    from app.auth import sessions

    user = {"id": 0 if support else 1, "role": "admin", "is_platform_support": support}
    monkeypatch.setenv("MANAGED_HOSTING", "true" if managed else "false")
    monkeypatch.setattr(tenancy, "is_multi_tenant", lambda: many_cities)
    monkeypatch.setattr(tenancy, "get_current_tenant_slug", lambda: city)
    monkeypatch.setattr(sessions, "require_admin", lambda _request: user)

    if refusal is None:
        assert sessions.require_infra_admin(request_to()) is user
    else:
        with pytest.raises(HTTPException) as refused:
            sessions.require_infra_admin(request_to())
        assert refused.value.status_code == 403 and refusal in refused.value.detail


def test_the_support_account_is_shown_with_its_email_address(api_client, support_account):
    me = ok(sign_in(**support_account).get("/api/me"))
    assert me["email"] == support_account["username"]


@pytest.mark.parametrize(("user", "expected"), [(None, None), ({"id": 0}, None), ({"id": 1}, 1), ({"id": "7"}, None)])
def test_only_a_saved_account_has_a_number_to_file_a_record_under(user, expected):
    from app.auth.sessions import db_user_id

    assert db_user_id(user) == expected
