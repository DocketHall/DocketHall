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

"""Surveys kept with a property and found again for later permits."""

from __future__ import annotations

import pytest
from tests.support.pdf_files import small_pdf
from tests.support.questions import agree


@pytest.mark.usefixtures("sample_city")
def test_property_survey_history_log_and_lookup(admin_client, applicant_client):
    cat = admin_client.get("/api/permits/catalog").json()
    ptype_id = cat["types"][0]["id"]
    puse_id = next(u["id"] for u in cat["uses"] if u["permit_type_id"] == ptype_id)

    # Create a parcel and submit a permit at that address
    parcel_res = admin_client.post(
        "/api/permits/parcels",
        json={"parcel_id": "PID-SURV-101", "address": "101 Survey Ln", "owner_name": "Survey Owner"},
    )
    assert parcel_res.status_code == 201, parcel_res.text
    parcel_db_id = parcel_res.json()["id"]

    sub = applicant_client.post(
        "/api/permits",
        json={
            "permit_type_id": ptype_id,
            "permit_use_id": puse_id,
            "applicant_name": "Survey Owner",
            "applicant_email": "surv@example.com",
            "property_address": "101 Survey Ln",
            "parcel_id": "PID-SURV-101",
            "accepted_terms": True,
        },
    )
    assert sub.status_code == 201, sub.text
    pid = sub.json()["id"]

    # Unverified applicant upload on a 'submitted' permit must NOT pollute property_surveys
    unverified_up = applicant_client.post(
        f"/api/permits/{pid}/documents",
        data={"doc_category": "Land Survey / Photos", "title": "Unverified Draft Survey"},
        files={"file": ("unverified.pdf", small_pdf("unverified"), "application/pdf")},
    )
    assert unverified_up.status_code == 201, unverified_up.text
    prof_before = admin_client.get("/api/permits/parcels/profile?parcel_id=PID-SURV-101")
    assert prof_before.status_code == 200, prof_before.text
    assert len(prof_before.json()["surveys"]) == 0

    # Approving the permit does not say that the applicant may see and add to the property's records.
    appr = admin_client.patch(f"/api/permits/{pid}", json={"status": "approved"})
    assert appr.status_code == 200, appr.text

    assert appr.json()["parcel_verified"] is False
    lookup = "/api/permits/surveys/lookup?address=101+Survey+Ln"
    assert applicant_client.get(lookup).json()["count"] == 0

    # Once staff confirm the property, its survey is filed, and the next one as soon as it is uploaded.
    confirmed = agree(admin_client, "PATCH", f"/api/permits/{pid}", json={"parcel_verified": True})
    assert confirmed.status_code == 200, confirmed.text
    up = applicant_client.post(
        f"/api/permits/{pid}/documents",
        data={"doc_category": "Land Survey / Photos", "title": "2026 Boundary Survey"},
        files={"file": ("survey.pdf", small_pdf("survey"), "application/pdf")},
    )
    assert up.status_code == 201, up.text

    # Property profile lists the survey, and lookup endpoint finds it for Permit #2
    prof = admin_client.get("/api/permits/parcels/profile?parcel_id=PID-SURV-101")
    assert prof.status_code == 200, prof.text
    surveys = prof.json()["surveys"]
    assert len(surveys) == 2
    assert surveys[0]["survey_type"] == "boundary"

    # Download survey PDF
    dl = applicant_client.get(f"/api/permits/surveys/{surveys[0]['id']}/download")
    assert dl.status_code == 200
    assert dl.content.startswith(b"%PDF-1.4")

    # Lookup by address returns latest survey
    lk = applicant_client.get(lookup)
    assert lk.status_code == 200, lk.text
    assert lk.json()["count"] == 2
    assert lk.json()["latest"]["survey_type"] == "boundary"

    # Upload a historical survey directly to the parcel
    hist = admin_client.post(
        f"/api/permits/parcels/{parcel_db_id}/surveys",
        data={"survey_type": "topographic", "survey_date": "2019-06-15", "surveyor_name": "Legacy Surveyors", "notes": "19-lot topo"},
        files={"file": ("topo_2019.pdf", small_pdf("topo"), "application/pdf")},
    )
    assert hist.status_code == 201, hist.text
    assert hist.json()["survey_type"] == "topographic"
    assert hist.json()["surveyor_name"] == "Legacy Surveyors"
