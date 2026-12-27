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
"""A backup from before a name had to be unique whatever its capitals may hold two of it. It is restored all the same."""

import pytest
from psycopg import errors

from app.modules import find_modules
from app.registry import module_migrations
from app.unique_names import OneOfEach
from tests.support.backup import download_archive, rebuild, restore, rows
from tests.support.payments import ok, sql, uid

# Which modules are registered while tests are collected depends on what was imported before, so they are read here.
ONE_OF_EACH = [m for m in module_migrations(find_modules()) if isinstance(m, OneOfEach)]
NAMES = [name for migration in ONE_OF_EACH for name in migration.names]
# What the update joins, so that no second name is left to change.
JOINED = {"permit_parcels"}


def add_row(table, **values):
    """A row with these values, and with something in every other column that must have a value. Returns its id."""
    needed = sql(
        "SELECT coalesce(array_agg(ARRAY[a.attname, a.atttypid::regtype::text, coalesce(c.confrelid::regclass::text, '')]::text[]), '{}') "
        "FROM pg_attribute a LEFT JOIN pg_constraint c ON c.conrelid = a.attrelid AND c.contype = 'f' AND c.conkey = ARRAY[a.attnum] "
        "WHERE a.attrelid = %s::regclass AND a.attnum > 0 AND NOT a.attisdropped AND a.attnotnull AND NOT a.atthasdef", table)[0]
    for column, kind, parent in needed:
        if column not in values:
            values[column] = add_row(parent) if parent else uid() if kind == "text" else 1
    columns = ", ".join(values)
    return sql(f"INSERT INTO {table} ({columns}) VALUES ({', '.join(['%s'] * len(values))}) RETURNING id", *values.values())[0]


def indexes():
    return sql("SELECT array_agg(indexdef ORDER BY indexname) FROM pg_indexes WHERE schemaname = current_schema()")[0]


def older(archive, **tables):
    """The archive as the version before the names had to be unique made it, with these rows."""
    made_later = {migration.version for migration in ONE_OF_EACH}
    versions = [row for row in rows(archive, "schema_migrations") if row["version"] not in made_later]
    return rebuild(archive, tables={"schema_migrations": versions, **tables})


def two_of_a_name(admin, name):
    """Two rows, and an archive in which they share a name but for the capitals."""
    inside = {}
    if name.within:
        parent = sql(
            "SELECT c.confrelid::regclass::text FROM pg_constraint c JOIN pg_attribute a ON a.attrelid = c.conrelid AND c.conkey = ARRAY[a.attnum] "
            "WHERE c.contype = 'f' AND c.conrelid = %s::regclass AND a.attname = %s", name.table, name.within)[0]
        inside = {name.within: add_row(parent)}
    ids = [add_row(name.table, **inside, **{name.column: text}) for text in ("Ab-12", "Cd-34")]
    archive = download_archive(admin)
    changed = [{**row, name.column: "aB-12"} if row["id"] == ids[1] else row for row in rows(archive, name.table)]
    return ids, inside, archive, {name.table: changed}


def stored(name, ids):
    return sql(f"SELECT array_agg(ARRAY[id::text, {name.column}] ORDER BY id) FROM {name.table} WHERE id = ANY(%s)", ids)[0]


@pytest.mark.parametrize("name", NAMES, ids=lambda name: f"{name.table}.{name.column}")
def test_a_backup_with_two_of_a_name_is_restored(admin_client, name):
    ids, inside, archive, tables = two_of_a_name(admin_client, name)
    before = indexes()
    ok(restore(admin_client, older(archive, **tables)))

    second = [] if name.table in JOINED else [[str(ids[1]), "aB-12 (2)"]]
    assert stored(name, ids) == [[str(ids[0]), "Ab-12"], *second]
    said = sql("SELECT array_agg(summary) FROM core_audit_log WHERE action IN ('system.renamed_duplicate', 'permits.parcel_merged')")[0]
    assert len(said) == 1 and "aB-12" in said[0]
    assert indexes() == before
    # A new row follows the restored ones, and cannot take a name that is there.
    assert add_row(name.table, **inside, **{name.column: "Ef-56"}) > max(ids[:1 + len(second)])
    with pytest.raises(errors.UniqueViolation):
        add_row(name.table, **inside, **{name.column: "AB-12"})


def test_what_belongs_to_a_joined_or_renamed_row_stays_with_it(admin_client):
    parcels = [add_row("permit_parcels", parcel_id=number) for number in ("R-12", "R-13")]
    surveys = [add_row("property_surveys", property_id=parcel) for parcel in parcels]
    kinds = [add_row("permit_types", name=text) for text in ("Shed", "Fence")]
    uses = [add_row("permit_uses", permit_type_id=kind, name="New") for kind in kinds]
    archive = download_archive(admin_client)
    clashing = {
        table: [{**row, column: text} if row["id"] == changed else row for row in rows(archive, table)]
        for table, column, changed, text in (("permit_parcels", "parcel_id", parcels[1], "r-12"), ("permit_types", "name", kinds[1], "SHED"))
    }
    ok(restore(admin_client, older(archive, **clashing)))
    assert sql("SELECT array_agg(property_id ORDER BY id) FROM property_surveys WHERE id = ANY(%s)", surveys) == ([parcels[0]] * 2,)
    assert sql(
        "SELECT array_agg(t.name || ': ' || u.name ORDER BY u.id) FROM permit_uses u JOIN permit_types t ON t.id = u.permit_type_id "
        "WHERE u.id = ANY(%s)", uses) == (["Shed: New", "SHED (2): New"],)


def test_a_failed_restore_leaves_the_names_and_their_indexes(admin_client):
    name = next(name for name in NAMES if name.table == "contractor_licenses")
    ids, _, archive, tables = two_of_a_name(admin_client, name)
    there, before = stored(name, ids), indexes()
    # The same number twice, letter for letter, was never possible.
    same = [{**row, "license_number": "Ab-12"} for row in tables["contractor_licenses"]]
    for refused in (older(archive, contractor_licenses=same), rebuild(archive, tables=tables)):
        res = restore(admin_client, refused)
        # The second archive says that it was made after the update, so its names must already be unique.
        assert res.status_code == 400 and res.json()["detail"].startswith("Nothing was restored")
        assert (stored(name, ids), indexes()) == (there, before)
