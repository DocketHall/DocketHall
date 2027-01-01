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

"""A saved key, password or secret cannot be read again, so replacing or clearing one asks first."""

import pytest

from tests.support.payments import ok, sql
from tests.support.questions import agree

OLD, NEW = "Qz7xW9kVb3TnLp5RfHd8", "Jm4cY6sGu2EwKo1ZiNt0"
GOOGLE, EMAIL, MAIL, MICROSOFT, STRIPE, AI, BACKUP = (
    "/api/integrations/google-cloud", "/api/integrations/email", "/api/integrations/print-mail", "/api/integrations/o365",
    "/api/payments/admin/stripe", "/api/ai/config", "/api/backup/policy",
)
SECRETS = {
    "google": (GOOGLE, {"enabled": False, "validate_key": False}, "api_key", "Google Cloud API key"),
    "email": (EMAIL, {}, "app_password", "SMTP password"),
    "letters": (MAIL, {}, "api_key", "Print & Mail API key"),
    "deliveries": (MAIL, {}, "webhook_secret", "Print & Mail webhook secret"),
    "microsoft": (MICROSOFT, {}, "client_secret", "Microsoft 365 client secret"),
    "stripe": (STRIPE, {"validate_key": False}, "secret_key", "Stripe secret key"),
    "stripe webhook": (STRIPE, {"validate_key": False}, "webhook_secret", "Stripe webhook signing secret"),
    "gemini": (AI, {"model": "gemini-3.8-flash"}, "api_key", "Gemini API key"),
    "meta": (AI, {"model": "gemini-3.8-flash"}, "meta_api_key", "Meta AI API key"),
    "storage": (BACKUP, {}, "s3_secret_key", "offsite storage secret key"),
    "archive": (BACKUP, {"encrypt_archives": True}, "archive_password", "archive password"),
}


@pytest.fixture(autouse=True)
def _nothing_saved(admin_client, monkeypatch):
    from app.ai_assistant import provider_settings

    for name in ("GEMINI_API_KEY", "META_API_KEY", "META_AI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(provider_settings, "call_gemini", lambda *a, **k: {"candidates": []})
    sql("DELETE FROM core_integrations")


def _saved():
    return sql("SELECT string_agg(provider || api_key || config::text, '|' ORDER BY provider) FROM core_integrations")[0]


def _question(res):
    assert res.status_code == 409, res.text
    assert not any(secret[i:i + 4] in res.text for secret in (OLD, NEW) for i in range(0, 20, 4)), "a part of the secret is shown"
    return res.json()["question"]


@pytest.mark.parametrize("name", SECRETS)
def test_replacing_a_secret_asks_and_the_first_one_does_not(admin_client, name):
    url, other, field, called = SECRETS[name]
    if name == "meta":  # the assistant needs a Gemini key as well
        ok(admin_client.put(url, json={**other, "api_key": "gemini-key-12345"}))
    ok(admin_client.put(url, json={**other, field: OLD}))
    before = _saved()

    asked = _question(admin_client.put(url, json={**other, field: NEW}))
    assert asked["title"] == f"Replace the saved {called}?" and asked["button"] == "Replace" and asked["danger"]
    assert _saved() == before

    ok(admin_client.put(url, json=other))  # left blank on the screen: kept
    ok(admin_client.put(url, json={**other, field: OLD}))  # typed again: the same one
    ok(agree(admin_client, "PUT", url, json={**other, field: NEW}))
    ok(admin_client.put(url, json={**other, field: NEW}))  # it is the saved one now


@pytest.mark.parametrize(("url", "body", "called"), [
    (GOOGLE, {"api_key": OLD, "validate_key": False}, "Google Cloud API key"),
    (EMAIL, {"app_password": OLD}, "SMTP password"),
    (MAIL, {"api_key": OLD, "webhook_secret": OLD}, "Print & Mail API key and Print & Mail webhook secret"),
    (MICROSOFT, {"client_secret": OLD}, "Microsoft 365 client secret"),
    (AI, {"model": "gemini-3.8-flash", "api_key": OLD, "meta_api_key": OLD}, "Gemini API key and Meta AI API key"),
])
def test_removing_a_service_asks_when_it_has_a_secret(admin_client, url, body, called):
    ok(admin_client.delete(url))  # there is nothing to lose yet
    ok(admin_client.put(url, json=body))
    before = _saved()
    asked = _question(admin_client.delete(url))
    assert asked["title"] == f"Remove the saved {called}?" and asked["button"] == "Remove" and len(asked["because"]) == 2
    assert _saved() == before
    ok(agree(admin_client, "DELETE", url))
    ok(admin_client.delete(url))


@pytest.mark.parametrize(("provider", "called"), [("gemini", "Gemini API key"), ("meta", "Meta AI API key")])
def test_removing_one_key_of_the_assistant_names_only_that_one(admin_client, provider, called):
    ok(admin_client.put(AI, json={"model": "gemini-3.8-flash", "api_key": OLD, "meta_api_key": OLD}))
    assert _question(admin_client.delete(f"{AI}?provider={provider}"))["title"] == f"Remove the saved {called}?"


def test_a_key_set_on_the_server_is_not_lost_so_nobody_is_asked(admin_client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", OLD)
    monkeypatch.setenv("META_API_KEY", OLD)
    ok(admin_client.put(AI, json={"model": "gemini-3.8-flash", "api_key": NEW, "meta_api_key": NEW}))


def test_clearing_one_and_replacing_another_says_both(admin_client):
    ok(admin_client.put(STRIPE, json={"secret_key": OLD, "webhook_secret": OLD, "validate_key": False}))
    asked = _question(admin_client.put(STRIPE, json={"secret_key": NEW, "webhook_secret": "", "validate_key": False}))
    assert asked["title"] == "Replace the saved Stripe secret key and remove the saved Stripe webhook signing secret?"
    assert asked["button"] == "Replace"


def test_a_change_that_is_refused_is_not_asked_about(admin_client):
    ok(admin_client.put(BACKUP, json={"encrypt_archives": True, "archive_password": OLD}))
    assert admin_client.put(BACKUP, json={"archive_password": "too short"}).status_code == 400


@pytest.mark.parametrize("change", [{"archive_password": NEW}, {"encrypt_archives": False}])
def test_older_backups_still_need_the_old_archive_password(admin_client, change):
    ok(admin_client.put(BACKUP, json={"encrypt_archives": True, "archive_password": OLD, "s3_secret_key": OLD}))
    assert "Encrypted backups" in _question(admin_client.put(BACKUP, json=change))["because"][1]
    assert len(_question(admin_client.put(BACKUP, json={"s3_secret_key": NEW}))["because"]) == 1


def test_the_first_archive_password_says_nothing_about_older_backups(admin_client):
    ok(admin_client.put(BACKUP, json={"s3_secret_key": OLD}))
    asked = _question(admin_client.put(BACKUP, json={"s3_secret_key": NEW, "encrypt_archives": True, "archive_password": NEW}))
    assert asked["title"] == "Replace the saved offsite storage secret key?" and len(asked["because"]) == 1


def test_the_signing_secret_of_a_webhook(admin_client):
    url = "/api/integrations/webhooks"
    hook = {"name": "Road works", "target_url": "https://1.1.1.1/hook", "events": ["*"], "enabled": True}
    other = ok(admin_client.post(url, json={**hook, "name": "Library", "secret": OLD}), 201)["id"]
    number = ok(admin_client.post(url, json={**hook, "secret": OLD}), 201)["id"]
    stored = "SELECT secret FROM outbound_webhooks WHERE id = %s"
    first = sql(stored, number)

    for unchanged in ({"enabled": False}, {"secret": ""}, {"secret": OLD}):
        ok(admin_client.patch(f"{url}/{number}", json=unchanged))
    asked = _question(admin_client.patch(f"{url}/{number}", json={"secret": NEW}))
    assert asked["title"] == "Replace the saved signing secret of “Road works”?"
    assert _question(admin_client.patch(f"{url}/{number}", json={"clear_secret": True}))["button"] == "Remove"

    from app.credentials.crypto import decrypt_secret
    assert decrypt_secret(sql(stored, number)[0]) == decrypt_secret(first[0]) == OLD
    ok(agree(admin_client, "PATCH", f"{url}/{number}", json={"secret": NEW}))
    assert decrypt_secret(sql(stored, number)[0]) == NEW
    ok(agree(admin_client, "PATCH", f"{url}/{number}", json={"clear_secret": True, "secret": OLD}))
    assert sql(stored, number)[0] == ""
    assert decrypt_secret(sql(stored, other)[0]) == OLD
    assert admin_client.patch(f"{url}/{10**8}", json={"secret": NEW}).status_code == 404
