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

"""Requests that need a utility account and its bills take the account first, so they cannot block each other forever."""
"""Which city a web address belongs to, and which files it may name."""

import pytest

from tests.support.payments import ok, sql
from tests.support.platform import another_city, browser


@pytest.mark.parametrize("key", ["records\\1.pdf", "records/\x1f.pdf", "records/\x7f.pdf"])
def test_a_file_name_with_unsafe_characters_is_refused(key):
    from app.tenancy import strip_tenant_prefix, tenant_object_key

    for check in (tenant_object_key, strip_tenant_prefix):
        with pytest.raises(ValueError):
            check(key)
        assert check("records/a b.pdf") == "records/a b.pdf"  # a space is fine


@pytest.mark.parametrize("domain", ["city.example.gov\x7f", "\ncity.example.gov", "city.example.gov\x1f"])
def test_a_web_address_with_hidden_characters_is_refused(domain):
    from app.tenancy.hosted_cities import _validate_custom_domain
    from app.refusals import Refusal

    with pytest.raises(Refusal) as refused:
        _validate_custom_domain(domain)
    assert refused.value.status_code == 400


def test_only_a_name_directly_under_the_shared_address_finds_a_city(api_client, monkeypatch):
    from app.tenancy import resolve_tenant_for_request

    with another_city(monkeypatch) as city:
        monkeypatch.setenv("TENANT_BASE_DOMAIN", "cities.example.com")
        assert resolve_tenant_for_request("oakridge.cities.example.com") == city
        for host in ("oakridge.example.com", "oakridge-cities.example.com", "oakridge.others.example.com", "oakridge.cities.example.com.evil.example",
                     "www.oakridge.cities.example.com", "elmwood.cities.example.com"):
            assert resolve_tenant_for_request(host) != city, host
        monkeypatch.setenv("TENANT_BASE_DOMAIN", "")
        assert resolve_tenant_for_request("oakridge.cities.example.com") != city


@pytest.mark.parametrize(("status", "answers"), [("active", True), ("suspended", False)])
def test_a_citys_own_domain_answers_only_while_the_city_is_active(api_client, monkeypatch, status, answers):
    from app.tenancy import resolve_tenant_for_request

    with another_city(monkeypatch) as city:
        sql("UPDATE public.platform_tenants SET custom_domain = 'oakridge.example.gov', status = %s WHERE slug = 'oakridge'", status)
        assert (resolve_tenant_for_request("oakridge.example.gov") == city) is answers


def test_the_city_header_counts_only_when_the_server_allows_it(api_client, monkeypatch):
    from app.tenancy import resolve_tenant_for_request

    with another_city(monkeypatch) as city:
        assert resolve_tenant_for_request("other.example.com", city[0]) == city
        monkeypatch.setenv("ALLOW_TENANT_HEADER", "false")
        assert resolve_tenant_for_request("other.example.com", city[0]) != city


@pytest.mark.parametrize("name", ["public", "admin", "Oak ridge", "../oakridge", "", "oak\x00ridge"])
def test_reserved_and_malformed_names_are_no_city(api_client, monkeypatch, name):
    from app.tenancy import resolve_active_tenant_by_slug

    with another_city(monkeypatch) as city:
        assert resolve_active_tenant_by_slug("OAKRIDGE") == city
        assert resolve_active_tenant_by_slug(name) is None


@pytest.mark.parametrize("name", ["", "information_schema", "tenant_Oak", "tenant_oak; DROP SCHEMA public", "public, tenant_oak"])
def test_only_a_citys_own_tables_can_be_chosen(name):
    from app.db.tenant_state import get_current_tenant_schema, tenant_context

    with pytest.raises(ValueError), tenant_context("oak", name):
        pass
    assert get_current_tenant_schema() == "public"


def test_an_address_the_server_does_not_know_is_no_city(api_client, monkeypatch):
    from app.tenancy import resolve_tenant_for_request

    with another_city(monkeypatch):
        assert resolve_tenant_for_request("unknown.example.org") is None
        assert resolve_tenant_for_request("localhost:8080") == ("default", "public")
        monkeypatch.setenv("MANAGED_HOSTING", "true")
        assert resolve_tenant_for_request("localhost:8080") is None


def test_the_default_city_is_found_by_name_and_a_suspended_city_is_not(api_client, monkeypatch):
    from app.tenancy import list_active_tenants, resolve_active_tenant_by_slug

    with another_city(monkeypatch) as city:
        assert resolve_active_tenant_by_slug("default") == ("default", "public")
        assert city in list_active_tenants()
        sql("UPDATE public.platform_tenants SET status = 'suspended' WHERE slug = 'oakridge'")
        assert resolve_active_tenant_by_slug("oakridge") is None
        assert city not in list_active_tenants()


def test_a_web_address_may_be_as_long_as_the_internet_allows():
    from app.tenancy.hosted_cities import _validate_custom_domain

    longest = ".".join(["a" * 63] * 3 + ["b" * 61])
    assert len(longest) == 253 and _validate_custom_domain(longest) == longest


def platform(method, path="", **body):
    return browser().request(method, f"/api/platform/tenants{path}", headers={"X-Platform-Token": "token"}, json=body)


def test_a_new_city_is_named_and_its_web_address_is_its_alone(api_client, monkeypatch):
    with another_city(monkeypatch):
        ok(platform("POST", slug="elmwood", display_name="City of Elmwood", custom_domain="elm.example.gov"), 201)
        branding = browser(**{"X-Tenant-Slug": "elmwood"}).get("/api/branding")
        assert ok(branding)["city_title"] == "City of Elmwood"
        again = platform("POST", slug="ashford", custom_domain="elm.example.gov")
        assert (again.status_code, again.json()["detail"]) == (409, "Domain 'elm.example.gov' is already assigned")


def test_a_city_that_fails_to_start_takes_no_other_with_it(api_client, monkeypatch):
    from app import tenancy

    def fail(_conn):
        raise RuntimeError("no password")

    with another_city(monkeypatch):
        sql("INSERT INTO public.platform_tenants (slug, schema_name, display_name, status) "
            "VALUES ('ashford', 'tenant_ashford', 'Ashford', 'provisioning')")
        monkeypatch.setattr(tenancy, "_first_password_cb", fail)
        with pytest.raises(RuntimeError, match="no password"):
            platform("POST", slug="elmwood")
        left = [sql("SELECT count(*) FROM public.platform_tenants WHERE slug = %s", slug)[0] for slug in ("ashford", "elmwood")]
        assert left == [1, 0]


def test_only_the_default_city_cannot_be_suspended(api_client, monkeypatch):
    with another_city(monkeypatch):
        assert platform("PATCH", "/default", status="suspended").status_code == 400
        ok(platform("PATCH", "/default", display_name="Town Hall"))
        ok(platform("PATCH", "/oakridge", status="suspended"))


def test_the_first_city_can_be_asked_for_by_name_whatever_the_list_of_cities_says(api_client, monkeypatch):
    from app.tenancy import resolve_tenant_for_request

    with another_city(monkeypatch):
        sql("UPDATE public.platform_tenants SET status = 'suspended' WHERE slug = 'default'")
        assert resolve_tenant_for_request("other.example.com", "default") == ("default", "public")


def test_clearing_away_an_unfinished_city_leaves_a_working_one(api_client, monkeypatch):
    from app.db import raw_connection
    from app.tenancy import queries

    with another_city(monkeypatch) as (slug, schema), raw_connection() as conn:
        queries.add_unfinished_city(conn, slug="elmwood", schema="tenant_elmwood", display_name="Elmwood", domain="")
        for name in (slug, "elmwood"):
            queries.delete_unfinished_city(conn, name)
        assert queries.active_city(conn, slug)["schema_name"] == schema
        assert not queries.is_slug_taken(conn, "elmwood")


def test_a_city_is_found_by_its_own_name_or_web_address(api_client, monkeypatch):
    from app.db import pool
    from app.tenancy import queries, tenant_context

    with another_city(monkeypatch), tenant_context("default", "public"), pool.connection() as conn:
        cities = {"default": "first.example.gov", "oakridge": "second.example.gov"}
        for slug, domain in cities.items():
            conn.execute("UPDATE public.platform_tenants SET custom_domain = %s WHERE slug = %s", (domain, slug))
        for slug, domain in cities.items():
            assert queries.custom_domain(conn, slug)["custom_domain"] == domain
            assert queries.city_details(conn, slug)["custom_domain"] == domain
            assert queries.active_city(conn, slug)["slug"] == slug
            assert queries.active_city_with_domain(conn, domain)["slug"] == slug
            assert queries.is_slug_taken(conn, slug) and queries.is_domain_taken(conn, domain)
        assert not queries.is_slug_taken(conn, "elmwood") and not queries.is_domain_taken(conn, "elm.example.gov")
