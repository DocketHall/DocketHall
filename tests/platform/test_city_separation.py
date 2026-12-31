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


"""Cities that share a server: how they are added, and that work for one never lands in another."""

import psycopg
import pytest

from tests.support.payments import ok, sql
from tests.support.platform import another_city, browser, while_changing
from tests.support.platform import nothing_leaves_this_computer, outside_calls_blocked  # noqa: F401

PLATFORM = {"X-Platform-Token": "token"}


@pytest.fixture()
def add_city(api_client, monkeypatch):
    monkeypatch.setenv("PLATFORM_ADMIN_TOKEN", "token")
    return lambda **body: browser().post("/api/platform/tenants", headers=PLATFORM, json={"slug": "oakridge", **body})


def _schemas():
    return sql("SELECT array_agg(nspname::text) FROM pg_namespace WHERE nspname LIKE 'tenant%%'")[0] or []


@pytest.mark.parametrize("other", [("oakridge", ""), ("elsewhere", "city.example.com")])
def test_a_name_or_address_taken_at_the_same_moment_is_refused(add_city, other):
    slug, domain = other
    res, = while_changing(
        "INSERT INTO public.platform_tenants (slug, schema_name, display_name, custom_domain, status) "
        "VALUES (%s, 'elsewhere', 'Oakridge', %s, 'active')",
        (slug, domain), lambda: add_city(custom_domain="city.example.com"))
    assert res.status_code == 409
    assert _schemas() == []


def test_a_city_cannot_be_moved_to_the_address_of_another(add_city):
    ok(add_city(custom_domain="city.example.com"), 201)
    ok(add_city(slug="elsewhere"), 201)
    assert browser().patch("/api/platform/tenants/elsewhere", headers=PLATFORM, json={"custom_domain": "city.example.com"}).status_code == 409


@pytest.mark.parametrize("domain", ["https://city.example.com", "city.example.com/path", "city.example.com:8080", "city\n.example.com", "-x.com"])
def test_a_city_address_must_be_a_plain_host_name(add_city, domain):
    assert add_city(custom_domain=domain).status_code == 400
    ok(add_city(custom_domain=" City.Example.com "), 201)
    change = lambda value: browser().patch("/api/platform/tenants/oakridge", headers=PLATFORM, json={"custom_domain": value})  # noqa: E731
    assert change(domain).status_code == 400
    assert ok(change(" Town.Example.com "))["custom_domain"] == "town.example.com"


def _change(slug, **body):
    return browser().patch(f"/api/platform/tenants/{slug}", headers=PLATFORM, json=body)


def _statuses():
    return {c["slug"]: c["status"] for c in ok(browser().get("/api/platform/tenants", headers=PLATFORM))}


def test_a_suspended_city_cannot_be_opened(api_client, monkeypatch):
    with another_city(monkeypatch) as (slug, _):
        visitor = browser(**{"X-Tenant-Slug": slug})
        ok(visitor.get("/api/modules/public"))
        ok(_change(slug, status="suspended"))
        assert visitor.get("/api/modules/public").status_code == 404


def test_adding_a_city_does_not_reopen_a_suspended_one(add_city):
    ok(add_city(), 201)
    ok(_change("oakridge", status="suspended"))
    ok(add_city(slug="elsewhere"), 201)
    assert _statuses() == {"default": "active", "oakridge": "suspended", "elsewhere": "active"}


def test_a_city_is_only_active_or_suspended(add_city):
    ok(add_city(), 201)
    assert _change("oakridge", status="closed").status_code == 400
    assert _change("elsewhere", status="suspended").status_code == 404
    assert _statuses() == {"default": "active", "oakridge": "active"}


@pytest.fixture()
def city(api_client, monkeypatch):
    from app import tenancy

    with another_city(monkeypatch) as (slug, schema), tenancy.tenant_context(slug, schema):
        yield slug, schema


def _search_path(conn):
    return conn.execute("SHOW search_path").fetchone()[0]


def test_a_connection_finds_the_tables_of_the_city_it_is_used_for(city, one_connection):
    from app import tenancy
    from app.db import FailedTransactionError, pool, raw_connection

    add = "INSERT INTO blog_categories (slug, name) VALUES (%s, %s)"
    with pool.connection() as first:
        assert _search_path(first) == city[1]
        first.execute(add, ("parks", "Parks"))
    with raw_connection() as same:
        assert same is first and _search_path(same) == "public"
    with tenancy.tenant_context("default", "public"), pool.connection() as same:
        assert same is first and _search_path(same) == "public"
        assert same.execute("SELECT count(*) FROM blog_categories WHERE slug = 'parks'").fetchone()[0] == 0
    assert sql("SELECT count(*) FROM blog_categories WHERE slug = 'parks'")[0] == 1

    with pytest.raises(FailedTransactionError), pool.connection() as same:
        same.execute(add, ("lost", "Lost"))
        with pytest.raises(psycopg.Error):
            same.execute("SELECT 1/0")
    with pool.connection() as same:
        assert same is first and _search_path(same) == city[1]
        assert same.execute("SELECT count(*) FROM blog_categories WHERE slug = 'lost'").fetchone()[0] == 0


def test_the_same_city_again_needs_no_change_of_the_connection(city, monkeypatch):
    from app import db

    asked, run = [], db._Connection.execute
    monkeypatch.setattr(db._Connection, "execute", lambda self, *args: (asked.append(args[0]), run(self, *args))[1])
    with db._raw_pool.connection() as conn:
        db._use_schema(conn, city[1])
        asked.clear()
        db._use_schema(conn, city[1])
        assert not asked
        db._use_schema(conn, "public")
        assert len(asked) == 1


def test_work_without_a_city_is_refused_only_where_there_are_several(api_client, monkeypatch):
    from app import tenancy
    from app.db import pool
    from app.db.tenant_state import NoCityError

    monkeypatch.setenv("MULTI_TENANT", "true")
    with pytest.raises(NoCityError), pool.connection():
        pass
    with pytest.raises(NoCityError):
        tenancy.tenant_object_key("plans/a.pdf")
    with tenancy.tenant_context("default", "public"), pool.connection():
        assert tenancy.tenant_object_key("plans/a.pdf") == "plans/a.pdf"
    monkeypatch.setenv("MULTI_TENANT", "false")
    with pool.connection() as conn:
        assert _search_path(conn) == "public"


def test_mail_sent_in_the_background_belongs_to_the_city_that_asked(city, monkeypatch):
    from app import tenancy
    from app.messages import mail, mail_server, outbox

    seen = []
    monkeypatch.setattr(mail_server, "send_smtp_mail",
                        lambda *args, **_: seen.append((tenancy.get_current_tenant_slug(), args[5])))
    monkeypatch.setattr("app.messages.mail_server.get_smtp_config", lambda conn: ("h", 587, "a@b.c", "p", ""))
    mail.send_direct_email(["pat@example.com"], "From the new city", "Body")
    with tenancy.tenant_context("default", "public"):
        assert outbox.dispatch_due() == 0
    assert outbox.dispatch_due() == 1
    assert seen == [(city[0], "[Oakridge] From the new city")]


def test_a_server_with_several_cities_must_be_told_which_one(monkeypatch):
    from app.db import tenant_state

    monkeypatch.setenv("MULTI_TENANT", "false")
    assert (tenant_state.has_city(), tenant_state.get_current_tenant_schema()) == (True, "public")
    monkeypatch.setenv("MULTI_TENANT", "true")
    assert not tenant_state.has_city()
    with pytest.raises(tenant_state.NoCityError):
        tenant_state.get_current_tenant_schema()
    with tenant_state.tenant_context("oakridge", "tenant_oakridge"):
        assert (tenant_state.has_city(), tenant_state.get_current_tenant_schema()) == (True, "tenant_oakridge")


def test_a_name_that_cannot_be_a_citys_schema_is_never_used():
    from app.db import tenant_state

    token = tenant_state._current_schema.set("public; DROP SCHEMA public")
    try:
        with pytest.raises(RuntimeError):
            tenant_state.get_current_tenant_schema()
    finally:
        tenant_state._current_schema.reset(token)


def test_a_server_with_one_city_has_one_address(monkeypatch):
    from app import tenancy

    for name, value in (("MULTI_TENANT", "false"), ("APP_BASE_URL", "https://city.example.com"), ("TENANT_BASE_DOMAIN", "cities.example.com")):
        monkeypatch.setenv(name, value)
    with tenancy.tenant_context("oakridge", "tenant_oakridge"):
        assert tenancy.resolve_tenant_base_url() == "https://city.example.com"


def test_a_connection_that_already_finds_the_citys_tables_is_not_asked_again():
    from app import db

    class Connection:
        autocommit = True

        def __init__(self):
            self.schema, self.asked = "tenant_oakridge", 0

        def execute(self, _query):
            self.asked += 1

    conn = Connection()
    db._use_schema(conn, "tenant_oakridge")
    assert conn.asked == 0
    db._use_schema(conn, "tenant_elmwood")
    assert (conn.asked, conn.schema) == (1, "tenant_elmwood")
