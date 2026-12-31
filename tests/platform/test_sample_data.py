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

"""Sample records belong to demo sites. A city's own setup is what survives a restart."""

from __future__ import annotations

from tests.support.payments import ok, sql

SAMPLE_TABLES = (
    "permit_types", "permit_uses", "contractor_licenses", "recurring_compliance_programs",
    "city_community_resources", "city_board_members", "city_locations", "city_pages", "city_quick_links",
    "city_forms", "blog_categories", "blog_posts", "public_works_orders",
)


def restart():
    from app.setup.startup import bootstrap_tenant_schema

    bootstrap_tenant_schema("default", "public")


def counts():
    return {table: sql(f"SELECT count(*) FROM {table}")[0] for table in SAMPLE_TABLES}


def test_a_new_city_starts_without_sample_records(api_client):
    restart()
    assert counts() == dict.fromkeys(SAMPLE_TABLES, 0)


def test_a_demo_site_starts_with_sample_records(api_client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    restart()
    assert all(counts().values()), counts()


def test_a_restart_keeps_a_citys_own_permit_setup(admin_client):
    kind = ok(admin_client.post("/api/permits/admin/types", json={"name": "Building Permit"}), 201)["id"]
    ok(admin_client.post("/api/permits/admin/uses", json={"permit_type_id": kind, "name": "Fence"}), 201)
    restart()
    catalog = ok(admin_client.get("/api/permits/public/catalog"))
    assert [t["name"] for t in catalog["types"]] == ["Building Permit"]
    assert [u["name"] for u in catalog["uses"]] == ["Fence"]
