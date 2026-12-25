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
from tests.support.accounts import PASSWORD, make_user, sign_in, user_field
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
