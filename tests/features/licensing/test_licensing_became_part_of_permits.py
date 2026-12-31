# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Licensing was a module of its own. A city that had switched it off, or part of it, still has that off."""

import json

import pytest

from app import registry
from app.db import pool
from app.modules.permits.migrations import MIGRATIONS
from tests.support.payments import sql

PARTS = ("contractors", "compliance_programs", "renewals")


@pytest.mark.parametrize(("was", "on"), [
    ((True, {}), (True, True, True)),
    ((True, {"compliance_programs": False}), (True, False, True)),
    ((False, {"contractors": True}), (False, False, False)),
])
def test_what_was_off_stays_off(api_client, was, on):
    enabled, features = was
    sql("UPDATE core_modules SET features = '{\"reports\": false}' WHERE module_id = 'permits' RETURNING 1")
    sql("INSERT INTO core_modules (module_id, enabled, features) VALUES ('licensing', %s, %s) RETURNING 1", enabled, json.dumps(features))
    change = next(m for m in MIGRATIONS if m.name == "licensing_is_part_of_permits")
    for _ in range(2):  # again after a restore, when nothing is left to do
        with pool.connection() as conn:
            change.apply(conn)
    switches = registry.get_module_features("permits")
    assert tuple(switches[part] for part in PARTS) == on
    assert switches["reports"] is False
    assert sql("SELECT count(*) AS n FROM core_modules WHERE module_id = 'licensing'")[0] == 0


def test_each_part_has_its_own_pages(admin_client):
    sql("""UPDATE core_modules SET features = '{"renewals": false, "contractors": false}' WHERE module_id = 'permits' RETURNING 1""")
    [permits] = [m for m in admin_client.get("/api/modules").json()["modules"] if m["id"] == "permits"]
    pages = {item["section"] for group in permits["nav_groups"] for item in group["items"]}
    assert "compliance-programs" in pages
    assert not {"contractors", "renewals", "license-fees", "my-account/contractor"} & pages
