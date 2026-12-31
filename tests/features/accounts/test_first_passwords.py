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
    for name in ("DOCKETHALL_TEST_PG", "DEMO_MODE", "ALLOW_DEFAULT_ADMIN_PASSWORD"):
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


def test_a_temporary_password_opens_nothing_until_it_is_changed(admin_client):
    """Whatever the server allows for its own built-in password, one an administrator was shown is always replaced."""
    made = ok(admin_client.post("/api/users", json={"username": "new.hire", "role": "admin_staff"}), 201)
    for temporary in (made["generated_password"], None):
        if temporary is None:  # and again after an administrator resets it
            temporary = ok(admin_client.post(f"/api/users/{made['id']}/reset-password"))["generated_password"]
        client = browser()
        ok(client.post("/api/login", json={"username": "new.hire", "password": temporary}))
        assert ok(client.get("/api/me"))["must_change_password"] is True
        refused = client.get("/api/modules")
        assert refused.status_code == 403 and "your own password" in refused.json()["detail"]
        ok(client.post("/api/change-password", json={"current_password": temporary, "new_password": NEW}))
        assert ok(client.get("/api/me"))["must_change_password"] is False
        ok(client.get("/api/modules"))


def test_the_built_in_password_may_stay_only_where_the_server_allows_it(admin_client, monkeypatch):
    assert ok(admin_client.get("/api/me"))["must_change_password"] is False
    monkeypatch.delenv("DOCKETHALL_TEST_PG")
    monkeypatch.delenv("ALLOW_DEFAULT_ADMIN_PASSWORD", raising=False)
    assert ok(admin_client.get("/api/me"))["must_change_password"] is True
    monkeypatch.setenv("ALLOW_DEFAULT_ADMIN_PASSWORD", "true")
    assert ok(admin_client.get("/api/me"))["must_change_password"] is False


def test_a_temporary_password_is_looked_up_and_retired_for_its_own_account_only(admin_client):
    from app.auth import user_queries
    from app.db import pool

    hires = [ok(admin_client.post("/api/users", json={"username": name, "role": "admin_staff"}), 201)
             for name in ("first.hire", "second.hire")]
    with pool.connection() as conn:
        assert user_queries.has_temporary_password(conn, hires[0]["id"]) is True
        assert user_queries.has_temporary_password(conn, ok(admin_client.get("/api/me"))["id"]) is False
        user_queries.retire_password(conn, hires[0]["id"], "nobody-knows-this")
    statuses = [browser().post("/api/login", json={"username": h["username"], "password": h["generated_password"]}).status_code
                for h in hires]
    assert statuses == [401, 200]


@pytest.mark.parametrize(("server", "password"), [
    ({"MANAGED_HOSTING": "true"}, "random"),
    ({"MANAGED_HOSTING": "true", "DEMO_MODE": "true"}, "admin"),
    ({"MANAGED_HOSTING": "true", "DOCKETHALL_TEST_PG": "1"}, "admin"),
    ({"ALLOW_DEFAULT_ADMIN_PASSWORD": "true"}, "admin"),
    ({}, "refused"),
])
def test_only_a_demo_or_a_server_that_allows_it_starts_with_the_built_in_password(monkeypatch, server, password):
    """For a server that was given no first password."""
    from app.auth import schema

    for name in ("MANAGED_HOSTING", "DEMO_MODE", "DOCKETHALL_TEST_PG", "ALLOW_DEFAULT_ADMIN_PASSWORD",
                 "ADMIN_INITIAL_PASSWORD", "ADMIN_INITIAL_PASSWORD_FILE"):
        monkeypatch.delenv(name, raising=False)
    for name, value in server.items():
        monkeypatch.setenv(name, value)
    given = []
    monkeypatch.setattr(schema, "_add_admin", lambda conn, first, must_change: given.append((first, must_change)))
    if password == "refused":
        with pytest.raises(RuntimeError, match="must be configured before first startup"):
            schema.add_defaults(None)
        assert given == []
        return
    schema.add_defaults(None)
    [(first, must_change)] = given
    if password == "admin":
        assert (first, must_change) == ("admin", True)
    else:
        assert len(first) >= 24 and first != "admin" and must_change is False
