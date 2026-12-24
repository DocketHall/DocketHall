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


"""Bringing in parcels, contractors and old permits from a spreadsheet."""

import pytest

from tests.support.payments import ok, sql

IMPORTS = {
    "parcels/import-csv": ("permit_parcels", "parcel_id,address", "{n},{n} Elm St"),
    "contractors/import-csv": ("contractor_licenses", "license_number,business_name,email", "LIC-{n},Oakridge Builders,{email}"),
    "import-csv": ("permits", "permit_number,permit_type_name,applicant_name,property_address,applicant_email", "OLD-{n},Fence,Pat,{n} Elm St,{email}"),
}


def _import(admin, path, *emails):
    _, header, row = IMPORTS[path]
    lines = [header, *(row.format(n=n, email=f'"{email}"') for n, email in enumerate(emails, 1))]
    return admin.post(f"/api/permits/{path}", files={"file": ("a.csv", "\n".join(lines), "text/csv")})


@pytest.mark.parametrize("path", IMPORTS)
def test_a_spreadsheet_with_too_many_rows_saves_nothing(admin_client, monkeypatch, path):
    from app.modules.permits import spreadsheet_imports

    monkeypatch.setattr(spreadsheet_imports, "MAX_PERMIT_CSV_ROWS", 2)
    before = sql(f"SELECT count(*) FROM {IMPORTS[path][0]}")[0]
    refused = _import(admin_client, path, "", "", "")
    assert refused.status_code == 400
    assert "maximum of 2 rows" in refused.json()["detail"]
    assert sql(f"SELECT count(*) FROM {IMPORTS[path][0]}")[0] == before
    ok(_import(admin_client, path, "", ""))
    assert sql(f"SELECT count(*) FROM {IMPORTS[path][0]}")[0] == before + 2


@pytest.mark.parametrize("path", ["contractors/import-csv", "import-csv"])
def test_a_row_with_a_bad_email_address_is_reported_and_left_out(admin_client, path):
    table = IMPORTS[path][0]
    answer = ok(_import(admin_client, path, "pat@example.com", "pat@example.com, sam@example.com"))
    assert sql(f"SELECT count(*) FROM {table}")[0] == 1
    assert answer["errors"][0].startswith("Row 3")


def test_an_import_does_not_run_in_the_demo(admin_client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    assert [_import(admin_client, path, "").status_code for path in IMPORTS] == [403] * 3
