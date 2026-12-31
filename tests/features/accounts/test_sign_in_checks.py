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


"""Smaller checks on the way in: disabled accounts, unfinished two-factor setup, support codes and cookie settings."""

import importlib.util

import pytest
from fastapi import HTTPException

from tests.support.accounts import PASSWORD, browser, make_user, request_to, sign_in


def test_guessing_at_a_disabled_account_is_counted(api_client, lockouts):
    user = make_user(is_active=False)
    body = {"username": user["username"], "password": PASSWORD}
    for _ in range(lockouts.login_tracker.max_failures):
        assert browser().post("/api/login", json=body).status_code == 401
    assert browser().post("/api/login", json=body).status_code == 429


def test_two_factor_that_was_never_turned_on_is_not_asked_for(api_client):
    from app.credentials.crypto import encrypt_secret

    sign_in(make_user("admin", totp_secret=encrypt_secret("JBSWY3DPEHPK3PXP"), totp_enabled=False)["username"])


def test_a_disabled_account_cannot_confirm_its_password(api_client):
    from app.sign_in.attempts import confirm_password

    user = make_user(is_active=False)
    with pytest.raises(HTTPException) as refused:
        confirm_password(user, PASSWORD, request_to())
    assert refused.value.status_code == 401


def test_a_demo_has_only_its_listed_roles(api_client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    res = browser().post("/api/demo-login", json={"role": "mayor"})
    assert (res.status_code, res.json()["detail"]) == (400, "Invalid demo role")


def test_asking_for_the_support_code_uses_up_no_tries(api_client, monkeypatch):
    from app.sign_in.attempts import check_support_code

    monkeypatch.setenv("PLATFORM_SUPPORT_TOTP_SECRET", "JBSWY3DPEHPK3PXP")
    for _ in range(25):
        with pytest.raises(HTTPException) as asked:
            check_support_code("")
        assert asked.value.status_code == 401


def test_codes_are_not_counted_when_the_support_account_has_none(api_client, monkeypatch):
    from app.sign_in.attempts import check_support_code

    monkeypatch.delenv("PLATFORM_SUPPORT_TOTP_SECRET", raising=False)
    for _ in range(25):
        check_support_code("123456")


@pytest.mark.parametrize(("setting", "address", "secure"), [
    ("true", "http://city.example", True),
    ("false", "https://city.example", False),
    (None, "https://city.example", True),
    (None, "http://city.example", False),
])
def test_cookies_are_for_https_as_set_or_as_the_address_says(monkeypatch, setting, address, secure):
    from app.auth import config

    if setting is None:
        monkeypatch.delenv("COOKIE_SECURE", raising=False)
    else:
        monkeypatch.setenv("COOKIE_SECURE", setting)
    monkeypatch.setenv("APP_BASE_URL", address)
    # A second copy, read now, so that the settings the running app holds stay as they are.
    spec = importlib.util.spec_from_file_location("app.auth._config_read_again", config.__file__)
    again = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(again)
    assert again.COOKIE_SECURE is secure
    # Browsers refuse a cookie of this name that a page on another city's subdomain sets.
    assert again.host_cookie("cg_session") == again.SESSION_COOKIE == ("__Host-cg_session" if secure else "cg_session")
    assert again.host_cookie("state") == ("__Host-state" if secure else "state")


@pytest.mark.parametrize("secure", [True, False])
def test_cookies_are_cleared_as_they_were_set(monkeypatch, secure):
    """A browser ignores an answer that clears a __Host- cookie without Secure, and the person stays signed in."""
    from fastapi import Response

    from app.sign_in import sso
    from app.sign_in import session_cookie, session_routes

    for module in (sso, session_cookie, session_routes):
        monkeypatch.setattr(module, "COOKIE_SECURE", secure)
    signed_in, signed_out = Response(), Response()
    session_cookie.set_session_cookie(signed_in, "token")
    session_routes.logout(request_to(), signed_out)
    for answer in (signed_in, signed_out, sso._o365_redirect("/")):
        parts = answer.headers["set-cookie"].split("; ")
        assert ("Secure" in parts) is secure
        assert "Path=/" in parts and not [p for p in parts if p.startswith("Domain")]
