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

"""What an account's owner is told by email."""

import pytest

from tests.support.accounts import PASSWORD, make_user, sign_in
from tests.support.mail import collect, to
from tests.support.payments import ok

NEW = "Another-Long-Secret-7"


@pytest.fixture()
def sent(api_client, monkeypatch):
    return collect(monkeypatch)


def changed(sent, user):
    return [m for m in to(sent, user["email"]) if m["subject"] == "[DocketHall] Your password was changed"]


def person():
    return make_user(email="jordan@example.com", first_name="Jordan", email_verified=True)


def test_changing_ones_own_password(sent):
    user = person()
    client = sign_in(user["username"])
    ok(client.post("/api/change-password", json={"current_password": PASSWORD, "new_password": NEW}))
    (mail,) = changed(sent, user)
    assert mail["body"].startswith("Hello Jordan,") and "by city staff" not in mail["body"]


def test_staff_resetting_it(admin_client, sent):
    user = person()
    ok(admin_client.post(f"/api/users/{user['id']}/reset-password"))
    (mail,) = changed(sent, user)
    assert "by city staff" in mail["body"]


def test_the_reset_link_greets_by_name_and_using_it_is_confirmed(anon_client, sent):
    user = person()
    ok(anon_client.post("/api/password-reset/request", json={"identifier": user["username"]}))
    (mail,) = to(sent, user["email"])
    assert mail["body"].startswith("Hello Jordan,")
    token = mail["body"].split("#reset=")[1].split()[0]
    ok(anon_client.post("/api/password-reset/confirm", json={"token": token, "new_password": NEW}))
    assert len(changed(sent, user)) == 1


def test_verification_greets_by_name_not_by_address(anon_client, sent):
    ok(anon_client.post("/api/register", json={
        "first_name": "Sam", "username": "sam.reed@example.com", "email": "sam.reed@example.com", "password": PASSWORD}), 201)
    (mail,) = to(sent, "sam.reed@example.com")
    assert mail["body"].startswith("Hello Sam,")


def test_a_password_change_of_an_account_that_is_gone_warns_nobody(api_app):
    from app.db import pool
    from app.sign_in.account_writes import tell_password_changed

    with pool.connection() as conn:
        tell_password_changed(conn, 999999)
