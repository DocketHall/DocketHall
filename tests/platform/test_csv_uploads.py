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

"""Every import reads an uploaded spreadsheet the same way."""

import pytest
from fastapi import HTTPException

from tests.support.payments import sql
from tests.support.questions import agree

MB_5 = 5 * 1024 * 1024

IMPORTS = {
    # The address, a heading for a person's name, the other headings with values, and where the name is kept.
    "bills": ("/api/payments/bills/import-csv", "Payer_Name", {"Reference_Number": "IMP-1", "Bill_Type": "misc", "Amount_Due": "5"},
              "SELECT payer_name FROM municipal_bills"),
    "utilities": ("/api/utilities/import-csv", "Customer_Name", {"Account_Number": "A-1"}, "SELECT customer_name FROM utility_accounts"),
    "permits": ("/api/permits/import-csv", "Applicant_Name", {"Permit_Number": "OLD-1"}, "SELECT applicant_name FROM permits"),
    "parcels": ("/api/permits/parcels/import-csv", "Owner_Name", {"Parcel_ID": "P-1"}, "SELECT owner_name FROM permit_parcels"),
    "contractors": ("/api/permits/contractors/import-csv", "Business_Name", {"License_Number": "L-1"},
                    "SELECT business_name FROM contractor_licenses"),
}


def _send(admin, kind, name, encoding="utf-8", after=""):
    """The answer to the file, with a yes to the question that some imports ask."""
    url, heading, others, _ = IMPORTS[kind]
    text = f"{','.join(others)},{heading}\n{','.join(others.values())},{name}{after}\n"
    return agree(admin, "POST", url, files={"file": ("a.csv", text.encode(encoding), "text/csv")})


@pytest.mark.parametrize("kind", IMPORTS)
@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252"])
def test_accents_and_capitals_in_headings_are_read_alike(admin_client, kind, encoding):
    assert _send(admin_client, kind, "Jos\u00e9 O\u2019Neil", encoding).status_code in (200, 201)
    assert sql(IMPORTS[kind][3]) == ("Jos\u00e9 O\u2019Neil",)


@pytest.mark.parametrize("kind", IMPORTS)
def test_a_comma_without_quotes_stops_the_file(admin_client, kind):
    refused = _send(admin_client, kind, "Oakridge Homes", after=", Inc.")
    assert refused.status_code == 400
    assert refused.json()["detail"] == "Row 2 has more columns than the header. Put quotes around values that contain a comma."
    assert sql(IMPORTS[kind][3]) is None


@pytest.mark.parametrize("kind", IMPORTS)
def test_an_empty_file_is_refused(admin_client, kind):
    refused = admin_client.post(IMPORTS[kind][0], files={"file": ("a.csv", b"", "text/csv")})
    assert (refused.status_code, refused.json()["detail"]) == (400, "Uploaded CSV file is empty")


@pytest.mark.parametrize("kind", IMPORTS)
def test_a_file_one_byte_too_long_is_refused_and_not_cut_short(admin_client, kind):
    refused = admin_client.post(IMPORTS[kind][0], files={"file": ("a.csv", _file_of(MB_5 + 1), "text/csv")})
    assert (refused.status_code, refused.json()["detail"]) == (413, "CSV file exceeds 5 MB limit")


def read(raw):
    from app.csv_utils import read_csv_upload

    return read_csv_upload(raw)


def _file_of(size):
    """A one-column spreadsheet of exactly this many bytes, with cells the CSV reader accepts."""
    rows, rest = divmod(size - 2, 100_000)
    return b"a\n" + (b"x" * 99_999 + b"\n") * rows + b"x" * (rest - 1) + b"\n"


def test_a_file_of_five_megabytes_is_read_and_one_byte_more_is_refused():
    assert read(_file_of(MB_5))
    with pytest.raises(HTTPException) as refused:
        read(_file_of(MB_5 + 1))
    assert (refused.value.status_code, refused.value.detail) == (413, "CSV file exceeds 5 MB limit")


def test_five_thousand_rows_are_the_most_one_file_may_have():
    assert len(read(b"a\n" + b"x\n" * 5000)) == 5000
    with pytest.raises(HTTPException) as refused:
        read(b"a\n" + b"x\n" * 5001)
    assert refused.value.detail == "CSV import exceeds maximum of 5000 rows"


@pytest.mark.parametrize(("raw", "detail"), [
    (b"\xef\xbb\xbf", "CSV header row is missing"),
    (b"a,b\n1,2\n1,2,3\n", "Row 3 has more columns than the header. Put quotes around values that contain a comma."),
    (b"a\nx\n" + b"x" * 200_000 + b"\n", "Row 3 cannot be read as CSV: field larger than field limit (131072)"),
])
def test_a_file_that_cannot_be_read_says_why(raw, detail):
    with pytest.raises(HTTPException) as refused:
        read(raw)
    assert (refused.value.status_code, refused.value.detail) == (400, detail)


def test_missing_and_empty_cells_are_blank_and_cells_are_trimmed():
    assert read(b" Name ,Note\n Pat ,\nLee\nSam,\"a, b\",,\n") == [
        {"name": "Pat", "note": ""}, {"name": "Lee", "note": ""}, {"name": "Sam", "note": "a, b"},
    ]
