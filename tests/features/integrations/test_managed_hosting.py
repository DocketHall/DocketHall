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

"""Where a hosting provider runs the server, city administrators see that mail, maps and printing work, not how they are set up."""

import pytest

from tests.support.integrations import SUPPORT
from tests.support.payments import ok, sql


@pytest.fixture()
def hosted(admin_client, monkeypatch):
    from app.credentials.crypto import encrypt_secret

    monkeypatch.setenv("SECRETS_ENCRYPTION_KEY", "a-key-for-this-test-only")
    for provider, project, config in (
        ("google_cloud", "project-7", "{}"),
        ("gmail_smtp", "city@example.com", '{"smtp_host": "relay.example.com"}'),
        ("print_mail", "", '{"from_address_line1": "Hall Street 1"}'),
    ):
        sql("INSERT INTO core_integrations (provider, enabled, api_key, project_id, config) VALUES (%s, TRUE, %s, %s, %s::jsonb)",
            provider, encrypt_secret("a-secret-key-of-usual-length-6789"), project, config)
    monkeypatch.setenv("MANAGED_HOSTING", "true")
    monkeypatch.setenv("PLATFORM_SUPPORT_USERNAME", SUPPORT["username"])
    monkeypatch.setenv("PLATFORM_SUPPORT_PASSWORD", SUPPORT["password"])


@pytest.mark.parametrize(("path", "provider", "more", "details"), [
    ("google-cloud", "google_cloud", {"has_api_key": True}, ["project-7", "6789"]),
    ("email", "gmail_smtp", {"has_password": True, "configured": True}, ["city@example.com", "relay.example.com"]),
    ("print-mail", "print_mail", {"has_api_key": True}, ["Hall Street 1", "6789"]),
])
def test_the_city_sees_that_it_works_and_the_host_sees_how(hosted, admin_client, anon_client, path, provider, more, details):
    url = f"/api/integrations/{path}"
    assert ok(admin_client.get(url)) == {"provider": provider, "managed": True, "enabled": True, **more}
    ok(anon_client.post("/api/login", json=SUPPORT))
    seen = anon_client.get(url).text
    assert all(detail in seen for detail in details)
    assert "usual-length" not in seen and ("6789" in seen) == (path != "email")  # no part of a password is shown


@pytest.mark.parametrize(("method", "path"), [
    ("PUT", "google-cloud"), ("DELETE", "google-cloud"), ("PUT", "email"), ("DELETE", "email"), ("PUT", "print-mail"),
    ("DELETE", "print-mail"), ("POST", "webhooks"), ("PATCH", "webhooks/1"), ("DELETE", "webhooks/1"), ("POST", "webhooks/1/test"),
])
def test_only_the_host_changes_the_setup(hosted, admin_client, method, path):
    bodies = {"POST": {"name": "Hook", "target_url": "https://hooks.example.com/a"}, "PATCH": {}, "PUT": {}, "DELETE": None}
    res = admin_client.request(method, f"/api/integrations/{path}", json=bodies[method])
    assert (res.status_code, res.json()["detail"]) == (403, "This setting is managed by your hosting provider.")
    assert sql("SELECT count(*) FROM core_integrations WHERE provider IN ('google_cloud', 'gmail_smtp', 'print_mail')")[0] == 3
