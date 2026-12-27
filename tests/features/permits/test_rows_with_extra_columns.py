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

"""Requests that need a utility account and its bills take the account first, so they cannot block each other forever."""
import pytest

from tests.support.payments import sql
from tests.support.questions import agree

HEADER = "license_number,business_name,email"


@pytest.mark.parametrize(("path", "header", "row"), [
    ("contractors/import-csv", HEADER, "L-9,Pat Homes,pat@example.com"),
    ("import-csv", "permit_number,property_address,applicant_name", "OLD-9,12 Elm St,Pat"),
    ("parcels/import-csv", "parcel_id,address,owner_name", "P-9,12 Elm St,Pat"),
])
def test_a_row_with_more_columns_than_the_header_is_explained(admin_client, path, header, row):
    def send(text):
        return agree(admin_client, "POST", f"/api/permits/{path}", files={"file": ("a.csv", text, "text/csv")})

    refused = send(f"{header}\n{row}\n{row.replace('9', '8')},extra\n")
    assert refused.status_code == 400, refused.text
    assert "Row 3" in refused.json()["detail"]
    assert send(f"{header}\n{row},,\n").status_code in (200, 201)  # empty cells at the end do no harm
    if path.startswith("contractors"):
        assert sql("SELECT array_agg(license_number) FROM contractor_licenses") == (["L-9"],)
