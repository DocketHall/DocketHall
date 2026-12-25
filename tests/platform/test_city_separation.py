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


def test_a_connection_is_handed_back_without_the_citys_schema(city):
    from app.db import FailedTransactionError, pool

    with pool.connection() as conn:
        assert _search_path(conn) == city[1]
        conn.execute("INSERT INTO blog_categories (slug, name) VALUES ('parks', 'Parks')")
    assert _search_path(conn) == "public"
    conn.commit()
    assert sql("SELECT count(*) FROM blog_categories WHERE slug = 'parks'")[0] == 1

    with pytest.raises(FailedTransactionError), pool.connection() as conn:
        conn.execute("INSERT INTO blog_categories (slug, name) VALUES ('lost', 'Lost')")
        with pytest.raises(psycopg.Error):
            conn.execute("SELECT 1/0")
    assert not conn.closed
    assert _search_path(conn) == "public"
    conn.commit()
    assert sql("SELECT count(*) FROM blog_categories WHERE slug = 'lost'")[0] == 0


def test_mail_sent_in_the_background_belongs_to_the_city_that_asked(city, monkeypatch):
    from app import mail, mail_server, outbox, tenancy

    seen = []
    monkeypatch.setattr(mail_server, "send_smtp_mail",
                        lambda *args, **_: seen.append((tenancy.get_current_tenant_slug(), args[5])))
    monkeypatch.setattr("app.mail_server.get_smtp_config", lambda conn: ("h", 587, "a@b.c", "p", ""))
    mail.send_direct_email(["pat@example.com"], "From the new city", "Body")
    with tenancy.tenant_context("default", "public"):
        assert outbox.dispatch_due() == 0
    assert outbox.dispatch_due() == 1
    assert seen == [(city[0], "From the new city")]


@pytest.mark.parametrize(("sent", "used"), [("https", "https"), ("http", "http"), ("javascript", "http"), ("https, http", "https")])
def test_only_web_schemes_are_taken_from_a_forwarded_request(monkeypatch, sent, used):
    from app.mail import get_app_base_url
    from starlette.requests import Request

    monkeypatch.delenv("APP_BASE_URL", raising=False)
    monkeypatch.setenv("ALLOWED_HOSTS", "city.example.com")
    request = Request({"type": "http", "method": "GET", "path": "/", "scheme": "http", "server": ("x", 80), "query_string": b"",
                       "headers": [(b"host", b"city.example.com"), (b"x-forwarded-proto", sent.encode())]})
    assert get_app_base_url(request, require_configured=False) == f"{used}://city.example.com"
