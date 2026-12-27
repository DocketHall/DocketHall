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

"""R-12 and r-12 are one parcel, and the same goes for every name or number that a city has only one of."""

import pytest

from app.db import pool
from app.modules.agendas.migrations import MIGRATIONS as AGENDAS
from app.modules.codification.migrations import MIGRATIONS as CODE
from app.modules.permits.migrations import MIGRATIONS as PERMITS
from app.modules.reservations.migrations import MIGRATIONS as RESERVATIONS
from app.registry import module_migrations
from app.unique_names import OneOfEach
from tests.support.payments import ok, sql
from tests.support.questions import agree

PARCELS = "/api/permits/parcels"


def _add(client, path, body, status=201):
    return ok(client.post(path, json=body), status)


@pytest.mark.parametrize(("path", "field", "body"), [
    (PARCELS, "parcel_id", {}),
    ("/api/permits/admin/types", "name", {}),
    ("/api/calendar/facilities", "name", {}),
    ("/api/calendar/spots/maps", "name", {}),
    ("/api/codification/chapters", "code_prefix", {"title": "Zoning"}),
    ("/api/complaints/assets", "asset_tag", {"name": "Pump"}),
    ("/api/records", "doc_number", {"title": "Lease"}),
    ("/api/agendas/doc-templates", "name", {"body_template": "Whereas"}),
])
def test_a_name_in_other_capitals_is_taken(admin_client, path, field, body):
    first = _add(admin_client, path, {**body, field: "Ab-12"})
    second = _add(admin_client, path, {**body, field: "Ab-13"})
    assert admin_client.post(path, json={**body, field: "aB-12"}).status_code == 409
    if path != PARCELS:
        assert admin_client.patch(f"{path}/{second['id']}", json={field: "AB-12"}).status_code == 409
        # Its own name in other capitals is not another's.
        assert ok(admin_client.patch(f"{path}/{first['id']}", json={field: "AB-12"}))[field] == "AB-12"


def test_adding_a_parcel_that_exists_changes_nothing(admin_client):
    kept = _add(admin_client, PARCELS, {"parcel_id": "R-12", "owner_name": "Pat", "zoning_district": "R-1"})
    refused = admin_client.post(PARCELS, json={"parcel_id": " r-12 ", "owner_name": "Someone else"})
    assert refused.status_code == 409 and refused.json()["detail"][0]["msg"].startswith("Parcel r-12 already exists.")
    assert ok(admin_client.get(PARCELS)) == [kept]


def test_an_import_changes_the_parcel_that_is_there(admin_client):
    _add(admin_client, PARCELS, {"parcel_id": "R-12", "owner_name": "Pat", "notes": "Corner"})
    rows = b"parcel_id,address,owner_name\nr-12,1 Elm St,\nR-13,2 Elm St,Sam\n"
    assert ok(agree(admin_client, "POST", f"{PARCELS}/import-csv", files={"file": ("p.csv", rows, "text/csv")}))["imported"] == 2
    found = [(p["parcel_id"], p["address"], p["owner_name"], p["notes"]) for p in ok(admin_client.get(PARCELS))]
    assert found == [("R-12", "1 Elm St", "Pat", "Corner"), ("R-13", "2 Elm St", "Sam", "")]


def test_one_section_number_in_a_chapter(admin_client):
    first, second = (_add(admin_client, "/api/codification/chapters", {"code_prefix": n, "title": "T"})["id"] for n in ("5", "6"))
    url = "/api/codification/sections"
    _add(admin_client, url, {"chapter_id": first, "section_number": "5-1a", "title": "Fences"})
    assert admin_client.post(url, json={"chapter_id": first, "section_number": "5-1A", "title": "Walls"}).status_code == 409
    # Its number is that of a section of another chapter.
    assert admin_client.post(url, json={"chapter_id": second, "section_number": "5-1A", "title": "Walls"}).status_code == 409


def test_a_number_that_the_software_gives_is_not_one_somebody_typed(admin_client):
    first = _add(admin_client, "/api/complaints/assets", {"name": "Pump", "asset_tag": ""})
    following = f"ast-{first['id'] + 2:04d}"
    _add(admin_client, "/api/complaints/assets", {"name": "Truck", "asset_tag": following})
    assert _add(admin_client, "/api/complaints/assets", {"name": "Plow", "asset_tag": ""})["asset_tag"] == f"{following.upper()}-2"


def test_agenda_settings_keep_the_first_of_names_that_differ_in_capitals(admin_client):
    saved = ok(admin_client.put("/api/agendas/preferences", json={
        "bodies": ["City Council", " city council ", "Parks"], "categories": [
            {"name": "Draft", "warn_on_leave": True}, {"name": "DRAFT", "warn_on_leave": False}, {"name": "Final", "warn_on_leave": False}],
    }))
    assert saved["bodies"] == ["City Council", "Parks"]
    assert [(c["name"], c["warn_on_leave"]) for c in saved["categories"]] == [("Draft", True), ("Final", False)]


# ------------------------------------------------------------------ cities that already have two


@pytest.fixture()
def conn(api_client):
    """What a test changes in the tables is undone."""
    with pool.connection() as connection:
        yield connection
        connection.rollback()


def _run(conn, migrations, name):
    next(m for m in migrations if m.name == name).apply(conn)


def _names(conn, table, column):
    return [row["name"] for row in conn.execute(f"SELECT {column} AS name FROM {table} ORDER BY id").fetchall()]


def test_the_update_numbers_names_that_two_rows_share(conn):
    conn.execute("DROP INDEX agenda_templates_name_any_case_uniq, document_templates_name_any_case_uniq")
    conn.execute("DELETE FROM agenda_templates")
    for name in ("Work", "WORK", "work (2)", "work", "Other", ""):
        conn.execute("INSERT INTO agenda_templates (name) VALUES (%s)", (name,))
    _run(conn, AGENDAS, "one_template_of_each_name")
    assert _names(conn, "agenda_templates", "name") == ["Work", "WORK (3)", "work (2)", "work (4)", "Other", ""]
    renamed = conn.execute("SELECT summary FROM core_audit_log WHERE action = 'system.renamed_duplicate' ORDER BY id").fetchall()
    assert [row["summary"] for row in renamed] == [
        "Renamed 'WORK' to 'WORK (3)': another had that name", "Renamed 'work' to 'work (4)': another had that name"]


def test_the_update_leaves_one_number_in_two_chapters(conn):
    conn.execute("DROP INDEX code_chapters_code_prefix_any_case_uniq, code_sections_section_number_any_case_uniq")
    for prefix in ("A", "B"):
        chapter = conn.execute("INSERT INTO code_chapters (code_prefix, title) VALUES (%s, 'T') RETURNING id", (prefix,)).fetchone()["id"]
        for number in ("1a", "1A")[:1 if prefix == "B" else 2]:
            conn.execute("INSERT INTO code_sections (chapter_id, section_number, title) VALUES (%s, %s, 'T')", (chapter, number))
    _run(conn, CODE, "one_code_number_of_each")
    assert _names(conn, "code_sections", "section_number")[-3:] == ["1a", "1A (2)", "1a"]


def test_the_update_joins_parcels_with_one_id(conn):
    conn.execute(
        "DROP INDEX permit_parcels_parcel_id_any_case_uniq, permit_types_name_any_case_uniq, permit_uses_name_any_case_uniq"
    )
    kept, other, third = (
        conn.execute("INSERT INTO permit_parcels (parcel_id, owner_name, notes, latitude) VALUES (%s, %s, %s, %s) RETURNING id", row).fetchone()["id"]
        for row in (("R-12", "Pat", "", None), ("r-12", "Sam", "Corner", 45.5), ("R-13", "", "", None))
    )
    survey, apart = (
        conn.execute("INSERT INTO property_surveys (property_id) VALUES (%s) RETURNING id", (parcel,)).fetchone()["id"] for parcel in (other, third)
    )
    _run(conn, PERMITS, "one_parcel_and_permit_type_of_each")
    rows = conn.execute("SELECT id, parcel_id, owner_name, notes, latitude FROM permit_parcels ORDER BY id").fetchall()
    assert [tuple(row) for row in rows] == [(kept, "R-12", "Pat", "Corner", 45.5), (third, "R-13", "", "", None)]
    surveys = conn.execute("SELECT id, property_id FROM property_surveys ORDER BY id").fetchall()
    assert [tuple(row) for row in surveys] == [(survey, kept), (apart, third)]
    said = conn.execute("SELECT summary FROM core_audit_log WHERE action = 'permits.parcel_merged'").fetchone()["summary"]
    assert said == "Joined parcel r-12 into this one. It had owner name: Sam; notes: Corner"


def test_the_index_is_made_when_nothing_is_there(conn):
    conn.execute("DROP INDEX reservable_facilities_name_any_case_uniq")
    _run(conn, RESERVATIONS, "one_facility_of_each_name")
    assert sql("SELECT count(*) FROM core_audit_log WHERE action = 'system.renamed_duplicate'") == (0,)


def test_a_license_index_from_before_is_replaced(conn):
    conn.execute(
        "DROP INDEX contractor_licenses_license_number_any_case_uniq; "
        "CREATE UNIQUE INDEX contractor_licenses_number_any_case_uniq ON contractor_licenses (LOWER(license_number))"
    )
    _run(conn, PERMITS, "one_license_of_each_number")
    made = conn.execute("SELECT indexname FROM pg_indexes WHERE tablename = 'contractor_licenses' AND indexname LIKE '%%any_case%%'").fetchall()
    assert [row["indexname"] for row in made] == ["contractor_licenses_license_number_any_case_uniq"]


def test_every_index_that_ignores_capitals_is_made_by_one_of_each(conn):
    """Otherwise a backup from before the index could not be restored if two of its names differ only in capitals."""
    found = conn.execute(
        "SELECT indexrelid::regclass::text AS name FROM pg_index WHERE indisunique AND pg_get_indexdef(indexrelid) ~* '(lower|upper|citext)' "
        "AND indexrelid IN (SELECT oid FROM pg_class WHERE relnamespace = current_schema()::regnamespace)"
    ).fetchall()
    known = {name.index for migration in module_migrations() if isinstance(migration, OneOfEach) for name in migration.names}
    # These have been there since the first release, so no backup holds two. The last is not of a city.
    assert {row["name"] for row in found} == known | {
        "users_lower_email_uniq", "users_lower_username_uniq", "utility_accounts_account_number_upper_idx", "platform_tenants_domain_idx"}
