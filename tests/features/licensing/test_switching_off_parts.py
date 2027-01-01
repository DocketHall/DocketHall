# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""A city can switch off each part of licensing by itself."""

from tests.support.payments import sql


def test_each_part_has_its_own_pages(admin_client):
    sql("""UPDATE core_modules SET features = '{"renewals": false, "contractors": false}' WHERE module_id = 'permits' RETURNING 1""")
    [permits] = [m for m in admin_client.get("/api/modules").json()["modules"] if m["id"] == "permits"]
    pages = {item["section"] for group in permits["nav_groups"] for item in group["items"]}
    assert "compliance-programs" in pages
    assert not {"contractors", "renewals", "license-fees", "my-account/contractor"} & pages
