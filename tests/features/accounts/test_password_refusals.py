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


"""Which passwords and reset links are turned away, and what the person is told."""

import pytest

from tests.support.accounts import PASSWORD, browser, make_user, sign_in
from tests.support.payments import ok, sql


def link_for(user):
    from app.auth import session_queries
    from app.db import pool
    from app.sign_in.password_routes import PASSWORD_RESET_TTL

    with pool.connection() as conn:
        return session_queries.new_reset_token(conn, user["id"], user["email"], PASSWORD_RESET_TTL)


def use(token, password):
    return browser().post("/api/password-reset/confirm", json={"token": token, "new_password": password})


def refused(res, status, detail):
    assert (res.status_code, res.json()["detail"]) == (status, detail)


def test_nobody_changes_a_password_without_signing_in(api_client):
    res = browser().post("/api/change-password", json={"current_password": PASSWORD, "new_password": "Another-Long-Secret-7"})
    refused(res, 401, "Not authenticated")


def test_a_new_password_differs_from_the_current_one(api_client):
    client = sign_in(make_user()["username"])
    res = client.post("/api/change-password", json={"current_password": PASSWORD, "new_password": PASSWORD})
    refused(res, 400, "New password must differ from current password")


def test_a_disabled_account_is_sent_no_reset_link(api_client, sent_emails):
    user = make_user(is_active=False)
    ok(browser().post("/api/password-reset/request", json={"identifier": user["username"]}))
    assert sent_emails == []


def test_only_the_link_that_was_sent_works(api_client):
    link_for(make_user())
    refused(use("some-other-link", "Another-Long-Secret-7"), 400, "Invalid or expired password reset link")


@pytest.mark.parametrize("spoiled", ["used_at = now()", "expires_at = now() - interval '1 minute'"])
def test_a_dead_link_is_named_before_anything_about_the_password(api_client, spoiled):
    user = make_user()
    token = link_for(user)
    sql(f"UPDATE password_reset_tokens SET {spoiled} WHERE user_id = %s", user["id"])
    refused(use(token, "password123"), 400, "Invalid or expired password reset link")


def test_a_username_is_not_accepted_as_a_password(api_client):
    token = link_for(make_user(username="oakridge-clerk"))
    refused(use(token, "Oakridge-Clerk"), 400, "New password cannot be the same as your username")


def test_a_link_is_asked_for_before_it_is_looked_up(api_client):
    refused(use("   ", "Another-Long-Secret-7"), 400, "Reset token is required")


def test_eight_characters_are_enough_for_a_resident(api_client):
    ok(use(link_for(make_user()), "Zq7!mfRt"))
