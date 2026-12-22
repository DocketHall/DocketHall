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


"""Residents can look up a parcel, but not who owns it, staff notes, or surveys that are not theirs."""

from tests.support.payments import make_permit, ok, sql

PARCEL = {"parcel_id": "12-030", "address": "1 Elm St", "owner_name": "Pat Owner", "notes": "Dog on site", "zoning_district": "R1"}


def test_owner_names_and_notes_are_only_for_permit_staff(admin_client, applicant_client):
    ok(admin_client.post("/api/permits/parcels", json=PARCEL), 201)

    def look(client, q):
        return [(p["parcel_id"], p["owner_name"], p["notes"]) for p in ok(client.get("/api/permits/parcels", params={"q": q}))]

    assert look(admin_client, "Elm") == look(admin_client, "Pat Owner") == [("12-030", "Pat Owner", "Dog on site")]
    assert look(applicant_client, "Elm") == look(applicant_client, "") == [("12-030", "", "")]
    assert look(applicant_client, "Pat Owner") == []


def test_a_survey_is_found_only_by_someone_with_a_permit_for_it(admin_client, applicant_client):
    parcel = ok(admin_client.post("/api/permits/parcels", json=PARCEL), 201)["id"]
    mine = make_permit(admin_client, applicant_client)["id"]
    theirs = make_permit(admin_client, admin_client)["id"]

    def found(client):
        return ok(client.get("/api/permits/surveys/lookup", params={"parcel_id": "12-030"}))["count"]

    sql("INSERT INTO property_surveys (property_id, permit_id, filename, object_key) VALUES (%s, %s, 'a.pdf', 'a')", parcel, theirs)
    assert (found(admin_client), found(applicant_client)) == (1, 0)
    sql("UPDATE property_surveys SET permit_id = %s", mine)
    assert found(applicant_client) == 1
