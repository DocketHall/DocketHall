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

"""Requests that need a utility account and its bills take the account first, so they cannot block each other forever."""
"""An administrator can send someone the link that confirms their email address."""

import re

import pytest

from tests.support.accounts import make_user, sign_in
from tests.support.payments import ok, sql


@pytest.fixture()
def sent(monkeypatch):
    monkeypatch.setenv("APP_BASE_URL", "https://city.example.com")
    mail = []
    monkeypatch.setattr("app.messages.mail.send_direct_email", lambda to, subject, body, *a, **k: mail.append((to, body, k)))
    return mail


@pytest.fixture()
def person(api_client):
    user = make_user()
    sql("UPDATE users SET email_verified = FALSE WHERE id = %s", user["id"])
    return user


def _send(admin, user):
    return admin.post(f"/api/users/{user['id']}/send-verification-email")


def test_the_link_confirms_the_address_of_that_person(admin_client, person, sent):
    assert ok(_send(admin_client, person))["already_verified"] is False
    (to, body, more), = sent
    assert to == [person["email"]]
    token = re.search(r"verify_email=([\w.%-]+)", f"{body} {more}")[1]
    client = sign_in(person["username"])
    ok(client.post("/api/email-verification/confirm", json={"token": token}))
    assert sql("SELECT email_verified FROM users WHERE id = %s", person["id"]) == (True,)
    assert ok(_send(admin_client, person))["already_verified"] is True
    assert len(sent) == 1


@pytest.mark.parametrize("change", ["is_active = FALSE", "email = ''"])
def test_no_link_goes_to_someone_who_cannot_use_it(admin_client, person, sent, change):
    sql(f"UPDATE users SET {change} WHERE id = %s", person["id"])
    assert _send(admin_client, person).status_code == 400
    assert sent == []


def test_a_link_needs_a_known_person_and_a_known_site_address(person, sent, monkeypatch):
    admin = sign_in(make_user("admin")["username"])  # the first administrator still has a password that must be changed
    assert _send(admin, {"id": 999999}).status_code == 404
    monkeypatch.delenv("APP_BASE_URL")
    monkeypatch.setenv("DOCKETHALL_TEST_PG", "")  # which lets the test client's own address pass
    assert _send(admin, person).status_code == 400
    assert sent == []
