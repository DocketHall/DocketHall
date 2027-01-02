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

"""What each role may do, and the check that guards a route."""

import pytest
from app.auth import roles as auth_roles, sessions as auth_sessions
from app.refusals import Refusal


def test_only_administrators_hold_every_permission():
    assert auth_roles.effective_permissions("admin") == ["*"]
    for role in auth_roles.ROLE_PRESET_PERMISSIONS:
        if role != "admin":
            assert "*" not in auth_roles.effective_permissions(role), role


@pytest.mark.parametrize(("role", "permissions"), [
    ("applicant", ["complaints.log", "complaints.submit", "permits.submit"]),
    ("read_only", ["complaints.log"]),
    ("no_such_role", []),
])
def test_a_role_grants_only_its_preset(role, permissions):
    assert auth_roles.effective_permissions(role) == permissions


def test_extra_grants_are_added_to_the_role_and_blank_ones_ignored():
    assert auth_roles.effective_permissions("read_only", [" permits.manage ", "", "  "]) == ["complaints.log", "permits.manage"]


def test_whoever_may_propose_agenda_items_may_read_agendas():
    assert "agendas.view" in auth_roles.effective_permissions("read_only", ["agendas.submit"])


def test_a_permission_is_matched_exactly():
    user = {"permissions": ["permits.submit"]}
    assert auth_roles.has_permission(user, "permits.submit")
    assert not auth_roles.has_permission(user, "permits.manage")
    assert auth_roles.has_permission({"permissions": ["*"]}, "permits.manage")
    assert not auth_roles.has_permission({"permissions": None}, "permits.manage")


@pytest.mark.parametrize(("user", "status"), [(None, 401), ({"permissions": ["records.view"]}, 403)])
def test_a_guarded_route_refuses(monkeypatch, user, status):
    monkeypatch.setattr(auth_sessions, "current_user", lambda _request: user)
    with pytest.raises(Refusal) as refused:
        auth_sessions.require_permission("records.manage", "settings.manage")(object())
    assert refused.value.status_code == status


def test_any_one_of_the_permissions_opens_a_guarded_route(monkeypatch):
    user = {"permissions": ["settings.manage"]}
    monkeypatch.setattr(auth_sessions, "current_user", lambda _request: user)
    assert auth_sessions.require_permission("records.manage", "settings.manage")(object()) is user


@pytest.mark.parametrize(("user", "status"), [
    (None, 401),
    ({"permissions": ["records.manage"]}, 403),
    ({"permissions": ["settings.manage"]}, 403),
])
def test_a_route_requiring_every_permission_refuses_anyone_missing_one(monkeypatch, user, status):
    monkeypatch.setattr(auth_sessions, "current_user", lambda _request: user)
    with pytest.raises(Refusal) as refused:
        auth_sessions.require_all_permissions("records.manage", "settings.manage")(object())
    assert refused.value.status_code == status


def test_holding_every_required_permission_opens_the_route(monkeypatch):
    user = {"permissions": ["records.manage", "settings.manage"]}
    monkeypatch.setattr(auth_sessions, "current_user", lambda _request: user)
    assert auth_sessions.require_all_permissions("records.manage", "settings.manage")(object()) is user


@pytest.mark.parametrize(("role", "extra", "staff_work", "workspace", "as_resident"), [
    ("admin", [], True, True, False),
    ("admin_staff", [], True, True, False),
    ("non_admin_staff", [], False, True, True),
    ("non_admin_staff", ["permits.manage"], True, True, False),
    ("applicant", ["permits.manage"], False, False, True),
    ("read_only", ["permits.manage"], False, False, False),
    ("council_member", ["permits.manage"], False, True, True),
])
def test_what_the_browser_is_told_of_an_account(role, extra, staff_work, workspace, as_resident):
    """The browser never looks at the name of a role."""
    user = {"role": role, "permissions": auth_roles.effective_permissions(role, extra)}
    assert auth_roles.does_staff_work(user) is staff_work
    assert auth_roles.has_workspace(user) is workspace
    assert auth_roles.browses_as_resident(user) is as_resident


@pytest.mark.parametrize(("role", "extra", "has_it"), [
    ("admin", [], True), ("admin_staff", [], True), ("non_admin_staff", [], False), ("non_admin_staff", ["permits.manage"], True),
    ("council_member", ["permits.manage"], False), ("council_member", ["assistant.use"], True),
    ("applicant", ["assistant.use"], False), ("read_only", ["assistant.use"], False),
])
def test_who_gets_the_staff_assistant(role, extra, has_it):
    assert auth_roles.uses_staff_assistant({"role": role, "permissions": auth_roles.effective_permissions(role, extra)}) is has_it


def test_a_session_says_what_the_browser_needs(admin_client, applicant_client):
    for client, workspace, length in ((admin_client, True, 12), (applicant_client, False, 8)):
        me = client.get("/api/me").json()
        assert (me["has_workspace"], me["browses_as_resident"], me["min_password_length"]) == (workspace, not workspace, length)
        assert ("*" in me["permissions"]) is workspace  # only an administrator holds it
