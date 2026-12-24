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

"""The tables a new city is made from (new_city.py)."""

from contextlib import contextmanager

import pytest

from app import migrations, new_city, registry
from app.db import pool
from app.startup import bootstrap_tenant_schema
from tests.support.catalog import differences, read_catalog


@contextmanager
def _schema(name):
    """An empty schema, gone again afterwards."""
    with pool.connection() as conn, conn.transaction(force_rollback=True):
        conn.execute(f"CREATE SCHEMA {name}")
        conn.execute(f"SET LOCAL search_path TO {name}")
        yield conn


@pytest.fixture()
def made_new(api_client):
    """What the new CREATE TABLE statements make."""
    with _schema("tenant_made_new") as conn:
        conn.execute(migrations._MIGRATIONS_TABLE_SQL)
        new_city.create_tables(conn, registry.get_all_registered_modules())
        return read_catalog(conn, "tenant_made_new")


def test_the_new_tables_are_the_ones_the_startup_sql_and_migrations_make(made_new):
    """Only the order of columns may differ."""
    with pool.connection() as conn:
        conn.execute("CREATE SCHEMA tenant_made_old")
    bootstrap_tenant_schema("made_old", "tenant_made_old")
    with pool.connection() as conn:
        made_old = read_catalog(conn, "tenant_made_old")
    kinds = [kind for kind, _ in made_old]
    assert kinds.count("table or view") > 100 and kinds.count("index") > 100 and kinds.count("constraint") > 200
    found = differences(made_old, made_new, ("old", "new"))
    assert not found, f"The new tables differ from the old ones:\n{found}"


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
def test_the_comparison_sees_a_change(made_new, change, expected):
    with _schema("tenant_changed") as conn:
        conn.execute(migrations._MIGRATIONS_TABLE_SQL)
        new_city.create_tables(conn, registry.get_all_registered_modules())
        conn.execute(change)
        changed = read_catalog(conn, "tenant_changed")
    assert expected in differences(made_new, changed, ("old", "new"))


def test_a_module_added_later_makes_the_same_tables(made_new):
    """Whichever module a new city was made without, its tables work, and adding the module completes them."""
    modules = registry.get_all_registered_modules()
    for added in (m for m in modules if m.tables):
        with _schema("tenant_without_one") as conn:
            conn.execute(migrations._MIGRATIONS_TABLE_SQL)
            new_city.create_tables(conn, [m for m in modules if m is not added])
            conn.execute(added.tables)
            new_city.link_tables(conn, modules)
            found = differences(made_new, read_catalog(conn, "tenant_without_one"), ("all at once", "added later"))
        assert not found, f"Adding {added.id} later makes other tables:\n{found}"


def test_a_number_that_names_nothing_is_cleared_when_the_other_module_is_added(api_client):
    modules = registry.get_all_registered_modules()
    [permits] = [m for m in modules if m.id == "permits"]
    with _schema("tenant_without_permits") as conn:
        new_city.create_tables(conn, [m for m in modules if m is not permits])
        conn.execute("INSERT INTO spot_maps (name, permit_type_id) VALUES ('Racks', 7)")
        conn.execute(permits.tables)
        new_city.link_tables(conn, modules)
        assert conn.execute("SELECT permit_type_id FROM spot_maps").fetchone()["permit_type_id"] is None
