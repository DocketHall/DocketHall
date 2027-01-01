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

"""A module can be added to a city later, and its tables are then the same as in a new city."""

from contextlib import contextmanager

import pytest

from app import registry
from app.setup import new_city
from app.db import pool
from tests.support.catalog import differences, read_catalog


@contextmanager
def _schema(name):
    """An empty schema, gone again afterwards."""
    with pool.connection() as conn, conn.transaction(force_rollback=True):
        conn.execute(f"CREATE SCHEMA {name}")
        conn.execute(f"SET LOCAL search_path TO {name}")
        yield conn


@pytest.fixture()
def made(api_client):
    """The tables of a new city."""
    with _schema("tenant_made") as conn:
        new_city.bring_up_to_date(conn, registry.get_all_registered_modules())
        return read_catalog(conn, "tenant_made")


@pytest.mark.parametrize(("change", "expected"), [
    ("ALTER TABLE spots ALTER COLUMN label TYPE VARCHAR(10)", "column spots.label:"),
    ("ALTER TABLE spots ALTER COLUMN label DROP NOT NULL", "column spots.label:"),
    ("ALTER TABLE spots ALTER COLUMN row_num SET DEFAULT 2", "column spots.row_num:"),
    ("ALTER TABLE spots ADD COLUMN extra TEXT", "column spots.extra: only in new"),
    ("ALTER TABLE photo_albums ALTER CONSTRAINT photo_albums_cover_photo_id_fkey NOT DEFERRABLE", "photo_albums_cover_photo_id_fkey:"),
    ("ALTER TABLE agendas DROP CONSTRAINT agendas_minutes_status_allowed", "agendas_minutes_status_allowed: only in old"),
    ("ALTER TABLE spots RENAME CONSTRAINT spots_pkey TO spots_key", "constraint spots.spots_key: only in new"),
    ("DROP INDEX permits_status_idx", "index permits_status_idx: only in old"),
    ("ALTER SEQUENCE spots_id_seq INCREMENT 2", "sequence spots_id_seq:"),
    ("ALTER TABLE core_job_runs SET UNLOGGED", "table or view core_job_runs:"),
])
def test_the_comparison_sees_a_change(made, change, expected):
    with _schema("tenant_changed") as conn:
        new_city.bring_up_to_date(conn, registry.get_all_registered_modules())
        conn.execute(change)
        changed = read_catalog(conn, "tenant_changed")
    assert expected in differences(made, changed, ("old", "new"))


def test_a_module_added_later_makes_the_same_tables(made):
    """Whichever module a new city was made without, its tables work, and adding the module completes them."""
    modules = registry.get_all_registered_modules()
    for added in (m for m in modules if m.tables):
        with _schema("tenant_without_one") as conn:
            new_city.bring_up_to_date(conn, [m for m in modules if m is not added])
            new_city.bring_up_to_date(conn, modules)
            found = differences(made, read_catalog(conn, "tenant_without_one"), ("all at once", "added later"))
        assert not found, f"Adding {added.id} later makes other tables:\n{found}"


def test_a_number_that_names_nothing_is_cleared_when_the_other_module_is_added(api_client):
    modules = registry.get_all_registered_modules()
    [permits] = [m for m in modules if m.id == "permits"]
    with _schema("tenant_without_permits") as conn:
        new_city.bring_up_to_date(conn, [m for m in modules if m is not permits])
        conn.execute("INSERT INTO spot_maps (name, permit_type_id) VALUES ('Racks', 7)")
        new_city.bring_up_to_date(conn, modules)
        assert conn.execute("SELECT permit_type_id FROM spot_maps").fetchone()["permit_type_id"] is None


# Small tables, which are quicker to read whole.
FEW_ROWS = {"spot_maps.permit_type_id", "spot_period_maps.map_id", "photo_albums.cover_photo_id"}


def test_each_foreign_key_has_an_index(api_client):
    """Without one, deleting the row it points to reads the whole table."""
    with pool.connection() as conn:
        found = conn.execute("""
            SELECT c.conrelid::regclass || '.' || a.attname AS name
              FROM pg_constraint c
              JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1]
             WHERE c.contype = 'f' AND c.connamespace = 'public'::regnamespace
               AND NOT EXISTS (SELECT 1 FROM pg_index i WHERE i.indrelid = c.conrelid AND i.indkey[0] = c.conkey[1])
        """).fetchall()
    assert {row["name"] for row in found} == FEW_ROWS
