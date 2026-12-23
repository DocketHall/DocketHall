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
"""Which staff may see and change which bills."""
"""Permit fees in the general ledger reconciliation report."""

import csv
import io

import pytest

from tests.support.payments import make_bill, make_permit, ok, sql

URL = "/api/payments/reconciliation"


def exported(admin, **params):
    return list(csv.DictReader(io.StringIO(admin.get(f"{URL}.csv", params=params).text)))


def numbers(admin, **params):
    return [row["Reference #"] for row in exported(admin, **params)]


def entry(permit, kind, cents, paid_at):
    sql("INSERT INTO permit_fee_entries (permit_id, entry_type, description, amount_cents, paid_at) VALUES (%s, %s, 'x', %s, %s)",
        permit["id"], kind, cents, paid_at)


@pytest.fixture()
def permits(admin_client, applicant_client):
    """One with nothing paid, one partly paid and refunded, and one marked as paid without an entry."""
    ok(admin_client.put("/api/branding", json={"city_timezone": "America/Chicago"}))
    unpaid, partly, marked = (make_permit(admin_client, applicant_client, fee) for fee in ("$100.00", "$80.00", "$30.00"))
    sql("UPDATE permits SET parcel_id = 'P-1' WHERE id = %s", unpaid["id"])
    sql("UPDATE permit_uses SET gl_account_code = 'GL-P' WHERE id = (SELECT permit_use_id FROM permits WHERE id = %s)", unpaid["id"])
    sql("UPDATE permits SET created_at = '2026-01-10 12:00+00' WHERE id = %s", unpaid["id"])
    entry(partly, "payment", 5000, "2026-02-02 05:30+00")  # still February 1 in Chicago
    entry(partly, "refund", 1000, None)
    sql("UPDATE permits SET payment_status = 'paid', updated_at = '2026-03-05 12:00+00' WHERE id = %s", marked["id"])
    return [p["permit_number"] for p in (unpaid, partly, marked)]


def test_each_permit_with_a_fee_is_a_line_after_the_bills(admin_client, applicant_client, permits):
    unpaid, partly, marked = permits
    make_permit(admin_client, applicant_client, "")
    bill = make_bill(admin_client)
    rows = exported(admin_client)
    assert [r["Reference #"] for r in rows] == [bill["reference_number"], marked, partly, unpaid]
    paid = {r["Reference #"]: (r["Amount Due"], r["Amount Paid"], r["Payment Status"], r["Paid At"][:10]) for r in rows[1:]}
    assert paid[unpaid] == ("$100.00", "", "unpaid", "")
    assert paid[partly][:3] == ("$80.00", "$40.00", "unpaid") and paid[partly][3]
    assert paid[marked] == ("$30.00", "$30.00", "paid", "2026-03-05")
    line = rows[-1]
    use, kind, address = sql("SELECT permit_use_name, permit_type_name, property_address FROM permits WHERE permit_number = %s", unpaid)
    assert line == {
        "Reference #": unpaid, "Bill Type": "permit", "GL Account Code": "GL-P", "Account #": "P-1",
        "Payer Name": "Alex Applicant", "Service Address": address, "Description": f"{kind} - {use}",
        "Amount Due": "$100.00", "Amount Paid": "", "Payment Status": "unpaid", "Paid At": "",
        "Payment Method": "permit", "Payment Ref": unpaid,
    }


def test_the_report_can_be_narrowed_by_type_and_status(admin_client, permits):
    unpaid, partly, marked = permits
    bill = make_bill(admin_client)["reference_number"]
    assert numbers(admin_client, bill_type="permit", payment_status="paid") == [marked]
    assert numbers(admin_client, payment_status="unpaid") == [bill, partly, unpaid]
    assert numbers(admin_client, bill_type="citation") == [bill]
    assert numbers(admin_client, bill_type="permit,citation", payment_status="unpaid") == [bill, partly, unpaid]


def test_dates_are_days_in_the_city_when_paid_or_else_when_created(admin_client, permits):
    unpaid, partly, marked = permits
    assert numbers(admin_client, date_from="2026-02-01", date_to="2026-02-01") == [partly]
    assert numbers(admin_client, date_from="2026-02-02", date_to="2026-03-05") == [marked]
    assert numbers(admin_client, date_to="2026-01-10") == [unpaid]


def test_totals_add_up_permits_by_account_code(admin_client, permits):
    answer = ok(admin_client.get(URL, params={"bill_type": "permit"}))
    assert answer == {"total_rows": 3, "summary": [
        {"gl_account_code": "(Unassigned)", "count": 2, "billed": "$110.00", "collected": "$70.00", "outstanding": "$40.00"},
        {"gl_account_code": "GL-P", "count": 1, "billed": "$100.00", "collected": "$0.00", "outstanding": "$100.00"},
    ]}
