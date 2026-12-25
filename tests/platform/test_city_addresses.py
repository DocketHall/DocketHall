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

from tests.support.payments import sql
from tests.support.platform import another_city


@pytest.mark.parametrize("key", ["records\\1.pdf", "records/\x1f.pdf", "records/\x7f.pdf"])
def test_a_file_name_with_unsafe_characters_is_refused(key):
    from app.tenancy import strip_tenant_prefix, tenant_object_key

    for check in (tenant_object_key, strip_tenant_prefix):
        with pytest.raises(ValueError):
            check(key)
        assert check("records/a b.pdf") == "records/a b.pdf"  # a space is fine


@pytest.mark.parametrize("domain", ["city.example.gov\x7f", "\ncity.example.gov", "city.example.gov\x1f"])
def test_a_web_address_with_hidden_characters_is_refused(domain):
    from app.tenancy import _validate_custom_domain
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as refused:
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
    from app.tenant_state import get_current_tenant_schema, tenant_context

    with pytest.raises(ValueError), tenant_context("oak", name):
        pass
    assert get_current_tenant_schema() == "public"
