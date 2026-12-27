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
"""Once an account has another email address, the old one opens nothing: no sign-in, no reset link, no new account."""

import pytest

from tests.support.accounts import PASSWORD, make_user, sign_in
from tests.support.mail import collect, to
from tests.support.payments import ok, sql

OLD, NEW = "pat@old.example", "pat@new.example"


@pytest.fixture()
def sent(api_client, monkeypatch):
    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    return collect(monkeypatch)


def person(username=OLD):
    user = make_user("applicant", email=OLD, email_verified=True)
    sql("UPDATE users SET username = %s WHERE id = %s", username, user["id"])
    return {**user, "username": username}


def try_to_sign_in(client, name):
    return client.post("/api/login", json={"username": name, "password": PASSWORD})


def change(how, admin_client, user, email=NEW):
    if how == "staff":
        return admin_client.patch(f"/api/users/{user['id']}", json={"email": email})
    return sign_in(user["username"]).put("/api/my-account/profile", json={"email": email})


def register(client, email, **more):
    return client.post("/api/register", json={"first_name": "Sam", "email": email, "password": "Another-Long-Secret-7", **more})


@pytest.mark.parametrize("how", ["staff", "themselves"])
@pytest.mark.parametrize("username", [OLD, "pat.reed"])
def test_only_the_new_address_signs_in_and_gets_a_reset_link(admin_client, anon_client, sent, how, username):
    user = person(username)
    assert ok(try_to_sign_in(anon_client, OLD.upper()))["username"] == username
    ok(change(how, admin_client, user))
    refused = try_to_sign_in(anon_client, OLD)
    assert (refused.status_code, refused.json()["detail"]) == (401, "Invalid username or password")
    assert ok(try_to_sign_in(anon_client, NEW.upper()))["username"] == username
    assert try_to_sign_in(anon_client, "pat.reed").status_code == (401 if username == OLD else 200)

    sent.clear()
    answers = [ok(anon_client.post("/api/password-reset/request", json={"identifier": name})) for name in (OLD, NEW)]
    assert answers[0] == answers[1], "the page does not say which names exist"
    assert [m["to"] for m in sent] == [[NEW]]


def test_the_old_address_does_not_become_free(admin_client, anon_client, sent):
    """The city's records name its owner by it, so whoever got it would read them."""
    user, other = person(), make_user("applicant")
    ok(change("themselves", admin_client, user))
    for refused in (
        register(anon_client, OLD.upper()), register(anon_client, OLD, username="pat.two"),
        admin_client.post("/api/users", json={"username": "", "email": OLD, "role": "read_only"}),
        change("staff", admin_client, other, OLD), change("themselves", admin_client, other, OLD.upper()),
    ):
        assert refused.status_code == 409 and "mail address is already" in refused.json()["detail"], refused.text
    ok(change("themselves", admin_client, {**user, "username": NEW}, OLD))  # its owner may have it back
    assert ok(try_to_sign_in(anon_client, OLD))["username"] == OLD


def test_an_address_that_was_nobodys_username_is_free_again(admin_client, anon_client, sent):
    ok(change("staff", admin_client, person("pat.reed")))
    ok(register(anon_client, OLD), 201)


def test_what_the_person_sent_in_stays_theirs(admin_client, sent):
    """Records name them by the username, which stays."""
    user = person()
    before = ok(sign_in(OLD).get("/api/me"))
    ok(change("staff", admin_client, user))
    after = ok(sign_in(NEW).get("/api/me"))
    assert (after["id"], after["username"]) == (before["id"], OLD)


def test_an_account_left_without_an_address_still_signs_in_with_its_username(admin_client, anon_client, sent):
    """It has no other name, and without an address nobody gets a reset link for it."""
    user = person()
    ok(change("staff", admin_client, user, ""))
    ok(try_to_sign_in(anon_client, OLD))
    [warned] = [m for m in to(sent, OLD) if "address was changed" in m["subject"]]
    assert "The name that signs in stays the same." in warned["body"]
    sent.clear()
    ok(anon_client.post("/api/password-reset/request", json={"identifier": OLD}))
    assert sent == []


@pytest.mark.parametrize(("username", "name"), [(OLD, NEW), ("pat.reed", "pat.reed")])
def test_the_emails_say_which_name_signs_in(admin_client, sent, username, name):
    user = person(username)
    ok(change("staff", admin_client, user))
    [warned] = to(sent, OLD)
    assert "This address does not sign in any more." in warned["body"]
    ok(admin_client.post(f"/api/users/{user['id']}/send-verification-email"))
    [asked] = to(sent, NEW)
    assert f"sign in as {name}, and choose Confirm" in asked["body"]


def test_a_username_that_is_an_address_is_the_accounts_own(admin_client, anon_client):
    new = {"username": OLD, "role": "read_only"}
    refused = admin_client.post("/api/users", json={**new, "email": NEW})
    assert refused.status_code == 400 and "the account's own address" in refused.text
    made = ok(admin_client.post("/api/users", json={**new, "email": OLD.upper()}), 201)
    assert (made["username"], made["email"].lower()) == (OLD, OLD)
