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
"""The support account, which opens every city: how long its session lasts, and confirming its password again."""

import base64
import time

import pytest

from tests.support.accounts import browser
from tests.support.payments import ok, sql

SECRET = base64.b32encode(b"a-support-secret-key").decode()
SENSITIVE = "/api/backup/policy"


@pytest.fixture()
def clock(monkeypatch):
    """Moves the time that support sessions go by."""
    from types import SimpleNamespace

    from app.auth import platform_support

    def move(seconds):
        monkeypatch.setattr(platform_support, "_time", SimpleNamespace(time=lambda: time.time() + seconds))
    return move


@pytest.fixture()
def support(api_client, support_account, lockouts):
    lockouts.login_tracker.reset()
    client = browser()
    ok(client.post("/api/login", json=support_account))
    yield client
    lockouts.login_tracker.reset()


def keep(client, token):
    """Put this session in the browser, as the answer to a sign-in would."""
    from app.auth.config import SESSION_COOKIE

    client.cookies.set(SESSION_COOKIE, token, domain="testserver.local", path="/")


def hold(client, *, confirmed_ago):
    """Give the browser a support session whose password was last confirmed so many seconds ago."""
    from app.auth import platform_support

    token = platform_support.issue_platform_token(auth_time=int(time.time()) - confirmed_ago)
    keep(client, token)
    return token


def session_of(client):
    from app.auth.config import SESSION_COOKIE

    return client.cookies.get(SESSION_COOKIE)


def confirm(client, account, **over):
    return client.post("/api/reauth", json={"password": account["password"], **over})


def test_a_support_session_ends_after_eight_hours(support, clock):
    clock(8 * 3600 - 60)
    assert ok(support.get("/api/me"))["is_platform_support"] is True
    clock(8 * 3600 + 60)
    assert support.get("/api/me").status_code == 401
    assert support.post("/api/session/extend").status_code == 401


def test_a_confirmed_support_password_counts_for_ten_minutes(support):
    hold(support, confirmed_ago=9 * 60)
    ok(support.put(SENSITIVE, json={}))
    hold(support, confirmed_ago=11 * 60)
    assert support.put(SENSITIVE, json={}).status_code == 403


def test_confirming_the_support_password_opens_what_an_old_confirmation_did_not(support, support_account):
    old = hold(support, confirmed_ago=3600)
    assert support.put(SENSITIVE, json={}).status_code == 403
    assert ok(confirm(support, support_account)) == {"reauthenticated": True, "expires_in_seconds": 600}
    ok(support.put(SENSITIVE, json={}))
    assert sql("SELECT count(*) FROM core_audit_log WHERE action = 'auth.reauth' AND target_id = 'platform_support'")[0] == 1

    # The session from before the confirmation no longer works anywhere.
    keep(support, old)
    assert support.get("/api/me").status_code == 401


def test_a_wrong_support_password_confirms_nothing(support, support_account):
    token = hold(support, confirmed_ago=3600)
    refused = confirm(support, support_account, password="wrong")
    assert (refused.status_code, refused.json()["detail"]) == (401, "Invalid password")
    assert session_of(support) == token
    ok(support.get("/api/me"))
    assert support.put(SENSITIVE, json={}).status_code == 403


def test_guessing_the_support_password_in_an_open_session_is_stopped(support, support_account, lockouts):
    hold(support, confirmed_ago=3600)
    for _ in range(lockouts.login_tracker.max_failures):
        assert confirm(support, support_account, password="wrong").status_code == 401
    assert confirm(support, support_account).status_code == 429
    assert support.put(SENSITIVE, json={}).status_code == 403


def test_confirming_the_support_password_needs_a_code_that_was_not_used(support, support_account, monkeypatch):
    from app.auth import two_factor

    monkeypatch.setenv("PLATFORM_SUPPORT_TOTP_SECRET", SECRET)
    hold(support, confirmed_ago=3600)
    missing = confirm(support, support_account)
    assert missing.status_code == 401 and missing.headers["X-TOTP-Required"] == "true"
    code = two_factor._totp_code(SECRET, int(time.time()) // 30)
    wrong = f"{(int(code) + 1) % 1_000_000:06d}"
    assert confirm(support, support_account, totp_code=wrong).status_code == 401
    assert support.put(SENSITIVE, json={}).status_code == 403
    ok(confirm(support, support_account, totp_code=code))
    assert confirm(support, support_account, totp_code=code).status_code == 401


@pytest.mark.parametrize("action", ["setup", "enable", "disable"])
def test_the_support_account_has_no_authenticator_to_set_up_in_a_city(support, support_account, action):
    """Its second factor belongs to the server, not to a city's list of users."""
    refused = support.post(f"/api/auth/totp/{action}", json={"password": support_account["password"], "code": "000000"})
    assert refused.status_code == 400 and "support accounts" in refused.json()["detail"]
