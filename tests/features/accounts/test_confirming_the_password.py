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


"""Sensitive changes need the password again if it was last given more than ten minutes ago."""

import base64
import secrets
import time

import pytest

from tests.support.accounts import PASSWORD, make_user, sign_in, user_field, while_changing
from tests.support.payments import ok, sql

SENSITIVE = [
    ("POST", "/api/users"),
    ("PATCH", "/api/users/{user}"),
    ("DELETE", "/api/users/{user}"),
    ("POST", "/api/users/{user}/reset-password"),
    ("POST", "/api/users/{user}/send-verification-email"),
    ("PUT", "/api/integrations/o365"),
    ("DELETE", "/api/integrations/o365"),
    ("PUT", "/api/payments/admin/stripe"),
    ("PUT", "/api/ai/config"),
    ("DELETE", "/api/ai/config"),
    ("PUT", "/api/integrations/google-cloud"),
    ("DELETE", "/api/integrations/google-cloud"),
    ("PUT", "/api/integrations/email"),
    ("DELETE", "/api/integrations/email"),
    ("PUT", "/api/integrations/print-mail"),
    ("DELETE", "/api/integrations/print-mail"),
    ("POST", "/api/integrations/webhooks"),
    ("PATCH", "/api/integrations/webhooks/1"),
    ("DELETE", "/api/integrations/webhooks/1"),
    ("POST", "/api/integrations/webhooks/1/test"),
    ("GET", "/api/backup/snapshots/download?key=x"),
    ("PUT", "/api/backup/policy"),
    ("POST", "/api/backup/run-offsite"),
    ("POST", "/api/backup/run-retention"),
]


@pytest.mark.parametrize(("method", "path"), SENSITIVE)
def test_an_old_confirmation_is_not_enough(admin_client, method, path):
    sql("UPDATE sessions SET reauthenticated_at = now() - interval '11 minutes'")
    path = path.replace("{user}", str(make_user()["id"]))
    res = admin_client.request(method, path, json=None if method in ("GET", "DELETE") else {})
    assert res.status_code == 403, res.text
    assert "password confirmation" in res.json()["detail"]


@pytest.mark.parametrize(("method", "path"), SENSITIVE)
def test_only_administrators_may_make_these_changes(applicant_client, method, path):
    path = path.replace("{user}", str(make_user()["id"]))
    res = applicant_client.request(method, path, json=None if method in ("GET", "DELETE") else {})
    assert (res.status_code, res.json()["detail"]) == (403, "Admin access required")


@pytest.fixture()
def two_factor(api_client):
    """An administrator with an authenticator app, and the codes it shows."""
    from app.credentials import crypto
    from app.auth import two_factor as auth_two_factor

    secret = base64.b32encode(secrets.token_bytes(20)).decode()
    user = make_user("admin", totp_secret=crypto.encrypt_secret(secret), totp_enabled=True)
    return user, lambda offset=0: auth_two_factor._totp_code(secret, int(time.time()) // 30 + offset)


def test_a_code_confirms_only_one_of_two_requests_sent_together(two_factor):
    user, code = two_factor
    clients = []
    for _ in range(2):
        clients.append(sign_in(user["username"], totp_code=code()))
        sql("UPDATE users SET totp_last_step = 0 WHERE id = %s", user["id"])
    body = {"password": PASSWORD, "totp_code": code()}
    answers = while_changing(
        "SELECT 1 FROM users WHERE id = %s FOR UPDATE", (user["id"],),
        *(lambda c=c: c.post("/api/reauth", json=body) for c in clients),
    )
    assert sorted(a.status_code for a in answers) == [200, 401]


def test_an_account_disabled_a_moment_earlier_cannot_confirm(api_client):
    user = make_user("admin")
    client = sign_in(user["username"])
    [res] = while_changing(
        "UPDATE users SET is_active = FALSE WHERE id = %s", (user["id"],),
        lambda: client.post("/api/reauth", json={"password": PASSWORD}),
    )
    assert res.status_code == 401


def test_two_factor_cannot_be_set_up_again_while_it_is_on(two_factor):
    user, code = two_factor
    client = sign_in(user["username"], totp_code=code())
    res = client.post("/api/auth/totp/setup")
    assert res.status_code == 409 and "already enabled" in res.json()["detail"]
    assert user_field(user["id"], "totp_enabled") is True
    assert user_field(user["id"], "totp_secret") == user["totp_secret"]


def test_setting_up_two_factor_does_not_undo_turning_it_on_a_moment_earlier(api_client):
    user = make_user("admin")
    client = sign_in(user["username"])
    ok(client.post("/api/auth/totp/setup"))
    [res] = while_changing("UPDATE users SET totp_enabled = TRUE WHERE id = %s", (user["id"],), lambda: client.post("/api/auth/totp/setup"))
    assert res.status_code == 409
    assert user_field(user["id"], "totp_enabled") is True


def test_turning_on_two_factor_changes_only_ones_own_account(api_client):
    from app.auth import two_factor as auth_two_factor

    other, user = make_user("admin"), make_user("admin")
    client = sign_in(user["username"])
    secret = ok(client.post("/api/auth/totp/setup"))["secret"]
    code = auth_two_factor._totp_code(secret, int(time.time()) // 30)
    ok(client.post("/api/auth/totp/enable", json={"code": code, "password": PASSWORD}))
    assert user_field(user["id"], "totp_enabled") is True
    assert user_field(other["id"], "totp_enabled") is False


@pytest.mark.parametrize("secret", ["GEZDGNBVGY3TQOJQGEZDGNBVGY", "gezdgnbvgy3tqojqgezdgnbvgy======"])
def test_a_secret_shown_without_its_padding_gives_the_same_codes(secret):
    """A 16-byte secret, which authenticator apps and server settings often hold without the trailing "="."""
    from app.auth import two_factor as auth_two_factor

    assert auth_two_factor._totp_code(secret, 1) == "970934"
