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


"""Passwords and keys: read from secret files, stored encrypted, and still usable where they are needed."""

import hashlib
import hmac
import time

import pytest

from tests.support.payments import ok, sql
from tests.support.platform import browser
from tests.support.platform import nothing_leaves_this_computer, outside_calls_blocked  # noqa: F401

SECRET = "s3cret-from-a-file"


@pytest.fixture()
def secret_file(tmp_path, monkeypatch, api_client):
    def write(name):
        path = tmp_path / name
        path.write_text(f"{SECRET}\n")
        monkeypatch.delenv(name, raising=False)
        monkeypatch.setenv(f"{name}_FILE", str(path))

    return write


def test_the_platform_token_can_come_from_a_file(secret_file):
    secret_file("PLATFORM_ADMIN_TOKEN")
    assert browser().get("/api/platform/tenants", headers={"X-Platform-Token": SECRET}).status_code == 200


@pytest.mark.parametrize(("name", "position"), [("GEMINI_API_KEY", 0), ("META_API_KEY", 2), ("META_AI_API_KEY", 2)])
def test_an_assistant_key_can_come_from_a_file(secret_file, name, position):
    from app.ai_assistant.providers import load_provider_keys

    secret_file(name)
    assert load_provider_keys()[position:position + 2] == (SECRET, "env")


def test_a_mail_report_secret_can_come_from_a_file(secret_file, anon_client):
    sql("INSERT INTO core_integrations (provider, enabled, config) VALUES ('print_mail', TRUE, '{\"vendor\": \"lob\"}')")
    secret_file("PRINT_MAIL_WEBHOOK_SECRET")

    def report(secret):
        now = str(int(time.time()))
        signature = hmac.new(secret.encode(), f"{now}.{{}}".encode(), hashlib.sha256).hexdigest()
        return anon_client.post("/api/utilities/mail-webhook", content=b"{}",
                                headers={"Lob-Signature": signature, "Lob-Signature-Timestamp": now})

    assert report(SECRET).status_code != 401
    assert report("wrong").status_code == 401


def test_the_mail_password_is_read_from_a_file_and_kept_encrypted(secret_file, monkeypatch):
    from app import integrations, subscriptions
    from app.db import pool

    secret_file("SMTP_PASSWORD")
    monkeypatch.setenv("SMTP_SENDER_EMAIL", "city@example.com")
    with pool.connection() as conn:
        integrations.apply_server_mail_settings(conn)
    assert SECRET not in sql("SELECT api_key FROM core_integrations WHERE provider = 'gmail_smtp'")[0]
    with pool.connection() as conn:
        assert subscriptions.get_smtp_config(conn)[3] == SECRET


def test_the_saved_google_key_is_the_one_tested(admin_client, monkeypatch):
    from app.integrations import google_cloud
    from app.credentials.crypto import encrypt_secret

    tested = []
    monkeypatch.setattr(google_cloud, "_validate_google_api_key", lambda key: tested.append(key) or (True, "OK"))
    sql("INSERT INTO core_integrations (provider, enabled, api_key) VALUES ('google_cloud', TRUE, %s)", encrypt_secret(SECRET))
    ok(admin_client.post("/api/integrations/google-cloud/validate", json={}))
    assert tested == [SECRET]


def test_online_payment_is_not_offered_when_its_key_cannot_be_read(applicant_client, monkeypatch):
    from app.credentials.crypto import encrypt_secret

    sql("INSERT INTO core_integrations (provider, enabled, api_key) VALUES ('stripe', TRUE, %s) "
        "ON CONFLICT (provider) DO UPDATE SET enabled = TRUE, api_key = EXCLUDED.api_key", encrypt_secret("sk_test_1"))
    assert ok(applicant_client.get("/api/my-account/summary"))["stripe_enabled"] is True
    monkeypatch.setenv("SECRETS_ENCRYPTION_KEY", "another-key")
    assert ok(applicant_client.get("/api/my-account/summary"))["stripe_enabled"] is False
