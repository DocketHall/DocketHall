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

"""Pick-a-Spot is made for one city: who has it, who sees it, and how a city that used it before keeps it."""
import json

import pytest

from app import city_modules, docs, migrations, registry
from app.db import pool
from app.modules.spots import MIGRATIONS
from tests.support.backup import download_archive, rebuild, restore, rows
from tests.support.payments import ok, sql

MAPS = "/api/calendar/spots/maps"
GUIDES = {"manage-spot-orders", "set-up-spot-sales", "reserve-a-spot"}


def _as_before(features, *, enabled=True, with_map=True):
    """The city as an earlier release left it, when this was a switch of the reservations module."""
    sql("DELETE FROM core_modules WHERE module_id = 'spots'")
    sql("DELETE FROM schema_migrations WHERE version LIKE 'spots:%%'")
    sql("UPDATE core_modules SET enabled = %s, features = %s::jsonb WHERE module_id = 'reservations'", enabled, json.dumps(features))
    if with_map:
        sql("INSERT INTO spot_maps (name) VALUES ('Harbor')")


def _has_it():
    """None without the module, otherwise whether it is on."""
    row = sql("SELECT enabled FROM core_modules WHERE module_id = 'spots'")
    return row and row[0]


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ({"features": {}}, True),
        ({"features": {"spot_reservations": True}}, True),
        ({"features": {"spot_reservations": False}}, False),
        ({"features": {}, "enabled": False}, False),
        ({"features": {"spot_reservations": True}, "with_map": False}, None),
    ],
)
def test_an_upgrade_keeps_it_as_it_was_in_a_city_that_set_it_up(admin_client, before, after):
    _as_before(**before)
    migrations.run_migrations(registry.module_migrations())
    assert _has_it() is after
    assert [m["name"] for m in ok(admin_client.get(MAPS))] == ["Harbor"] if after else admin_client.get(MAPS).status_code == 404


@pytest.mark.parametrize("made_before", [True, False])
def test_an_older_backup_brings_it_back(admin_client, made_before):
    _as_before({"spot_reservations": True})
    archive = download_archive(admin_client)
    if not made_before:
        # Made by this release, after the city gave the module up.
        applied = rows(archive, "schema_migrations")
        applied.append({"version": f"spots:{MIGRATIONS[0].version}", "name": "x", "applied_at": applied[0]["applied_at"]})
        archive = rebuild(archive, tables={"schema_migrations": applied})
    ok(restore(admin_client, archive))
    assert _has_it() is (True if made_before else None)


def test_it_works_with_the_reservations_module_off_and_hides_with_its_card(admin_client, anon_client):
    ok(admin_client.patch("/api/modules/admin/reservations", json={"enabled": False}))
    ok(admin_client.get(MAPS))
    ok(anon_client.get("/api/calendar/spots/public"))
    sql("INSERT INTO agenda_preferences (id) VALUES (1) ON CONFLICT DO NOTHING")
    sql("UPDATE agenda_preferences SET home_hidden_cards = '[\"reservations\"]'")
    assert anon_client.get("/api/calendar/spots/public").status_code == 404


def test_other_cities_do_not_see_its_guides(admin_client, anon_client):
    def shown(client, path):
        return {g["slug"] for g in ok(client.get(path))} & GUIDES

    assert shown(admin_client, "/api/docs") == GUIDES
    assert shown(anon_client, "/api/docs/public") == {"reserve-a-spot"}
    ok(admin_client.patch("/api/modules/admin/spots", json={"enabled": False}))
    assert shown(anon_client, "/api/docs/public") == set()
    city_modules.change("take", "spots", "default")
    assert shown(admin_client, "/api/docs") == set()
    assert docs.builtin_guides().keys() >= GUIDES


def test_a_permit_sold_with_a_spot_says_so_and_is_not_renewed(admin_client):
    with pool.connection() as conn:
        spot = conn.execute(
            "WITH m AS (INSERT INTO spot_maps (name) VALUES ('Harbor') RETURNING id), "
            "g AS (INSERT INTO spot_groups (map_id) SELECT id FROM m RETURNING id, map_id) "
            "INSERT INTO spots (map_id, group_id, label) SELECT map_id, id, '1' FROM g RETURNING id"
        ).fetchone()[0]
        permit = conn.execute(
            "INSERT INTO permits (permit_number, applicant_name) VALUES ('PRM-SPOT', 'Pat') RETURNING id"
        ).fetchone()[0]
        order = conn.execute(
            "WITH p AS (INSERT INTO spot_periods (name, sales_open_at, starts_at, ends_at) "
            "VALUES ('Season', now(), now(), now() + interval '30 days') RETURNING id) "
            "INSERT INTO spot_orders (order_number, period_id, buyer_name) SELECT 'S-1', id, 'Pat' FROM p RETURNING id"
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO spot_bookings (order_id, spot_id, starts_at, ends_at, permit_id) "
            "VALUES (%s, %s, now(), now() + interval '30 days', %s)", (order, spot, permit),
        )
        assert registry.permits_sold_by_modules(conn) == {permit}
