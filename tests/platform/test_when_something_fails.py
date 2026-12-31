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
"""What a server does when a city, its database or its key fails it."""

import logging

import pytest

from tests.support.accounts import PASSWORD, make_user
from tests.support.payments import ok
from tests.support.platform import another_city, browser, sql


@pytest.fixture()
def cities(api_client, monkeypatch):
    from app.db import tenant_state

    with another_city(monkeypatch) as (slug, _schema):
        yield slug
        tenant_state.open_all_again()


def test_a_city_whose_upgrade_fails_is_closed_and_the_others_open(cities, monkeypatch):
    from app import background, tenancy
    from app.setup import startup

    whole = startup.bootstrap_tenant_schema

    def fails_for_one(slug, schema):
        if slug == cities:
            raise RuntimeError("a row is in the way")
        whole(slug, schema)

    monkeypatch.setattr(startup, "bootstrap_tenant_schema", fails_for_one)
    startup._bring_cities_up_to_date()

    assert browser(**{"X-Tenant-Slug": "default"}).get("/api/branding").status_code == 200
    closed = browser(**{"X-Tenant-Slug": cities}).get("/api/branding")
    assert (closed.status_code, closed.headers["retry-after"]) == (503, "600")
    assert [slug for slug, _ in tenancy.all_cities()] == ["default"]
    done = []
    background._in_each_city(lambda slug, _stop: done.append(slug), lambda: False)
    assert done == ["default"]
    ready = browser(**{"X-Tenant-Slug": "default"}).get("/api/ready")
    assert ready.status_code == 503
    assert ready.json()["checks"]["cities"]["not_brought_up_to_date"] == [cities]
    # From outside: staff of a city learn that something is wrong, and only who runs the server learns where.
    asked = {}
    for role, rights in (("admin_staff", '["settings.manage"]'), ("admin", "[]")):
        asked[role] = browser(**{"X-Tenant-Slug": "default"})
        ok(asked[role].post("/api/login", json={"username": make_user(role, permissions=rights)["username"], "password": PASSWORD}))
        asked[role] = asked[role].get("/api/ready", headers={"X-Forwarded-For": "198.51.100.7"}).json()["checks"]["cities"]
    assert asked == {"admin_staff": {"ok": False}, "admin": {"ok": False, "not_brought_up_to_date": [cities]}}

    monkeypatch.setattr(startup, "bootstrap_tenant_schema", whole)
    startup._bring_cities_up_to_date()
    assert browser(**{"X-Tenant-Slug": cities}).get("/api/branding").status_code == 200


def test_a_server_whose_only_city_cannot_be_upgraded_does_not_start(api_client, monkeypatch):
    from app.db import tenant_state
    from app.setup import startup

    def fail(_slug, _schema):
        raise RuntimeError("a row is in the way")

    monkeypatch.setattr(startup, "bootstrap_tenant_schema", fail)
    with pytest.raises(RuntimeError, match="a row is in the way"):
        startup._bring_cities_up_to_date()
    tenant_state.open_all_again()


@pytest.mark.parametrize("path", ["/api/calendar/public", "/api/me"])
def test_a_visitor_is_asked_to_come_back_when_no_connection_is_free(admin_client, one_connection, monkeypatch, path):
    from app import db

    monkeypatch.setattr(db._raw_pool, "timeout", 0.1)
    with db.pool.connection():
        busy = admin_client.get(path)
    assert (busy.status_code, busy.headers["retry-after"]) == (503, "10")
    assert busy.json()["detail"] == "The site is very busy. Please try again in a moment."
    assert admin_client.get(path).status_code == 200


def test_expired_sessions_are_deleted_daily(api_client):
    from app import background

    admin = sql("SELECT id FROM users WHERE username = 'admin'")[0]
    sql("INSERT INTO sessions (token_hash, user_id, expires_at) VALUES ('over', %s, now() - interval '1 minute')", admin)
    background._forget_expired_sessions()
    assert sql("SELECT count(*) FROM sessions WHERE token_hash = 'over'")[0] == 0


def test_a_server_whose_saved_passwords_depend_on_the_session_secret_says_so(monkeypatch, caplog):
    from app.credentials import crypto

    monkeypatch.delenv("SECRETS_ENCRYPTION_KEY", raising=False)
    monkeypatch.setenv("SESSION_SECRET", "a-session-secret")
    with caplog.at_level(logging.WARNING, crypto.logger.name):
        crypto.check_key()
    assert "Changing SESSION_SECRET would make all of them unreadable" in caplog.text
    caplog.clear()
    monkeypatch.setenv("SECRETS_ENCRYPTION_KEY", "a-key-of-its-own")
    crypto.check_key()
    assert caplog.text == ""


def test_the_scripts_on_the_host_reach_the_administrators(api_client, monkeypatch):
    from app.setup import tell_admins

    sql("UPDATE users SET email = 'Admin@example.gov' WHERE username = 'admin'")
    sent = []
    monkeypatch.setattr(tell_admins.mail, "send_direct_email", lambda to, *words, **_: sent.append((to, *words)) or len(to))
    assert tell_admins.tell("The nightly backup failed", "No backup was made for: oak.") == 1
    assert sent == [(["admin@example.gov"], "The nightly backup failed", "No backup was made for: oak.")]


def test_an_administrator_is_told_which_saved_passwords_no_longer_open(admin_client, monkeypatch, caplog):
    from app.credentials.crypto import encrypt_secret
    from app.setup import startup

    def problem():
        checks = {check["id"]: check for check in admin_client.get("/api/backup/readiness").json()["checks"]}
        return checks.get("secrets", {}).get("problem", "")

    monkeypatch.setenv("SECRETS_ENCRYPTION_KEY", "the-old-key")
    sql("INSERT INTO core_integrations (provider, api_key) VALUES ('stripe', %s) "
        "ON CONFLICT (provider) DO UPDATE SET api_key = EXCLUDED.api_key", encrypt_secret("sk_live_x"))
    sql("INSERT INTO users (username, password_hash, totp_enabled, totp_secret) VALUES ('lee', 'x', true, %s)", encrypt_secret("JBSWY3DP"))
    assert problem() == ""
    monkeypatch.setenv("SECRETS_ENCRYPTION_KEY", "the-new-key")
    assert "Stripe, two-factor sign-in of lee. Enter them again." in problem()
    startup.bootstrap_tenant_schema("default", "public")
    assert "City default: the server's key does not open what is saved for: Stripe" in caplog.text
