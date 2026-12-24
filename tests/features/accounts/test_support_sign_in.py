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

"""The hosting provider's support account opens every city, so it needs a second factor and strangers cannot shut it out."""

import base64
import logging
import time

import pytest

from tests.support.accounts import browser
from tests.support.payments import ok

SECRET = base64.b32encode(b"a-support-secret-key").decode()


@pytest.fixture()
def managed(api_client, support_account, monkeypatch):
    """Managed hosting as it runs for real, without what the test settings relax."""
    monkeypatch.delenv("CIVICDESK_TEST_PG", raising=False)
    monkeypatch.setenv("SESSION_SECRET", "a-session-secret-of-enough-length")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    return support_account


@pytest.fixture()
def second_factor(managed, monkeypatch):
    monkeypatch.setenv("PLATFORM_SUPPORT_TOTP_SECRET", SECRET)


def code(offset=0):
    from app.auth import two_factor

    return two_factor._totp_code(SECRET, int(time.time()) // 30 + offset)


def log_in(account, **extra):
    return browser().post("/api/login", json={**account, **extra})


def test_managed_hosting_needs_a_second_factor_for_support(managed, monkeypatch, caplog):
    from app.auth import platform_support

    platform_support.log_missing_second_factor()
    assert "PLATFORM_SUPPORT_TOTP_SECRET" in caplog.text
    refused = log_in(managed)
    assert refused.status_code == 403 and "PLATFORM_SUPPORT_TOTP_SECRET" in refused.json()["detail"]
    assert log_in({**managed, "password": "wrong"}).status_code == 401  # and does not say why
    ok(browser().get("/api/health"))

    monkeypatch.setenv("PLATFORM_SUPPORT_TOTP_SECRET", SECRET)
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        platform_support.log_missing_second_factor()
    assert caplog.text == ""
    ok(log_in(managed, totp_code=code()))


def test_a_self_hosted_site_may_have_a_support_account_without_one(managed, monkeypatch):
    monkeypatch.delenv("MANAGED_HOSTING")
    ok(log_in(managed))


@pytest.fixture()
def shut_out(managed, second_factor, lockouts, monkeypatch):
    """Strangers at other addresses have failed often enough to lock the account everywhere."""
    lockouts.rate_limiter.reset()
    for i in range(lockouts.login_tracker.account_max_failures):
        lockouts.login_tracker.record_failure(managed["username"], f"203.0.113.{i}")
    monkeypatch.setattr(lockouts, "get_client_ip", lambda request: "198.51.100.7")
    yield managed
    lockouts.rate_limiter.reset()


def test_strangers_cannot_keep_support_out(shut_out):
    asked = log_in(shut_out)
    assert asked.status_code == 401 and asked.headers["X-TOTP-Required"] == "true"
    ok(log_in(shut_out, totp_code=code()))


def test_answers_during_a_lockout_do_not_tell_whether_the_password_is_right(shut_out):
    wrong = {**shut_out, "password": "wrong"}
    for extra in ({}, {"totp_code": "000000"}):
        right_answer, wrong_answer = log_in(shut_out, **extra), log_in(wrong, **extra)
        assert right_answer.status_code == wrong_answer.status_code
        assert right_answer.json()["detail"].split(".")[0] == wrong_answer.json()["detail"].split(".")[0]
    assert log_in(wrong, totp_code=code()).status_code == 429


def test_one_address_is_still_locked_after_a_few_failures(shut_out, lockouts):
    for _ in range(lockouts.login_tracker.max_failures):
        assert log_in({**shut_out, "password": "wrong"}, totp_code="000000").status_code == 429
    assert log_in(shut_out, totp_code=code()).status_code == 429


def test_codes_cannot_be_guessed_from_many_addresses(managed, second_factor, lockouts, monkeypatch):
    lockouts.rate_limiter.reset()
    for i in range(20):
        monkeypatch.setattr(lockouts, "get_client_ip", lambda request, i=i: f"198.51.100.{i}")
        assert log_in(managed, totp_code="000000").status_code in (401, 429)
    monkeypatch.setattr(lockouts, "get_client_ip", lambda request: "192.0.2.1")
    assert log_in(managed, totp_code=code()).status_code == 429
    lockouts.rate_limiter.reset()
