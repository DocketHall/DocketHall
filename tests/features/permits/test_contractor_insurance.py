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

"""A contractor's certificates of insurance."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from app.values.dates import long_date
from app.modules.permits.contractors.licenses import row_to_contractor
from tests.support.pdf_files import small_pdf
from tests.support.questions import agree

_TODAY = date(2026, 6, 15)


@pytest.mark.parametrize(
    ("expires", "certificate", "insured"),
    [
        (None, "", False),
        (None, "coi/1.pdf", True),
        (_TODAY, "", True),
        (_TODAY - timedelta(days=1), "", False),
        (_TODAY - timedelta(days=1), "coi/1.pdf", False),
    ],
)
def test_a_contractor_is_insured_only_with_a_current_date_or_a_certificate(expires, certificate, insured):
    registration = dict.fromkeys(
        (
            "id", "license_number", "business_name", "license_type", "contact_name", "email", "phone", "address",
            "license_expires_at", "insurance_carrier", "insurance_policy_no", "bond_amount_cents", "bond_expires_at",
            "notes", "coi_filename", "coi_content_type", "coi_size_bytes", "created_at", "updated_at",
        )
    ) | {"status": "active", "insurance_expires_at": expires, "coi_object_key": certificate}

    found = row_to_contractor(registration, _TODAY)
    assert (found["insured"], found["compliant"]) == (insured, insured)
    missing = ["No liability insurance on record"] if expires is None and not certificate else []
    lapsed = [f"Liability insurance expired on {long_date(expires)}"] if expires and not insured else []
    assert found["compliance_issues"] == missing + lapsed



def test_contractor_registration_coi_upload_link_and_download(admin_client, applicant_client):
    c_res = admin_client.post(
        "/api/permits/contractors",
        json={
            "license_number": "MN-COI-999",
            "business_name": "North Shore Builders",
            "license_type": "General Contractor",
            "status": "active",
        },
    )
    assert c_res.status_code == 201, c_res.text
    cid = c_res.json()["id"]
    assert c_res.json()["coi_on_file"] is False

    up = admin_client.post(
        f"/api/permits/contractors/{cid}/documents",
        files={"file": ("north_shore_coi_v1.pdf", small_pdf("COI1"), "application/pdf")},
    )
    assert up.status_code == 201, up.text
    assert up.json()["coi_on_file"] is True
    assert up.json()["coi_filename"] == "north_shore_coi_v1.pdf"
    doc1_id = up.json()["documents"][0]["id"]

    # Uploading a replacement COI supersedes v1 while preserving version history
    up2 = admin_client.post(
        f"/api/permits/contractors/{cid}/documents",
        files={"file": ("north_shore_coi_v2.pdf", small_pdf("COI2"), "application/pdf")},
        data={"supersede_existing": "true"},
    )
    assert up2.status_code == 201, up2.text
    docs2 = up2.json()["documents"]
    assert len(docs2) == 2
    assert docs2[0]["is_superseded"] is True
    assert docs2[1]["is_superseded"] is False
    assert up2.json()["coi_filename"] == "north_shore_coi_v2.pdf"
    doc2_id = docs2[1]["id"]

    reg = applicant_client.get("/api/permits/contractors/registered?q=MN-COI-999")
    assert reg.status_code == 200, reg.text
    assert any(r["license_number"] == "MN-COI-999" and r["coi_on_file"] is True for r in reg.json())

    chk = applicant_client.get("/api/permits/contractors/check?license=MN-COI-999")
    assert chk.status_code == 200, chk.text
    assert chk.json()["matched"] is True
    assert chk.json()["contractor"]["coi_on_file"] is True
    assert chk.json()["contractor"]["insured"] is True

    dl = admin_client.get(f"/api/permits/contractors/{cid}/documents/{doc2_id}/download")
    assert dl.status_code == 200
    assert dl.content.startswith(b"%PDF-1.4")

    # Toggle supersede on v2 -> no active COI left
    sup = admin_client.patch(f"/api/permits/contractors/{cid}/documents/{doc2_id}/supersede")
    assert sup.status_code == 200
    assert sup.json()["coi_on_file"] is False

    # Restore v1
    rest = admin_client.patch(f"/api/permits/contractors/{cid}/documents/{doc1_id}/supersede")
    assert rest.status_code == 200
    assert rest.json()["coi_on_file"] is True
    assert rest.json()["coi_filename"] == "north_shore_coi_v1.pdf"

    rm = agree(admin_client, "DELETE", f"/api/permits/contractors/{cid}/documents/{doc1_id}")
    assert rm.status_code == 200
    assert rm.json()["coi_on_file"] is False
