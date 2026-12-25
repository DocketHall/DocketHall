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


"""Changing your own password while signed in."""

import pytest

from tests.support.accounts import PASSWORD, browser, make_user, sign_in
from tests.support.payments import ok, sql

NEW = "Another-Long-Secret-7"


def change(client, current=PASSWORD, new=NEW):
    return client.post("/api/change-password", json={"current_password": current, "new_password": new})


def test_every_session_ends_and_this_browser_gets_a_new_one(api_client):
    from app.auth.config import SESSION_COOKIE

    user = make_user()
    here, elsewhere = sign_in(user["username"]), sign_in(user["username"])
    old = here.cookies[SESSION_COOKIE]
    ok(change(here))

    assert here.cookies[SESSION_COOKIE] != old
    assert ok(here.get("/api/me"))["username"] == user["username"]
    assert elsewhere.get("/api/me").status_code == 401
    copied = browser()
    copied.cookies.set(SESSION_COOKIE, old)
    assert copied.get("/api/me").status_code == 401
    assert browser().post("/api/login", json={"username": user["username"], "password": PASSWORD}).status_code == 401
    sign_in(user["username"], NEW)


def test_the_change_is_recorded(api_client):
    user = make_user()
    ok(change(sign_in(user["username"])))
    assert sql("SELECT count(*) FROM core_audit_log WHERE action = 'auth.password_changed' AND actor_username = %s", user["username"])[0] == 1


def test_guessing_the_current_password_locks_the_account(api_client, lockouts):
    client = sign_in(make_user()["username"])
    for _ in range(lockouts.login_tracker.max_failures):
        assert change(client, current="wrong").status_code == 400
    locked = change(client)  # the right password no longer helps
    assert locked.status_code == 429 and int(locked.headers["Retry-After"]) > 0


@pytest.fixture()
def came_from(monkeypatch, lockouts):
    """The address that requests come from."""
    address = ["198.51.100.7"]
    monkeypatch.setattr(lockouts, "get_client_ip", lambda _request: address[-1])
    return address.append


def confirmations(client, password):
    """Every request of a signed-in administrator that asks for the password, as the status it is answered with."""
    code = {"code": "000000", "password": password}
    return [
        client.post("/api/reauth", json={"password": password}).status_code,
        client.post("/api/auth/totp/enable", json=code).status_code,
        client.post("/api/auth/totp/disable", json=code).status_code,
        change(client, current=password).status_code,
    ]


def test_strangers_cannot_keep_someone_who_is_signed_in_from_confirming_the_password(api_client, lockouts, came_from):
    user = make_user("admin")
    client = sign_in(user["username"])
    client.cookies.delete("cg_device", path="/api")  # the session is enough
    for n in range(lockouts.login_tracker.account_max_failures):
        lockouts.login_tracker.record_failure(user["username"], f"203.0.113.{n}")
    assert browser().post("/api/login", json={"username": user["username"], "password": PASSWORD}).status_code == 429
    assert 429 not in confirmations(client, "wrong")
    ok(change(client))


def test_a_session_cannot_guess_the_password_from_many_addresses(api_client, lockouts, came_from):
    name = make_user("admin")["username"]
    client, other = sign_in(name), sign_in(name)
    for n in range(lockouts.login_tracker.max_failures):
        came_from(f"203.0.113.{n}")
        assert change(client, current="wrong").status_code == 400
    came_from("203.0.113.200")
    assert confirmations(client, PASSWORD) == [429] * 4
    ok(change(other))  # its owner, signed in elsewhere, can still end that session


def test_a_successful_change_forgets_earlier_mistakes(api_client, lockouts):
    client = sign_in(make_user()["username"])
    almost = lockouts.login_tracker.max_failures - 1
    for _ in range(almost):
        assert change(client, current="wrong").status_code == 400
    ok(change(client))
    for _ in range(almost):
        assert change(client, current="wrong", new=PASSWORD).status_code == 400
    ok(change(client, current=NEW, new=PASSWORD))


@pytest.mark.parametrize("current", ["wrong", ""])
def test_the_current_password_is_required(api_client, current):
    client = sign_in(make_user()["username"])
    assert change(client, current=current).status_code == 400
    ok(change(client))


def test_a_visitor_to_the_public_demo_cannot_change_its_password(api_client, monkeypatch):
    user = make_user()
    client = sign_in(user["username"])
    monkeypatch.setenv("DEMO_MODE", "true")
    assert change(client).status_code == 403
    sign_in(user["username"], PASSWORD)
