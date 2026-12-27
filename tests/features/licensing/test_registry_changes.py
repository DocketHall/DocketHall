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

"""What staff may put in the contractor registry, how its lists are paged, and which records a change touches."""

import pytest

from tests.support.payments import make_permit, ok, sql
from tests.support.permits import PDF, make_contractor, stored_files
from tests.support.questions import agree

URL = "/api/permits/contractors"


def test_an_unknown_registration_status_is_refused(admin_client):
    res = admin_client.post(URL, json={"license_number": "L-1", "business_name": "Oakridge Builders", "status": "banned"})
    assert (res.status_code, res.json()["detail"]) == (400, "Invalid contractor status")
    assert sql("SELECT count(*) FROM contractor_licenses")[0] == 0


def test_a_license_number_in_other_letter_case_is_already_taken(admin_client):
    make_contractor(admin_client, license_number="lic-abc")
    res = admin_client.post(URL, json={"license_number": "LIC-ABC", "business_name": "Elm Homes"})
    assert (res.status_code, res.json()["detail"]) == (409, "Another contractor has this license number")


@pytest.mark.parametrize("save", [
    lambda admin, builder, mine: admin.post(URL, json={"license_number": "LIC-ABC", "business_name": "Elm Homes"}),
    lambda admin, builder, mine: admin.patch(f"{URL}/{mine}", json={"license_number": "LIC-ABC"}),
    lambda admin, builder, mine: builder.patch(f"{URL}/mine", json={"license_number": "LIC-ABC"}),
], ids=["staff add", "staff edit", "own edit"])
def test_a_taken_license_number_is_refused_in_the_same_words_everywhere(admin_client, applicant_client, save):
    make_contractor(admin_client, license_number="lic-abc")
    mine = ok(applicant_client.post(f"{URL}/mine", json={"license_number": "L-2", "business_name": "Elm Homes"}), 201)["contractor"]["id"]
    res = save(admin_client, applicant_client, mine)
    assert (res.status_code, res.json()["detail"]) == (409, "Another contractor has this license number")


def test_a_taken_license_number_is_refused_when_a_builder_registers(admin_client, applicant_client):
    make_contractor(admin_client, license_number="lic-abc")
    res = applicant_client.post(f"{URL}/mine", json={"license_number": "LIC-ABC", "business_name": "Elm Homes"})
    assert (res.status_code, res.json()["detail"]) == (409, "Another contractor has this license number")


@pytest.mark.parametrize("path", ["", "/registered"])
def test_the_contractor_lists_are_paged(admin_client, path):
    for name in ("Ash", "Birch", "Cedar"):
        make_contractor(admin_client, business_name=name)
    first = admin_client.get(f"{URL}{path}?limit=2")
    assert [c["business_name"] for c in ok(first)] == ["Ash", "Birch"]
    assert first.headers["X-Has-More"] == "true"
    last = admin_client.get(f"{URL}{path}?limit=2&offset=2")
    assert [c["business_name"] for c in ok(last)] == ["Cedar"]
    assert last.headers["X-Has-More"] == "false"


def test_a_contractor_lists_only_its_own_permits_in_pages(admin_client, applicant_client):
    busy = make_contractor(admin_client)["id"]
    idle = make_contractor(admin_client)["id"]
    mine = [make_permit(admin_client, applicant_client, contractor_id=busy)["id"] for _ in range(3)]
    assert ok(admin_client.get(f"{URL}/{idle}/permits")) == []
    first = admin_client.get(f"{URL}/{busy}/permits?limit=2")
    assert [p["id"] for p in ok(first)] == mine[:0:-1]
    assert first.headers["X-Has-More"] == "true"


def test_a_registration_without_a_license_number_claims_no_unlinked_permits(admin_client, applicant_client):
    blank = make_contractor(admin_client)["id"]
    sql("UPDATE contractor_licenses SET license_number = '' WHERE id = %s", blank)
    make_permit(admin_client, applicant_client)
    assert ok(admin_client.get(f"{URL}/{blank}/permits")) == []


DATES = {"license_expires_at": "2098-01-01", "insurance_expires_at": "2098-02-02", "bond_expires_at": "2098-03-03"}


def dates_and_notes(contractor_id):
    row = sql("SELECT license_expires_at::text, insurance_expires_at::text, bond_expires_at::text, notes "
              "FROM contractor_licenses WHERE id = %s", contractor_id)
    return list(row)


def test_an_edit_changes_one_contractor_and_keeps_the_dates_it_does_not_send(admin_client):
    edited = make_contractor(admin_client, **DATES)["id"]
    other = make_contractor(admin_client, **DATES, notes="Other")["id"]
    ok(admin_client.patch(f"{URL}/{edited}", json={"notes": "Called"}))
    assert dates_and_notes(edited) == [*DATES.values(), "Called"]
    later = {name: value.replace("2098", "2097") for name, value in DATES.items()}
    ok(admin_client.patch(f"{URL}/{edited}", json=later))
    assert dates_and_notes(edited) == [*later.values(), "Called"]
    assert dates_and_notes(other) == [*DATES.values(), "Other"]


def test_deleting_a_contractor_leaves_the_others_and_their_files(admin_client):
    kept = make_contractor(admin_client)["id"]
    ok(admin_client.post(f"{URL}/{kept}/coi", files={"file": ("coi.pdf", PDF, "application/pdf")}), 201)
    # Registered after the upload, and with no file of its own.
    gone = make_contractor(admin_client)["id"]
    ok(agree(admin_client, "DELETE", f"{URL}/{gone}"))
    assert sql("SELECT array_agg(id) FROM contractor_licenses")[0] == [kept]
    assert len(stored_files(f"contractors/{kept}/")) == 1
