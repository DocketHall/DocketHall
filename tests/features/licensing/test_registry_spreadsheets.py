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

"""The limits of an imported spreadsheet, and which rows of one are kept."""

import io
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from tests.support.payments import ok, sql

MB_10 = 10 * 1024 * 1024


def read(raw):
    from app.modules.permits.spreadsheet_imports import _read_csv_dict_rows

    return _read_csv_dict_rows(SimpleNamespace(file=io.BytesIO(raw)))


def file_of(size):
    """A one-column spreadsheet of exactly this many bytes, with cells the CSV reader accepts."""
    rows, rest = divmod(size - 2, 100_000)
    return b"a\n" + (b"x" * 99_999 + b"\n") * rows + b"x" * (rest - 1) + b"\n"


def test_a_file_of_ten_megabytes_is_read_and_one_byte_more_is_refused():
    assert read(file_of(MB_10))
    with pytest.raises(HTTPException) as refused:
        read(file_of(MB_10 + 1))
    assert (refused.value.status_code, refused.value.detail) == (413, "CSV file exceeds 10 MB limit")


def test_five_thousand_rows_are_the_most_one_file_may_have():
    assert len(read(b"a\n" + b"x\n" * 5000)) == 5000
    with pytest.raises(HTTPException) as refused:
        read(b"a\n" + b"x\n" * 5001)
    assert refused.value.detail == "CSV import exceeds maximum of 5000 rows"


@pytest.mark.parametrize(("raw", "detail"), [
    (b"", "Uploaded CSV file is empty"),
    (b"\xef\xbb\xbf", "CSV header row is missing"),
    (b"a,b\n1,2,3\n", "Row 2 has more columns than the header. Put quotes around values that contain a comma."),
])
def test_a_file_that_cannot_be_read_says_why(raw, detail):
    with pytest.raises(HTTPException) as refused:
        read(raw)
    assert (refused.value.status_code, refused.value.detail) == (400, detail)


def send(admin, path, *lines):
    return ok(admin.post(f"/api/permits/{path}", files={"file": ("a.csv", "\n".join(lines), "text/csv")}))


def test_a_contractor_row_needs_a_known_status(admin_client):
    answer = send(admin_client, "contractors/import-csv", "license_number,business_name,status",
                  "L-1,Ash,Suspended", "L-2,Birch,banned")
    assert (answer["imported"], answer["skipped"]) == (1, 1)
    assert sql("SELECT array_agg(license_number || ' ' || status) FROM contractor_licenses")[0] == ["L-1 suspended"]


def test_a_spreadsheet_does_not_approve_an_expired_license(admin_client):
    header = "license_number,business_name,status,license_expires_at"
    first = send(admin_client, "contractors/import-csv", header,
                 "L-1,Ash,pending,2020-01-01", "L-2,Birch,,2020-01-01", "L-3,Cedar,active,2020-01-01", "L-4,Dogwood,active,2099-01-01")
    assert (first["imported"], first["skipped"]) == (2, 2)
    assert [e.split(": ")[0] for e in first["errors"]] == ["Row 3", "Row 4"] and "January 1, 2020" in first["errors"][0]
    # The date already stored counts, and so does a new one in the file.
    assert send(admin_client, "contractors/import-csv", header, "L-1,Ash,active,")["skipped"] == 1
    assert send(admin_client, "contractors/import-csv", header, "L-1,Ash and Sons,,")["imported"] == 1
    assert send(admin_client, "contractors/import-csv", header, "L-1,Ash,active,2099-01-01")["imported"] == 1
    # One that is active stays so when its license runs out.
    assert send(admin_client, "contractors/import-csv", header, "L-4,Dogwood,active,2020-01-01")["imported"] == 1
    assert sql("SELECT array_agg(license_number || ' ' || status ORDER BY license_number) FROM contractor_licenses")[0] == [
        "L-1 active", "L-4 active"]


def test_importing_one_contractor_again_leaves_the_others(admin_client):
    header = "license_number,business_name"
    send(admin_client, "contractors/import-csv", header, "L-1,Ash", "L-2,Birch")
    send(admin_client, "contractors/import-csv", header, "L-1,Ash and Sons")
    assert sql("SELECT array_agg(business_name ORDER BY license_number) FROM contractor_licenses")[0] == ["Ash and Sons", "Birch"]


def test_a_past_permit_needs_only_a_name_or_an_address(admin_client):
    answer = send(admin_client, "import-csv", "permit_number,applicant_name,property_address",
                  "OLD-1,Pat,", "OLD-2,,1 Elm St", "OLD-3,,")
    assert (answer["imported"], answer["errors"]) == (2, ["Row 4: applicant_name or property_address is required"])


@pytest.mark.parametrize(("status", "steps"), [
    ("submitted", "in_progress"),
    ("under_review", "in_progress"),
    ("needs_info", "revisions_required"),
    ("closed", None),
])
def test_an_imported_permit_still_under_review_gets_review_steps(admin_client, status, steps):
    send(admin_client, "import-csv", "permit_number,applicant_name,status", f"OLD-1,Pat,{status}")
    first = sql("SELECT s.status FROM permit_workflow_steps s JOIN permits p ON p.id = s.permit_id "
                "WHERE p.permit_number = 'OLD-1' ORDER BY s.id LIMIT 1")
    assert (first[0] if first else None) == steps


def test_a_past_permit_keeps_known_words_and_refuses_others(admin_client):
    answer = send(admin_client, "import-csv", "permit_number,applicant_name,status,payment_status,permit_kind",
                  "OLD-1,Pat,issued,waived,annual_license", "OLD-2,Pat,done,,", "OLD-3,Pat,,owed,", "OLD-4,Pat,,,license")
    assert (answer["imported"], answer["skipped"]) == (1, 3)
    saved = sql("SELECT array_agg(permit_number || ' ' || status || ' ' || payment_status || ' ' || permit_kind "
                "|| ' ' || (issued_at IS NOT NULL)::text) FROM permits")[0]
    assert saved == ["OLD-1 issued waived annual_license true"]
