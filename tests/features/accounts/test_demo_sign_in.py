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


"""The one-click sign-in of the public demo."""

from tests.support.accounts import browser, make_user, user_field
from tests.support.payments import ok, sql


def demo_sign_in(role):
    return browser().post("/api/demo-login", json={"role": role})


def test_a_real_site_has_no_one_click_sign_in(api_client, monkeypatch):
    monkeypatch.delenv("DEMO_MODE", raising=False)
    assert demo_sign_in("admin").status_code == 404
    assert sql("SELECT count(*) FROM users WHERE username = 'demo_admin'")[0] == 0


def test_signing_in_to_a_demo_role_again_changes_only_that_account(api_client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    other = make_user("admin_staff")
    for _ in range(2):  # the first makes the account, the second finds it
        ok(demo_sign_in("resident"))
    assert user_field(other["id"], "role") == "admin_staff"
    assert user_field(other["id"], "last_login_at") is None
