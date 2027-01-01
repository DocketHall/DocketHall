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

"""A city can upgrade from every release that is still supported, and restore a backup made with it.

What is saved of each is in tests/releases. This version is saved and loaded back on every run, so the way it is done is
tested before there is a release, and CI offers the result to whoever makes the next one.
"""

import os
from pathlib import Path

import pytest

import supported_releases as releases
from app import migrations, registry, tenancy
from app.setup import new_city, startup
from app.db import pool
from app.migrations import Migration
from tests.support import releases as saved
from tests.support.catalog import differences, read_catalog
from tests.support.migrations import next_version
from tests.support.payments import sql

NEW, NEW_SCHEMA = "brand_new", "tenant_brand_new"


def _city(slug, schema):
    return tenancy.tenant_context(slug, schema)


def _catalog(schema):
    with pool.connection() as conn:
        return read_catalog(conn, schema)


def _none_lost(before, after):
    lost = {name: (count, after[name]) for name, count in before.items() if name in after and after[name] < count}
    assert not lost, f"Rows were lost (before, after): {lost}"


def _upgrade_and_restore(folder, tmp_path):
    """Bring the loaded city up to date, and restore the backup into a new one."""
    modules = registry.get_all_registered_modules()
    with _city(saved.SLUG, saved.SCHEMA), pool.connection() as conn:
        before = saved.count_rows(conn)
        with conn.transaction():
            assert migrations.stored_problems(conn, registry.module_migrations(), registry.folded_migrations()) == []
        with conn.transaction():
            new_city.bring_up_to_date(conn, modules)
        _none_lost(before, saved.count_rows(conn))

    sql(f"CREATE SCHEMA {NEW_SCHEMA}")
    startup.bootstrap_tenant_schema(NEW, NEW_SCHEMA)
    found = differences(_catalog(NEW_SCHEMA), _catalog(saved.SCHEMA), ("a new city", "the upgraded city"))
    assert not found, f"The upgrade leaves other tables than a new city has:\n{found}"

    with _city(NEW, NEW_SCHEMA):
        result = saved.restore_backup(folder, tmp_path)
        assert result["includes_users"] and result["restored_files"] == 1
        with pool.connection() as conn:
            _none_lost(result["row_counts"], saved.count_rows(conn))


@pytest.mark.parametrize("version", releases.direct(releases.read_list()))
def test_a_supported_release_can_be_upgraded_and_its_backup_restored(api_client, tmp_path, version):
    saved.load_database(releases.SAVED / version)
    _upgrade_and_restore(releases.SAVED / version, tmp_path)


def test_this_version_can_be_saved_and_upgraded_later(api_client, tmp_path, monkeypatch):
    # CI keeps this folder, for the person who makes the next release.
    folder = Path(os.environ.get("SAVED_RELEASE_DIR") or tmp_path / "saved")
    saved.make_city()
    made = _catalog(saved.SCHEMA)
    saved.save(folder)
    sql(f"DROP SCHEMA {saved.SCHEMA} CASCADE")
    saved.load_database(folder)
    assert not differences(made, _catalog(saved.SCHEMA), ("as made", "as loaded"))

    # The next release, with changes to the shared tables and to a module's.
    shared = Migration(
        next_version(), "nickname",
        "ALTER TABLE users ADD COLUMN nickname TEXT NOT NULL DEFAULT ''; UPDATE users SET nickname = 'none'",
    )
    gallery = registry._REGISTERED["gallery"]
    of_module = Migration(next_version("gallery"), "year", "ALTER TABLE photo_albums ADD COLUMN year INTEGER")
    monkeypatch.setattr(migrations, "MIGRATIONS", (*migrations.MIGRATIONS, shared))
    monkeypatch.setattr(gallery, "migrations", (*gallery.migrations, of_module))
    _upgrade_and_restore(folder, tmp_path)
    with _city(saved.SLUG, saved.SCHEMA), pool.connection() as conn:
        assert {row["nickname"] for row in conn.execute("SELECT nickname FROM users").fetchall()} == {"none"}
        assert {shared.version, f"gallery:{of_module.version}"} <= migrations.recorded_versions(conn)
