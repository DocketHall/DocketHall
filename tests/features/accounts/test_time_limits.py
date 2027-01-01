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
"""When sessions, emailed links and authenticator codes stop working, tried just before and just after."""

import base64
import re
import secrets
from datetime import UTC, datetime, timedelta

import pytest

from tests.support.accounts import PASSWORD, browser, make_user, sign_in, while_changing
from tests.support.payments import ok, sql
from tests.support.questions import agree

MINUTE = timedelta(minutes=1)
NEW = "Another-Long-Secret-7"


def let_pass(table, user_id, time):
    """Make what the account holds in `table` this much older."""
    moved = ["expires_at", "created_at", *(["reauthenticated_at"] if table == "sessions" else [])]
    sql(f"UPDATE {table} SET {', '.join(f'{c} = {c} - %s' for c in moved)} WHERE user_id = %s", *[time] * len(moved), user_id)


# ------------------------------------------------------------------ sessions


@pytest.fixture()
def resident(api_client):
    user = make_user()
    return user, sign_in(user["username"])


def test_a_session_ends_eight_hours_after_sign_in(resident):
    user, client = resident
    let_pass("sessions", user["id"], timedelta(hours=8) - MINUTE)
    ok(client.get("/api/me"))
    let_pass("sessions", user["id"], 2 * MINUTE)
    assert client.get("/api/me").status_code == 401
    assert client.put("/api/my-account/profile", json={}).status_code == 401


def test_a_session_that_has_ended_cannot_be_brought_back(resident):
    user, client = resident
    let_pass("sessions", user["id"], timedelta(hours=8) + MINUTE)
    assert client.post("/api/session/extend").status_code == 401
    assert client.post("/api/reauth", json={"password": PASSWORD}).status_code == 401
    assert client.get("/api/me").status_code == 401


def test_extending_a_session_gives_it_eight_more_hours(resident):
    user, client = resident
    let_pass("sessions", user["id"], timedelta(hours=5))
    ok(client.post("/api/session/extend"))
    let_pass("sessions", user["id"], timedelta(hours=8) - MINUTE)
    ok(client.get("/api/me"))
    let_pass("sessions", user["id"], 2 * MINUTE)
    assert client.get("/api/me").status_code == 401


def test_a_disabled_account_cannot_use_a_session_that_was_left_open(api_client):
    """Disabling an account also ends its sessions. This is the second lock, for one that was missed."""
    user = make_user("admin")
    client = sign_in(user["username"])
    ok(client.get("/api/users"))
    sql("UPDATE users SET is_active = FALSE WHERE id = %s", user["id"])
    assert sql("SELECT count(*) FROM sessions WHERE user_id = %s", user["id"])[0] == 1
    for method, path in (("GET", "/api/me"), ("GET", "/api/users"), ("POST", "/api/session/extend")):
        assert client.request(method, path).status_code == 401, path


def test_confirming_the_password_counts_for_ten_minutes(api_client):
    user = make_user("admin")
    client = sign_in(user["username"])
    let_pass("sessions", user["id"], 9 * MINUTE)
    ok(agree(client, "PUT", "/api/backup/policy", json={}))
    let_pass("sessions", user["id"], 2 * MINUTE)
    assert client.put("/api/backup/policy", json={}).status_code == 403


# ------------------------------------------------------------------ emailed links


@pytest.fixture()
def fresh_limits():
    from app.limits.rate_limit import rate_limiter

    rate_limiter.reset()
    yield
    rate_limiter.reset()


@pytest.fixture()
def reset_link(api_client, sent_emails, fresh_limits):
    user = make_user()
    ok(browser().post("/api/password-reset/request", json={"identifier": user["username"]}))
    return user, re.search(r"/#reset=([\w-]+)", sent_emails[-1][2])[1]


def use_reset(token):
    return browser().post("/api/password-reset/confirm", json={"token": token, "new_password": NEW})


def test_a_password_reset_link_works_for_almost_thirty_minutes(reset_link):
    user, token = reset_link
    let_pass("password_reset_tokens", user["id"], 29 * MINUTE)
    ok(use_reset(token))
    sign_in(user["username"], NEW)


def test_a_password_reset_link_does_nothing_after_thirty_minutes(reset_link):
    user, token = reset_link
    let_pass("password_reset_tokens", user["id"], 31 * MINUTE)
    refused = use_reset(token)
    assert refused.status_code == 400 and "expired" in refused.json()["detail"]
    sign_in(user["username"], PASSWORD)


def test_a_reset_link_that_expires_while_it_is_used_is_refused(reset_link, monkeypatch):
    """Hashing the new password is slow, so the link is checked again afterwards."""
    from app.sign_in import password_routes

    user, token = reset_link
    hash_password = password_routes.hash_password

    def slowly(password):
        let_pass("password_reset_tokens", user["id"], 31 * MINUTE)
        return hash_password(password)

    monkeypatch.setattr(password_routes, "hash_password", slowly)
    assert use_reset(token).status_code == 400
    sign_in(user["username"], PASSWORD)


def test_a_disabled_account_cannot_use_its_reset_link(reset_link):
    user, token = reset_link
    sql("UPDATE users SET is_active = FALSE WHERE id = %s", user["id"])
    assert use_reset(token).status_code == 400


@pytest.fixture()
def newcomer(api_client, sent_emails, fresh_limits, monkeypatch):
    """Somebody who has just registered, and the link sent to them."""
    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    client, name = browser(), f"new_{secrets.token_hex(4)}"
    ok(client.post("/api/register", json={
        "first_name": "Pat", "username": name, "email": f"{name}@example.com", "password": PASSWORD}), 201)
    return client, ok(client.get("/api/me"))["id"], re.search(r"/#verify_email=([\w-]+)", sent_emails[-1][2])[1]


def verify(client, token):
    return client.post("/api/email-verification/confirm", json={"token": token})


def is_verified(client):
    return ok(client.get("/api/me"))["email_verified"]


def test_an_email_verification_link_works_once_for_almost_a_day(newcomer):
    client, user_id, token = newcomer
    let_pass("email_verification_tokens", user_id, timedelta(hours=24) - MINUTE)
    ok(verify(client, token))
    assert is_verified(client)
    sql("UPDATE users SET email_verified = FALSE WHERE id = %s", user_id)
    assert verify(client, token).status_code == 400
    assert not is_verified(client)


def test_an_email_verification_link_does_nothing_after_a_day(newcomer):
    client, user_id, token = newcomer
    let_pass("email_verification_tokens", user_id, timedelta(hours=24) + MINUTE)
    refused = verify(client, token)
    assert refused.status_code == 400 and "expired" in refused.json()["detail"]
    assert not is_verified(client)


# ------------------------------------------------------------------ Microsoft sign-in


@pytest.mark.parametrize(("age", "answer"), [(9 * MINUTE, "not enabled"), (11 * MINUTE, "Expired")])
def test_a_microsoft_sign_in_must_come_back_within_ten_minutes_and_once(api_client, age, answer):
    """The first sign-in passes this check and stops at the next one: this city has not set Microsoft up."""
    from app.sign_in import sso
    from app.auth.session_queries import save_oidc_state
    from app.db import pool

    state, client = secrets.token_urlsafe(24), browser()
    with pool.connection() as conn:
        save_oidc_state(conn, state, "nonce", "verifier", "/", sso._STATE_TTL_SEC)
    sql("UPDATE oidc_states SET created_at = created_at - %s WHERE state = %s", age, state)

    def come_back():
        client.cookies.set(sso._STATE_COOKIE, state)
        res = client.get(f"/api/auth/o365/callback?code=abc&state={state}", follow_redirects=False)
        assert res.status_code == 400
        return res.json()["detail"]

    assert answer in come_back()
    assert "Expired" in come_back()


# ------------------------------------------------------------------ authenticator codes

# The first second of a code's half-minute.
SHOWN_AT = datetime(2030, 1, 1, 12, 0, 0, tzinfo=UTC)


@pytest.mark.parametrize(("seconds", "accepted"), [(-31, False), (-30, True), (0, True), (59, True), (60, False), (300, False)])
def test_a_code_works_for_half_a_minute_either_side(api_client, monkeypatch, seconds, accepted):
    from app.credentials import crypto
    from app.auth import two_factor

    secret = base64.b32encode(secrets.token_bytes(20)).decode()
    user = make_user("admin", totp_secret=crypto.encrypt_secret(secret), totp_enabled=True)
    code = two_factor._totp_code(secret, int(SHOWN_AT.timestamp()) // 30)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return SHOWN_AT + timedelta(seconds=seconds)

    monkeypatch.setattr(two_factor, "datetime", Clock)
    res = browser().post("/api/login", json={"username": user["username"], "password": PASSWORD, "totp_code": code})
    assert res.status_code == (200 if accepted else 401), res.text


# ------------------------------------------------------------------ used, ended and outdated


def test_a_session_that_ends_while_it_is_being_extended_stays_ended(resident):
    user, client = resident
    [res] = while_changing(
        "UPDATE sessions SET expires_at = now() - interval '1 minute' WHERE user_id = %s", (user["id"],),
        lambda: client.post("/api/session/extend"),
    )
    assert (res.status_code, res.json()["detail"]) == (401, "Session expired")


def test_signing_out_ends_only_this_session(resident):
    user, here = resident
    elsewhere, neighbor = sign_in(user["username"]), sign_in(make_user()["username"])
    ok(here.post("/api/logout"))
    assert here.get("/api/me").status_code == 401
    ok(elsewhere.get("/api/me"))
    ok(neighbor.get("/api/me"))


@pytest.mark.parametrize("kind", ["password_reset", "verification"])
def test_an_emailed_link_is_used_up_once_and_never_after_its_end(api_client, kind):
    from app.auth import session_queries
    from app.db import pool

    table, claim = {
        "password_reset": ("password_reset_tokens", session_queries.claim_reset_token),
        "verification": ("email_verification_tokens", session_queries.claim_verification_token),
    }[kind]
    user = make_user()
    for token_hash, lasts in (("open", timedelta(hours=1)), ("ended", -MINUTE)):
        sql(f"INSERT INTO {table} (token_hash, user_id, email, expires_at) VALUES (%s, %s, %s, now() + %s)",
            token_hash, user["id"], user["email"], lasts)
    with pool.connection() as conn:
        assert [claim(conn, t) for t in ("ended", "open", "open")] == [False, True, False]


def change_address(user_id):
    """As when it is changed just as the link is opened, so the link has not been removed."""
    sql("UPDATE users SET email = 'moved@example.com' WHERE id = %s", user_id)


def test_a_verification_link_does_not_confirm_an_address_it_was_not_sent_to(newcomer):
    client, user_id, token = newcomer
    change_address(user_id)
    refused = verify(client, token)
    assert refused.status_code == 400 and "address has changed" in refused.json()["detail"]
    assert not is_verified(client)


def test_a_used_verification_link_is_called_invalid_even_after_the_address_changes(newcomer):
    client, user_id, token = newcomer
    ok(verify(client, token))
    change_address(user_id)
    refused = verify(client, token)
    assert refused.status_code == 400 and "has expired" in refused.json()["detail"]
