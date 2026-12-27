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


"""Changing user accounts through the assistant."""

import pytest

from tests.support.assistant import ADMIN, done, refused, sql, while_uncommitted

pytestmark = pytest.mark.usefixtures("admin_client")


def add_user(username, role="non_admin_staff", permissions="[]"):
    return sql(
        "INSERT INTO users (username, email, password_hash, role, permissions) VALUES (%s, %s, 'x', %s, %s::jsonb) RETURNING id",
        username, f"{username}@example.com", role, permissions,
    )[0][0]


def account(username):
    return sql("SELECT role, is_active FROM users WHERE username = %s", username)[0]


@pytest.mark.parametrize("role", ["admin", "superuser"])
def test_the_assistant_cannot_make_an_administrator_or_an_unknown_role(role):
    add_user("pat")
    assert "role: Input should be" in refused("update_user_role", username="pat", role=role)
    assert account("pat") == ("non_admin_staff", True)


def test_a_new_role_drops_the_extra_permissions_and_is_in_the_audit_log():
    add_user("pat", permissions='["records.manage"]')
    assert done("update_user_role", username="pat", role="non_admin_staff")["role"] == "non_admin_staff"
    assert sql("SELECT permissions FROM users WHERE username = 'pat'") == [(["records.manage"],)]
    assert done("update_user_role", username="pat", role="council_member")["role"] == "council_member"
    assert sql("SELECT permissions FROM users WHERE username = 'pat'") == [([],)]
    assert sql("SELECT actor_username FROM core_audit_log WHERE action = 'user.updated'") == [("admin",)] * 2


def test_disabling_an_account_signs_it_out():
    uid = add_user("pat")
    sql("INSERT INTO sessions (token_hash, user_id, expires_at) VALUES ('t', %s, now() + interval '1 day')", uid)
    sql("INSERT INTO password_reset_tokens (token_hash, user_id, expires_at) VALUES ('r', %s, now() + interval '1 day')", uid)
    done("update_user_role", username="pat", is_active=False)
    assert account("pat") == ("non_admin_staff", False)
    assert sql("SELECT 1 FROM sessions WHERE user_id = %s UNION ALL SELECT 1 FROM password_reset_tokens WHERE user_id = %s", uid, uid) == []


def test_administrators_cannot_lock_themselves_out():
    assert "your own" in refused("update_user_role", username="admin", role="read_only")
    assert "your own" in refused("update_user_role", username="admin", is_active=False)
    add_user("second", "admin")
    assert "Cannot change admin role" in refused("update_user_role", username="second", role="read_only")
    support = {**ADMIN, "id": 0, "username": "support"}
    done("update_user_role", support, username="second", is_active=False)
    assert "last active administrator" in refused("update_user_role", support, username="admin", is_active=False)
    assert account("admin") == ("admin", True)


def test_two_administrators_disabled_at_the_same_moment_leave_one():
    second = add_user("second", "admin")
    error = while_uncommitted(
        "UPDATE users SET is_active = FALSE WHERE id = %s", (second,),
        lambda: refused("update_user_role", {**ADMIN, "id": 0}, username="admin", is_active=False),
    )
    assert "last active administrator" in error and account("admin") == ("admin", True)


def test_a_user_just_made_an_administrator_keeps_that_role():
    uid = add_user("pat")
    error = while_uncommitted(
        "UPDATE users SET role = 'admin' WHERE id = %s", (uid,),
        lambda: refused("update_user_role", username="pat", role="read_only"),
    )
    assert "Cannot change admin role" in error and account("pat") == ("admin", True)


def test_unknown_users_and_empty_changes_are_refused():
    add_user("pat")
    assert "not found" in refused("update_user_role", username="nobody", role="read_only")
    assert "No fields" in refused("update_user_role", username="pat")
    assert "pat" in [u["username"] for u in done("list_users")["users"]]
