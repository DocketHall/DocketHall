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


def _import_contractors(admin, header, *rows):
    text = "\n".join([header, *rows])
    return ok(admin.post("/api/permits/contractors/import-csv", files={"file": ("a.csv", text, "text/csv")}))


def _insured_until(license_number):
    row = sql("SELECT insurance_expires_at FROM contractor_licenses WHERE license_number = %s", license_number)
    return str(row[0]) if row[0] else None


def test_a_contractor_spreadsheet_records_the_insurance_date_and_a_blank_keeps_it(admin_client):
    header = "license_number,business_name,insurance_expires_at"
    _import_contractors(admin_client, header, "L-1,Oakridge Builders,2099-12-31", "L-2,Pat Homes,")
    assert [_insured_until("L-1"), _insured_until("L-2")] == ["2099-12-31", None]
    listed = ok(admin_client.get("/api/permits/contractors"))
    assert {c["license_number"]: c["compliant"] for c in listed} == {"L-1": True, "L-2": False}
    # Neither a blank cell nor a file without the column erases the stored date.
    _import_contractors(admin_client, header, "L-1,Oakridge Builders,")
    _import_contractors(admin_client, "license_number,business_name", "L-1,Oakridge Builders")
    assert _insured_until("L-1") == "2099-12-31"
    _import_contractors(admin_client, header, "L-1,Oakridge Builders,2098-06-30", "L-2,Pat Homes,2098-07-01")
    assert [_insured_until("L-1"), _insured_until("L-2")] == ["2098-06-30", "2098-07-01"]


def test_a_bad_insurance_date_is_reported_and_the_row_left_out(admin_client):
    answer = _import_contractors(
        admin_client, "license_number,business_name,insurance_expires_at",
        "L-1,Oakridge Builders,12/31/2099", "L-2,Pat Homes,2099-12-31",
    )
    assert (answer["imported"], answer["skipped"]) == (1, 1)
    assert answer["errors"] == ["Row 2: invalid insurance_expires_at '12/31/2099', expected YYYY-MM-DD"]
    assert sql("SELECT array_agg(license_number) FROM contractor_licenses")[0] == ["L-2"]


def _contractor(license_number):
    return sql(
        "SELECT status, license_type, contact_name, email, phone, address FROM contractor_licenses WHERE license_number = %s",
        license_number,
    )


FULL_HEADER = "license_number,business_name,status,license_type,contact_name,email,phone,address"


@pytest.mark.parametrize("status", ["pending", "suspended", "expired"])
def test_importing_a_contractor_again_with_blanks_keeps_what_is_stored(admin_client, status):
    _import_contractors(admin_client, FULL_HEADER, f"L-1,Oakridge Builders,{status},Electrical,Sam Lee,sam@example.com,555-0100,1 Elm St")
    stored = [status, "Electrical", "Sam Lee", "sam@example.com", "555-0100", "1 Elm St"]
    _import_contractors(admin_client, FULL_HEADER, "L-1,Oakridge Builders,,,,,,")
    assert list(_contractor("L-1")) == stored
    _import_contractors(admin_client, "license_number,business_name", "l-1,Oakridge Builders")
    assert list(_contractor("L-1")) == stored
    _import_contractors(admin_client, FULL_HEADER, "L-1,Oakridge Builders,Active,Plumbing,Pat,pat@example.com,555-0199,2 Elm St")
    assert list(_contractor("L-1")) == ["active", "Plumbing", "Pat", "pat@example.com", "555-0199", "2 Elm St"]


def test_an_unknown_status_is_reported_and_the_row_changes_nothing(admin_client):
    _import_contractors(admin_client, FULL_HEADER, "L-1,Oakridge Builders,suspended,Electrical,Sam Lee,sam@example.com,555-0100,1 Elm St")
    before = list(_contractor("L-1"))
    answer = _import_contractors(
        admin_client, FULL_HEADER,
        "L-1,New Name,revoked,Plumbing,Pat,pat@example.com,555-0199,2 Elm St",
        "L-2,Pat Homes,actve,,,,,",
        "L-3,Elm Homes,,,,,,",
    )
    assert (answer["imported"], answer["skipped"]) == (1, 2)
    assert [e.split(",")[0] for e in answer["errors"]] == ["Row 2: invalid status 'revoked'", "Row 3: invalid status 'actve'"]
    assert list(_contractor("L-1")) == before
    assert _contractor("L-2") is None
    assert list(_contractor("L-3")) == ["active", "General Contractor", "", "", "", ""]


def test_the_contractor_template_imports_an_insured_contractor(admin_client):
    template = admin_client.get("/api/permits/contractors/import-template.csv").text
    assert ok(admin_client.post("/api/permits/contractors/import-csv", files={"file": ("t.csv", template, "text/csv")}))["imported"] == 1
    assert _insured_until("BC-10421") == "2027-06-30"


def test_an_import_does_not_run_in_the_demo(admin_client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    assert [_import(admin_client, path, "").status_code for path in IMPORTS] == [403] * 3
