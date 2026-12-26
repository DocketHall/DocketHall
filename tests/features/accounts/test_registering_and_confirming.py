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

"""What self-registration accepts, and which email links confirm an address."""

import pytest

from tests.support.accounts import browser, make_user, sign_in
from tests.support.payments import ok, sql

PASSWORD = "Correct-Horse-Battery-9"


def register(client=None, **fields):
    return (client or browser()).post("/api/register", json={"first_name": "Pat", "password": PASSWORD, **fields})


def test_registering_with_neither_name_nor_email_asks_for_the_email(api_client):
    res = register()
    assert res.status_code == 400 and res.json()["detail"] == "Email address is required"


def test_an_email_address_typed_as_the_username_is_both(api_client):
    client = browser()
    ok(register(client, username="pat@example.com"), 201)
    me = ok(client.get("/api/me"))
    assert (me["username"], me["email"]) == ("pat@example.com", "pat@example.com")


def test_with_limits_switched_off_taken_names_are_never_throttled(api_client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    ok(register(username="pat"), 201)
    assert [register(username="pat").status_code for _ in range(6)] == [409] * 6


def test_only_the_support_accounts_own_name_is_reserved(api_client, monkeypatch):
    monkeypatch.setenv("PLATFORM_SUPPORT_USERNAME", "support@host.example")
    ok(register(username="pat"), 201)
    res = register(username="Support@Host.Example")
    assert res.status_code == 409 and res.json()["detail"] == "Username is reserved"


# ------------------------------------------------------------- email links
def link_for(user) -> str:
    from app.auth.sessions import issue_email_verification_token
    from app.db import pool

    with pool.connection() as conn:
        _, _, body = issue_email_verification_token(conn, user["id"], user["username"], user["email"], "http://localhost")
    return body.split("#verify_email=")[1].split()[0]


def test_a_blank_email_link_asks_for_the_token(api_client):
    client = sign_in(make_user()["username"])
    res = client.post("/api/email-verification/confirm", json={"token": " " * 16})
    assert res.status_code == 400 and res.json()["detail"] == "Verification token is required"


@pytest.mark.parametrize("spoiled", [
    "UPDATE email_verification_tokens SET expires_at = now() - interval '1 minute' WHERE user_id = %s",
    "UPDATE users SET is_active = FALSE WHERE id = %s",
])
def test_a_link_that_is_no_longer_good_says_only_that(api_client, spoiled):
    """Not whose it is: that answer is for links that still work."""
    holder = make_user()
    token = link_for(holder)
    sql(spoiled, holder["id"])
    res = sign_in(make_user()["username"]).post("/api/email-verification/confirm", json={"token": token})
    assert res.status_code == 400 and "Invalid or expired" in res.json()["detail"]


def test_an_account_somebody_just_made_counts_as_signed_in(api_client):
    res = register(username="newcomer", email="newcomer@example.com")
    assert res.status_code == 201, res.text
    assert sql("SELECT last_login_at IS NOT NULL FROM users WHERE username = 'newcomer'")[0][0]
