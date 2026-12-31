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

from tests.support.days import day
from tests.support.payments import ok, sql
from tests.support.permits import make_contractor
from tests.support.questions import agree

IMPORTS = {
    "parcels/import-csv": ("permit_parcels", "parcel_id,address", "{n},{n} Elm St"),
    "contractors/import-csv": ("contractor_licenses", "license_number,business_name,email", "LIC-{n},Oakridge Builders,{email}"),
    "import-csv": ("permits", "permit_number,permit_type_name,applicant_name,property_address,applicant_email", "OLD-{n},Fence,Pat,{n} Elm St,{email}"),
}


def _import(admin, path, *emails):
    _, header, row = IMPORTS[path]
    lines = [header, *(row.format(n=n, email=f'"{email}"') for n, email in enumerate(emails, 1))]
    return agree(admin, "POST", f"/api/permits/{path}", files={"file": ("a.csv", "\n".join(lines), "text/csv")})


@pytest.mark.parametrize("path", IMPORTS)
def test_a_spreadsheet_with_too_many_rows_saves_nothing(admin_client, monkeypatch, path):
    monkeypatch.setattr("app.csv_utils.MAX_UPLOAD_ROWS", 2)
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
    return ok(agree(admin, "POST", "/api/permits/contractors/import-csv", files={"file": ("a.csv", text, "text/csv")}))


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
        "L-1,Oakridge Builders,31/12/2099", "L-2,Pat Homes,2099-12-31",
    )
    assert (answer["imported"], answer["skipped"]) == (1, 1)
    assert answer["errors"] == ["Row 2: invalid insurance_expires_at '31/12/2099', expected YYYY-MM-DD"]
    assert sql("SELECT array_agg(license_number) FROM contractor_licenses")[0] == ["L-2"]


def _contractor(license_number):
    return sql(
        "SELECT status, license_type, contact_name, email, phone, address FROM contractor_licenses WHERE license_number = %s",
        license_number,
    )


FULL_HEADER = "license_number,business_name,status,license_type,contact_name,email,phone,address"


@pytest.mark.parametrize("status", ["pending", "suspended", "expired", "revoked"])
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
        "L-1,New Name,banned,Plumbing,Pat,pat@example.com,555-0199,2 Elm St",
        "L-2,Pat Homes,actve,,,,,",
        "L-3,Elm Homes,,,,,,",
    )
    assert (answer["imported"], answer["skipped"]) == (1, 2)
    assert [e.split(",")[0] for e in answer["errors"]] == ["Row 2: invalid status 'banned'", "Row 3: invalid status 'actve'"]
    assert list(_contractor("L-1")) == before
    assert _contractor("L-2") is None
    assert list(_contractor("L-3")) == ["active", "General Contractor", "", "", "", ""]


def test_the_contractor_template_imports_an_insured_contractor(admin_client):
    template = admin_client.get("/api/permits/contractors/import-template.csv").text
    assert ok(agree(admin_client, "POST", "/api/permits/contractors/import-csv", files={"file": ("t.csv", template, "text/csv")}))["imported"] == 1
    assert _insured_until("BC-10421") == day(365)


def _history(license_number):
    """What the audit log holds about one contractor: [action: summary]."""
    return sql(
        "SELECT array_agg(a.action || ': ' || a.summary ORDER BY a.id) FROM core_audit_log a "
        "JOIN contractor_licenses c ON a.target_id = c.id::text "
        "WHERE a.target_type = 'contractor_licenses' AND c.license_number = %s",
        license_number,
    )[0] or []


def test_an_import_is_recorded_in_each_contractors_history(admin_client):
    header = "license_number,business_name,status"
    _import_contractors(admin_client, header, "L-2,Pat Homes,")
    _import_contractors(admin_client, header, "L-1,Oakridge Builders,")
    number = sql("SELECT id FROM contractor_licenses WHERE license_number = 'L-1'")[0]
    made = "permits.contractor_create: L-1 (Oakridge Builders)"
    assert _history("L-1") == [made]
    _import_contractors(admin_client, header, "L-1,Oakridge Builders,")  # nothing new
    assert _history("L-1") == [made]
    _import_contractors(admin_client, header, "L-1,Oakridge Homes,")
    _import_contractors(admin_client, header, "L-1,Oakridge Homes,suspended")
    assert _history("L-1") == [
        made,
        f"permits.contractor_update: Updated contractor #{number}",
        f"permits.contractor_update: Updated contractor #{number}: status active -> suspended",
    ]
    assert _history("L-2") == ["permits.contractor_create: L-2 (Pat Homes)"]
    assert sql("SELECT business_name, status FROM contractor_licenses WHERE license_number = 'L-2'") == ("Pat Homes", "active")
    assert sql("SELECT count(*) FROM core_audit_log WHERE action = 'permits.contractors_import_csv'") == (5,)


def test_a_status_changed_on_screen_is_named_in_the_history(admin_client):
    contractor = make_contractor(admin_client, license_number="L-9")
    url = f"/api/permits/contractors/{contractor['id']}"
    ok(agree(admin_client, "PATCH", url, json={"status": "suspended"}))
    ok(admin_client.patch(url, json={"phone": "555-0100"}))
    assert _history("L-9")[1:] == [
        f"permits.contractor_update: Updated contractor #{contractor['id']}: status active -> suspended",
        f"permits.contractor_update: Updated contractor #{contractor['id']}",
    ]


def _import_permits(admin, *rows):
    text = "\n".join(["permit_number,applicant_name,status,payment_status,permit_kind,revocation_reason", *rows])
    return ok(agree(admin, "POST", "/api/permits/import-csv", files={"file": ("a.csv", text, "text/csv")}))


def _old_permit(number):
    row = sql("SELECT status, payment_status, permit_kind, issued_at IS NOT NULL FROM permits WHERE permit_number = %s", number)
    return tuple(row) if row else None


@pytest.mark.parametrize(
    "status",
    ["submitted", "under_review", "needs_info", "approved", "issued", "denied", "closed",
     "revoked", "withdrawn", "expired", "cancelled"],
)
def test_a_past_permit_keeps_the_status_in_the_spreadsheet(admin_client, status):
    why = "Lapsed insurance" if status == "revoked" else ""
    assert _import_permits(admin_client, f"OLD-1,Pat,{status.upper()},refunded,annual_license,{why}")["imported"] == 1
    # Only an issued or closed permit is given an issue date.
    assert _old_permit("OLD-1") == (status, "refunded", "annual_license", status in ("issued", "closed"))


@pytest.mark.parametrize(("status", "steps"), [
    ("needs_info", ["revisions_required"]), ("submitted", ["in_progress"]), ("under_review", ["in_progress"]), ("closed", None)])
def test_an_undecided_past_permit_starts_with_the_step_that_fits_its_status(admin_client, status, steps):
    assert _import_permits(admin_client, f"OLD-1,Pat,{status},unpaid,construction,") == {"imported": 1, "skipped": 0, "errors": []}
    assert sql("SELECT array_agg(status) FROM permit_workflow_steps") == (steps,)


def test_a_past_revoked_permit_says_why(admin_client):
    answer = _import_permits(
        admin_client, "OLD-1,Pat,revoked,,,", "OLD-2,Pat,revoked,,,   ", f"OLD-3,Pat,revoked,,,{'x' * 2001}",
        f"OLD-4,Pat,revoked,,,{'x' * 2000}", "OLD-5,Pat,closed,,,Not a revocation",
    )
    assert (answer["imported"], answer["skipped"]) == (2, 3)
    assert answer["errors"] == [
        f"Row {n}: a revoked permit needs a revocation_reason of at most 2000 characters" for n in (2, 3, 4)
    ]
    reasons = "SELECT revocation_reason, revoked_from_status FROM permits WHERE permit_number = %s"
    assert tuple(sql(reasons, "OLD-4")) == ("x" * 2000, "")
    assert tuple(sql(reasons, "OLD-5")) == ("", "")
    logged = "SELECT count(*) FROM permit_activity_log l JOIN permits p ON p.id = l.permit_id WHERE p.permit_number = %s AND l.action = 'Revoked'"
    assert (sql(logged, "OLD-4")[0], sql(logged, "OLD-5")[0]) == (1, 0)
    assert sql("SELECT count(*) FROM core_audit_log WHERE summary LIKE 'OLD-4: imported as revoked. Reason: x%%'")[0] == 1


def test_a_draft_cannot_be_imported(admin_client):
    answer = _import_permits(admin_client, "OLD-1,Pat,Draft,,", "OLD-2,Pat,,,")
    assert (answer["imported"], answer["skipped"]) == (1, 1)
    assert answer["errors"] == [
        "Row 2: status 'draft' cannot be imported: a draft is an application its applicant has not finished"
    ]
    assert _old_permit("OLD-1") is None


def test_blank_cells_in_a_past_permit_have_defaults(admin_client):
    assert _import_permits(admin_client, "OLD-1,Pat,,,")["imported"] == 1
    assert _old_permit("OLD-1") == ("closed", "unpaid", "construction", True)


def _import_fees(admin, *rows):
    text = "\n".join(["permit_number,applicant_name,fee_amount,payment_status", *rows])
    return ok(agree(admin, "POST", "/api/permits/import-csv", files={"file": ("a.csv", text, "text/csv")}))


def _money(number):
    return sql(
        "SELECT p.payment_status, array_agg(e.entry_type || ':' || e.amount_cents ORDER BY e.id) FILTER (WHERE e.id IS NOT NULL) "
        "FROM permits p LEFT JOIN permit_fee_entries e ON e.permit_id = p.id WHERE p.permit_number = %s GROUP BY p.id",
        number,
    )


@pytest.mark.parametrize("word", ["paid", ""])
def test_a_paid_past_permit_records_the_payment_of_its_fee(admin_client, word):
    assert _import_fees(admin_client, f'OLD-1,Pat,"$1,150.50",{word}', "OLD-2,Sam,$10.00,unpaid")["imported"] == 2
    assert tuple(_money("OLD-1")) == ("paid", ["fee:115050", "payment:115050"])
    assert tuple(_money("OLD-2")) == ("unpaid", None)


@pytest.mark.parametrize("fee, word", [("", "paid"), ("$150 + $100/hr", "paid"), ("$150 + $100/hr", "")])
def test_a_paid_past_permit_without_one_plain_fee_is_left_out(admin_client, fee, word):
    answer = _import_fees(admin_client, f"OLD-1,Pat,{fee},{word}")
    assert answer["imported"] == 0
    assert "needs the amount paid" in answer["errors"][0]
    assert _money("OLD-1") is None


def test_a_past_permit_with_a_zero_fee_is_not_called_paid(admin_client):
    assert _import_fees(admin_client, "OLD-1,Pat,$0.00,paid")["imported"] == 1
    assert tuple(_money("OLD-1")) == ("unpaid", None)


def test_an_unknown_word_in_a_past_permit_is_reported_and_the_row_left_out(admin_client):
    answer = _import_permits(
        admin_client, "OLD-1,Pat,revokd,,", "OLD-2,Pat,,part paid,", "OLD-3,Pat,,,license", "OLD-4,Pat,denied,waived,",
    )
    assert (answer["imported"], answer["skipped"]) == (1, 3)
    assert [e.split(",")[0] for e in answer["errors"]] == [
        "Row 2: invalid status 'revokd'",
        "Row 3: invalid payment_status 'part paid'",
        "Row 4: invalid permit_kind 'license'",
    ]
    assert [_old_permit(f"OLD-{n}") for n in (1, 2, 3)] == [None] * 3
    assert _old_permit("OLD-4") == ("denied", "waived", "construction", False)


def test_an_import_does_not_run_in_the_demo(admin_client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    assert [_import(admin_client, path, "").status_code for path in IMPORTS] == [403] * 3


@pytest.mark.parametrize("paid", ["paid", "unpaid", "waived"])
def test_a_past_permit_with_an_overlong_fee_is_reported_and_left_out(admin_client, paid):
    rows = [f"OLD-{n},Pat,closed,{paid},{'$5.00'.ljust(length, '.')}" for n, length in ((1, 501), (2, 500))]
    text = "\n".join(["permit_number,applicant_name,status,payment_status,fee_amount", *rows])
    answer = ok(agree(admin_client, "POST", "/api/permits/import-csv", files={"file": ("a.csv", text, "text/csv")}))
    assert answer["errors"][0] == "Row 2: fee_amount can have at most 500 characters"
    # A paid row must also give one plain figure, which the shorter fee is not.
    assert sql("SELECT array_agg(permit_number) FROM permits") == (None if paid == "paid" else ["OLD-2"],)
