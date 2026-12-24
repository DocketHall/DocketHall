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

"""The first password of an administrator: whose it is, and that it is replaced at the first sign-in."""

import logging

import pytest

from tests.support.payments import ok, sql
from tests.support.platform import browser

SERVERS = "Server-First-Passw0rd"
NEW = "Another-Long-Secret-7"
PLATFORM = {"X-Platform-Token": "token"}


@pytest.fixture()
def add_city(api_client, monkeypatch):
    for name, value in {
        "MULTI_TENANT": "true", "ALLOW_TENANT_HEADER": "true", "PLATFORM_ADMIN_TOKEN": "token", "ADMIN_INITIAL_PASSWORD": SERVERS,
    }.items():
        monkeypatch.setenv(name, value)
    return lambda slug: ok(browser().post("/api/platform/tenants", headers=PLATFORM, json={"slug": slug}), 201)


@pytest.fixture()
def first_passwords_must_change(monkeypatch):
    """As on a real server: the test settings allow the built-in password, which also lets it stay."""
    for name in ("CIVICDESK_TEST_PG", "DEMO_MODE", "ALLOW_DEFAULT_ADMIN_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")


def log_in(slug, password):
    client = browser(**{"X-Tenant-Slug": slug})
    return client, client.post("/api/login", json={"username": "admin", "password": password}).status_code


def test_each_new_city_has_a_first_password_of_its_own(add_city, caplog):
    with caplog.at_level(logging.DEBUG):
        cities = {slug: add_city(slug)["initial_admin_password"] for slug in ("oakridge", "elmwood")}
    assert len({*cities.values(), SERVERS, "admin"}) == 4
    for slug, password in cities.items():
        assert log_in(slug, password)[1] == 200
        for other in {*cities.values(), SERVERS, "admin"} - {password}:
            assert log_in(slug, other)[1] == 401
        assert password not in caplog.text
        assert sql("SELECT count(*) FROM core_audit_log WHERE summary LIKE %s", f"%{password}%")[0] == 0


def test_a_first_password_opens_nothing_until_it_is_changed(add_city, first_passwords_must_change):
    first = add_city("oakridge")["initial_admin_password"]
    client, status = log_in("oakridge", first)
    assert status == 200
    assert ok(client.get("/api/me"))["must_change_password"] is True
    for method, path in (("GET", "/api/modules"), ("GET", "/api/users"), ("POST", "/api/reauth"), ("POST", "/api/session/extend")):
        refused = client.request(method, path, json={"password": first} if method == "POST" else None)
        assert refused.status_code == 403 and "your own password" in refused.json()["detail"], path

    ok(client.post("/api/change-password", json={"current_password": first, "new_password": NEW}))
    assert ok(client.get("/api/me"))["must_change_password"] is False
    ok(client.get("/api/modules"))
    assert log_in("oakridge", first)[1] == 401


def test_someone_with_a_first_password_can_sign_out(add_city, first_passwords_must_change):
    client, _ = log_in("oakridge", add_city("oakridge")["initial_admin_password"])
    ok(client.post("/api/logout"))
    assert client.get("/api/me").status_code == 401
