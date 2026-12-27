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


"""A survey on file for a property goes away with the permit document it came from."""

from tests.support.payments import make_permit, ok, sql, uid
from tests.support.pdf_files import small_pdf
from tests.support.questions import agree


def test_removing_a_survey_document_removes_it_from_the_property(admin_client, applicant_client):
    parcel_id, address = f"PID-{uid()}", "101 Survey Ln"
    ok(admin_client.post("/api/permits/parcels", json={"parcel_id": parcel_id, "address": address}), 201)
    permit = make_permit(admin_client, applicant_client, property_address=address, parcel_id=parcel_id)
    ok(agree(admin_client, "PATCH", f"/api/permits/{permit['id']}", json={"status": "approved", "parcel_verified": True}))
    for title in ("Wrong lot", "Right lot"):
        ok(applicant_client.post(
            f"/api/permits/{permit['id']}/documents", data={"doc_category": "Survey", "title": title},
            files={"file": ("s.pdf", small_pdf(title), "application/pdf")}), 201)

    lookup = f"/api/permits/surveys/lookup?parcel_id={parcel_id}"
    assert ok(admin_client.get(lookup))["count"] == 2
    wrong = sql("SELECT id FROM permit_documents WHERE permit_id = %s AND title = 'Wrong lot'", permit["id"])[0]
    ok(agree(admin_client, "DELETE", f"/api/permits/{permit['id']}/documents/{wrong}"))
    assert ok(admin_client.get(lookup))["count"] == 1
