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
"""Bills for licenses, registrations and inspections that are up for renewal."""

"""Looking up a contractor's license, and when a registered certificate covers a permit."""

import pytest

from tests.support.clock import set_clock
from tests.support.payments import ok, sql
from tests.support.permits import make_contractor

CHECK = "/api/permits/contractors/check"


def test_a_license_lookup_finds_only_that_license(admin_client):
    make_contractor(admin_client, business_name="Ash")
    make_contractor(admin_client, business_name="Birch", license_number="B-2")
    assert ok(admin_client.get(f"{CHECK}?license=b-2"))["contractor"]["business_name"] == "Birch"
    assert ok(admin_client.get(f"{CHECK}?license=NOBODY"))["matched"] is False


def test_an_applicant_cannot_look_up_an_inactive_contractor_by_id(admin_client, applicant_client):
    pending = make_contractor(admin_client, status="pending", license_number="P-1")["id"]
    assert ok(applicant_client.get(f"{CHECK}?contractor_id={pending}"))["matched"] is False
    assert ok(applicant_client.get(f"{CHECK}?license=P-1"))["matched"] is True
    assert ok(admin_client.get(f"{CHECK}?contractor_id={pending}"))["matched"] is True


@pytest.mark.parametrize(("certificate", "expires", "covered"), [
    ("coi/a.pdf", None, True),
    ("coi/a.pdf", "2028-07-01", True),
    ("coi/a.pdf", "2028-06-30", False),
    ("", "2029-01-01", False),
])
def test_a_contractor_certificate_covers_a_permit_through_its_last_day(
    admin_client, applicant_client, monkeypatch, certificate, expires, covered,
):
    set_clock(monkeypatch, "2028-07-01T18:00:00+00:00")
    contractor = make_contractor(admin_client)["id"]
    kind = ok(admin_client.post("/api/permits/admin/types", json={"name": "Roofing"}), 201)["id"]
    use = ok(admin_client.post("/api/permits/admin/uses",
                               json={"permit_type_id": kind, "name": "Reroof", "requires_coi": True}), 201)["id"]
    permit = ok(applicant_client.post("/api/permits", json={
        "permit_type_id": kind, "permit_use_id": use, "applicant_name": "Pat", "property_address": "1 Elm St",
        "contractor_id": contractor, "accepted_terms": True,
    }), 201)
    # Set after applying: a resident cannot name a contractor whose insurance has already ended.
    sql("UPDATE contractor_licenses SET coi_object_key = %s, insurance_expires_at = %s WHERE id = %s",
        certificate, expires, contractor)
    permit = ok(applicant_client.get(f"/api/permits/{permit['id']}"))
    done = {item["name"]: item["done"] for item in permit["document_checklist"]}
    assert done == {"Certificate of Insurance": covered}
