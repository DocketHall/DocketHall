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

from tests.support.payments import ok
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
