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
from app import auth
from fastapi import HTTPException


def test_only_administrators_hold_every_permission():
    assert auth.effective_permissions("admin") == ["*"]
    for role in auth.ROLE_PRESET_PERMISSIONS:
        if role != "admin":
            assert "*" not in auth.effective_permissions(role), role


@pytest.mark.parametrize(("role", "permissions"), [
    ("applicant", ["complaints.log", "complaints.submit", "permits.submit"]),
    ("read_only", ["complaints.log"]),
    ("no_such_role", []),
])
def test_a_role_grants_only_its_preset(role, permissions):
    assert auth.effective_permissions(role) == permissions


def test_extra_grants_are_added_to_the_role_and_blank_ones_ignored():
    assert auth.effective_permissions("read_only", [" permits.manage ", "", "  "]) == ["complaints.log", "permits.manage"]


def test_whoever_may_propose_agenda_items_may_read_agendas():
    assert "agendas.view" in auth.effective_permissions("read_only", ["agendas.submit"])


def test_a_permission_is_matched_exactly():
    user = {"permissions": ["permits.submit"]}
    assert auth.has_permission(user, "permits.submit")
    assert not auth.has_permission(user, "permits.manage")
    assert auth.has_permission({"permissions": ["*"]}, "permits.manage")
    assert not auth.has_permission({"permissions": None}, "permits.manage")


@pytest.mark.parametrize(("user", "status"), [(None, 401), ({"permissions": ["records.view"]}, 403)])
def test_a_guarded_route_refuses(monkeypatch, user, status):
    monkeypatch.setattr(auth, "current_user", lambda _request: user)
    with pytest.raises(HTTPException) as refused:
        auth.require_permission("records.manage", "settings.manage")(object())
    assert refused.value.status_code == status


def test_any_one_of_the_permissions_opens_a_guarded_route(monkeypatch):
    user = {"permissions": ["settings.manage"]}
    monkeypatch.setattr(auth, "current_user", lambda _request: user)
    assert auth.require_permission("records.manage", "settings.manage")(object()) is user
