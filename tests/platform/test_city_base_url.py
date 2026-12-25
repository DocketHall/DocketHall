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

"""Each city's links use its own address."""

from __future__ import annotations

import os
import unittest
from unittest.mock import MagicMock, patch

from tests.support.payments import sql
from tests.support.platform import another_city


def test_a_suspended_citys_own_domain_is_not_used_in_links(api_client, monkeypatch):
    from app.tenancy import resolve_tenant_base_url, tenant_context

    monkeypatch.setenv("APP_BASE_URL", "https://portal.example.com")
    monkeypatch.setenv("TENANT_BASE_DOMAIN", "example.com")
    with another_city(monkeypatch) as city:
        sql("UPDATE public.platform_tenants SET custom_domain = 'oakridge.example.gov' WHERE slug = 'oakridge'")
        with tenant_context(*city):
            assert resolve_tenant_base_url() == "https://oakridge.example.gov"
        sql("UPDATE public.platform_tenants SET status = 'suspended' WHERE slug = 'oakridge'")
        with tenant_context(*city):
            assert resolve_tenant_base_url() == "https://oakridge.example.com"


class CityBaseUrlTests(unittest.TestCase):
    def test_each_city_has_its_own_base_url(self):
        from app.tenancy import resolve_tenant_base_url, tenant_context

        env = {
            "APP_BASE_URL": "https://portal.example.com",
            "MULTI_TENANT": "true",
            "TENANT_BASE_DOMAIN": "example.com",
        }
        with patch.dict(os.environ, env, clear=False):
            with tenant_context("oak_ridge", "tenant_oak_ridge"):
                mock_conn = MagicMock()
                mock_conn.__enter__.return_value = mock_conn
                mock_conn.execute.return_value.fetchone.return_value = ("oakridge.gov",)
                with patch("app.tenancy.raw_connection", return_value=mock_conn):
                    self.assertEqual(resolve_tenant_base_url(), "https://oakridge.gov")

                mock_conn.execute.return_value.fetchone.return_value = ("",)
                with patch("app.tenancy.raw_connection", return_value=mock_conn):
                    self.assertEqual(resolve_tenant_base_url(), "https://oak-ridge.example.com")


def test_the_default_city_uses_the_sites_own_address(api_client, monkeypatch):
    from app.tenancy import resolve_tenant_base_url

    monkeypatch.setenv("APP_BASE_URL", "https://portal.example.com")
    monkeypatch.setenv("TENANT_BASE_DOMAIN", "example.com")
    with another_city(monkeypatch):
        assert resolve_tenant_base_url() == "https://portal.example.com"
