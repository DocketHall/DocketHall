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

"""Which passwords and authenticator codes are accepted."""

import base64
import hashlib
import time

import pytest
from fastapi import HTTPException

from app.auth import passwords, two_factor
from tests.support.accounts import PASSWORD, browser, make_user, sign_in, user_field
from tests.support.payments import ok

SECRET = base64.b32encode(b"an-authenticator-key").decode()


@pytest.mark.parametrize(("password", "role"), [("Qz7-vbn!", "applicant"), ("Qz7-vbn!Kd2#", "admin_staff")])
def test_a_password_of_exactly_the_shortest_length_is_accepted(password, role):
    passwords.validate_password_strength(password, "pat", role=role)


def test_a_password_may_not_be_the_username():
    with pytest.raises(HTTPException) as refused:
        passwords.validate_password_strength(" Pat.Example ", "pat.example")
    assert "username" in refused.value.detail


def stored_as(password, algorithm="pbkdf2_sha256"):
    """A stored hash made by hand, for what hash_password would not produce."""
    salt = b"0123456789abcdef"
    key = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 1000)
    return f"{algorithm}$1000${base64.b64encode(salt).decode()}${base64.b64encode(key).decode()}"


@pytest.mark.parametrize("password", ["", "x" * 1025])
def test_an_empty_or_overlong_password_never_matches(password):
    assert passwords.verify_password(password, stored_as(password)) is False


def test_a_hash_of_another_kind_never_matches():
    assert passwords.verify_password(PASSWORD, stored_as(PASSWORD)) is True
    assert passwords.verify_password(PASSWORD, stored_as(PASSWORD, "scrypt")) is False


def test_an_account_with_no_secret_accepts_no_code():
    code = two_factor._totp_code("", int(time.time()) // 30)
    assert two_factor.verify_totp_step("", code) is None


def test_digits_from_another_alphabet_are_just_a_wrong_code():
    assert two_factor.verify_totp_step(SECRET, "\uff11\uff12\uff13\uff14\uff15\uff16") is None


def test_two_factor_is_turned_on_only_after_setup_and_with_a_right_code(api_client):
    user = make_user("admin")
    client = sign_in(user["username"])

    def enable(code):
        return client.post("/api/auth/totp/enable", json={"code": code, "password": PASSWORD})

    early = enable("000000")
    assert early.status_code == 400 and "setup" in early.json()["detail"]

    secret = ok(client.post("/api/auth/totp/setup"))["secret"]
    step = int(time.time()) // 30
    near = {two_factor._totp_code(secret, step + offset) for offset in range(-2, 3)}
    wrong = next(code for code in (f"{n:06d}" for n in range(10)) if code not in near)
    assert enable(wrong).status_code == 400
    assert user_field(user["id"], "totp_enabled") is False


def test_reauth_and_totp_disable_only_lock_the_signed_in_account(api_client):
    from app.credentials.crypto import encrypt_secret
    from tests.support.payments import sql

    other = make_user("admin")
    target = make_user("admin")
    # Put matching password_hash on an earlier-id active user with different TOTP state.
    sql("UPDATE users SET password_hash = %s, totp_enabled = TRUE, totp_secret = %s WHERE id = %s",
        target["password_hash"], encrypt_secret(SECRET), other["id"])
    assert other["id"] < target["id"]

    client = sign_in(target["username"])
    res = client.post("/api/reauth", json={"password": PASSWORD})
    assert res.status_code == 200, res.text
    assert res.json()["reauthenticated"] is True

    # For disable_totp, give target its own secret and verify it uses target's secret, not other's.
    other_secret = base64.b32encode(b"another-authenticator-key").decode()
    sql("UPDATE users SET totp_secret = %s WHERE id = %s", encrypt_secret(other_secret), other["id"])
    sql("UPDATE users SET totp_enabled = TRUE, totp_secret = %s WHERE id = %s", encrypt_secret(SECRET), target["id"])
    code = two_factor._totp_code(SECRET, int(time.time()) // 30)
    disabled = client.post("/api/auth/totp/disable", json={"password": PASSWORD, "code": code})
    assert disabled.status_code == 200, disabled.text
    assert user_field(target["id"], "totp_enabled") is False
    assert user_field(other["id"], "totp_enabled") is True


def test_staff_turn_on_their_own_two_factor_and_residents_are_not_offered_it(api_client):
    clerk, resident = make_user("admin_staff"), make_user()
    client = sign_in(clerk["username"])
    assert ok(client.get("/api/me"))["totp_enabled"] is False
    secret = ok(client.post("/api/auth/totp/setup"))["secret"]
    code = two_factor._totp_code(secret, int(time.time()) // 30)
    ok(client.post("/api/auth/totp/enable", json={"code": code, "password": PASSWORD}))
    assert ok(client.get("/api/me"))["totp_enabled"] is True
    from app.auth.sessions import SESSION_COOKIE
    from tests.support.accounts import browser

    refused = browser().post("/api/login", json={"username": clerk["username"], "password": PASSWORD})
    assert refused.status_code == 401 and SESSION_COOKIE not in refused.cookies
    assert sign_in(resident["username"]).post("/api/auth/totp/setup").status_code == 403


def test_someone_who_left_the_staff_can_still_turn_two_factor_off(api_client):
    from app.credentials.crypto import encrypt_secret
    from tests.support.payments import sql

    user = make_user()
    client = sign_in(user["username"])
    sql("UPDATE users SET totp_enabled = TRUE, totp_secret = %s WHERE id = %s", encrypt_secret(SECRET), user["id"])
    code = two_factor._totp_code(SECRET, int(time.time()) // 30)
    ok(client.post("/api/auth/totp/disable", json={"password": PASSWORD, "code": code}))
    assert user_field(user["id"], "totp_enabled") is False


def _confirm(client, _user):
    return client.post("/api/reauth", json={"password": PASSWORD})


def _turn_on_two_factor(client, _user):
    secret = ok(client.post("/api/auth/totp/setup"))["secret"]
    return client.post("/api/auth/totp/enable", json={"code": two_factor._totp_code(secret, int(time.time()) // 30), "password": PASSWORD})


def _turn_off_two_factor(client, user):
    from app.credentials.crypto import encrypt_secret
    from tests.support.payments import sql

    sql("UPDATE users SET totp_enabled = TRUE, totp_secret = %s WHERE id = %s", encrypt_secret(SECRET), user["id"])
    return client.post("/api/auth/totp/disable", json={"code": two_factor._totp_code(SECRET, int(time.time()) // 30), "password": PASSWORD})


@pytest.mark.parametrize("get_it_right", [_confirm, _turn_on_two_factor, _turn_off_two_factor])
def test_the_right_password_forgets_earlier_mistakes(api_client, lockouts, get_it_right):
    user = make_user("admin")
    client = sign_in(user["username"])

    def almost_too_many():
        return {client.post("/api/reauth", json={"password": "wrong"}).status_code for _ in range(lockouts.login_tracker.max_failures - 1)}

    assert almost_too_many() == {401}
    ok(get_it_right(client, user))
    assert almost_too_many() == {401}, "Those before count no more"


@pytest.mark.parametrize("support", [False, True])
def test_signing_in_forgets_earlier_mistakes(api_client, lockouts, support_account, support):
    account = support_account if support else {"username": make_user()["username"], "password": PASSWORD}

    def almost_too_many():
        wrong = {**account, "password": "wrong"}
        return {browser().post("/api/login", json=wrong).status_code for _ in range(lockouts.login_tracker.max_failures - 1)}

    assert almost_too_many() == {401}
    ok(browser().post("/api/login", json=account))
    assert almost_too_many() == {401}, "Those before count no more"


def test_support_confirming_its_password_forgets_earlier_mistakes(api_client, lockouts, support_account):
    client = browser()
    ok(client.post("/api/login", json=support_account))

    def almost_too_many():
        return {client.post("/api/reauth", json={"password": "wrong"}).status_code for _ in range(lockouts.login_tracker.max_failures - 1)}

    assert almost_too_many() == {401}
    ok(client.post("/api/reauth", json={"password": support_account["password"]}))
    assert almost_too_many() == {401}, "Those before count no more"


@pytest.mark.parametrize("username", ["two words", "a<b>c"])
def test_a_plain_username_is_needed_also_without_an_address(anon_client, username):
    refused = anon_client.post("/api/register", json={"first_name": "Pat", "username": username, "password": PASSWORD})
    assert refused.status_code == 400 and "Username" in refused.text


def test_a_stolen_session_cannot_guess_the_password_from_many_addresses(api_client, lockouts, monkeypatch):
    user = make_user()
    stolen, owner = sign_in(user["username"]), sign_in(user["username"])
    guesses = lockouts.login_tracker.max_failures

    def confirm(client, address, password):
        monkeypatch.setattr(lockouts, "get_client_ip", lambda _request: f"203.0.113.{address}")
        return client.post("/api/reauth", json={"password": password}).status_code

    assert {confirm(stolen, n, "wrong") for n in range(guesses)} == {401}
    assert confirm(stolen, guesses, PASSWORD) == 429
    assert confirm(owner, 200, PASSWORD) == 200
