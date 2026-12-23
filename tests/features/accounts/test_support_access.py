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


"""The hosting provider's support account and its signed sessions."""

import importlib.util

import pytest

from tests.support.accounts import browser, request_to, sign_in
from tests.support.payments import ok


def test_signing_out_ends_every_copy_of_a_support_session(api_client, support_account):
    from app.auth.config import SESSION_COOKIE

    support, copied = sign_in(**support_account), browser()
    copied.cookies.set(SESSION_COOKIE, support.cookies[SESSION_COOKIE])
    ok(copied.get("/api/me"))
    ok(support.post("/api/logout"))
    assert copied.get("/api/me").status_code == 401


def test_signing_out_works_in_a_city_with_its_own_schema(api_client, support_account):
    from app.auth import platform_support as auth_platform_support, config as auth_config
    from app.sign_in import routes as auth_routes
    from app.tenancy import tenant_context
    from fastapi import Response

    with tenant_context("elmwood", "tenant_elmwood"):
        token = auth_platform_support.issue_platform_token()
        assert auth_platform_support.verify_platform_token(token)
        auth_routes.logout(request_to(cookie=f"{auth_config.SESSION_COOKIE}={token}"), Response())
        assert not auth_platform_support.verify_platform_token(token)


def test_a_support_session_is_refused_when_sign_outs_cannot_be_checked(api_client, support_account, monkeypatch):
    from app.auth import platform_support as auth_platform_support

    def broken():
        raise RuntimeError("no database")

    token = auth_platform_support.issue_platform_token()
    assert auth_platform_support.verify_platform_token(token)
    monkeypatch.setattr(auth_platform_support, "raw_connection", broken)
    assert not auth_platform_support.verify_platform_token(token)


def test_each_start_without_a_configured_secret_signs_with_a_new_key(monkeypatch):
    from app.auth import platform_support

    for name in ("SESSION_SECRET", "SESSION_SECRET_FILE", "PLATFORM_ADMIN_TOKEN", "PLATFORM_ADMIN_TOKEN_FILE", "MANAGED_HOSTING"):
        monkeypatch.delenv(name, raising=False)
    keys = set()
    for start in ("first", "second"):
        spec = importlib.util.spec_from_file_location(f"app.auth.platform_support_{start}_start", platform_support.__file__)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        keys.add(module.platform_signing_key())
    assert len(keys) == 2


@pytest.mark.parametrize("header", ["X-Platform-Token", "X-Platform-Admin-Token", "Authorization"])
def test_answers_to_a_request_with_a_token_are_not_cached(anon_client, header):
    assert "public" in anon_client.get("/api/branding").headers["cache-control"]
    assert anon_client.get("/api/branding", headers={header: "secret"}).headers["cache-control"] == "private, no-store"
