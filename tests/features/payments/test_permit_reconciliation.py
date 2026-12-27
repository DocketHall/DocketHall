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
"""Permit fees in the general ledger reconciliation report."""

import csv
import io

import pytest

from tests.support.payments import make_bill, make_permit, ok, sql
from tests.support.questions import agree

URL = "/api/payments/reconciliation"


def exported(admin, **params):
    return list(csv.DictReader(io.StringIO(admin.get(f"{URL}.csv", params=params).content.decode("utf-8-sig"))))


def numbers(admin, **params):
    return [row["Reference #"] for row in exported(admin, **params)]


def entry(permit, kind, cents, paid_at):
    sql("INSERT INTO permit_fee_entries (permit_id, entry_type, description, amount_cents, paid_at) VALUES (%s, %s, 'x', %s, %s)",
        permit["id"], kind, cents, paid_at)


@pytest.fixture()
def permits(admin_client, applicant_client):
    """One with nothing paid, one partly paid and refunded, and one paid in full."""
    ok(admin_client.put("/api/branding", json={"city_timezone": "America/Chicago"}))
    unpaid, partly, marked = (make_permit(admin_client, applicant_client, fee) for fee in ("$100.00", "$80.00", "$30.00"))
    sql("UPDATE permits SET parcel_id = 'P-1' WHERE id = %s", unpaid["id"])
    sql("UPDATE permit_uses SET gl_account_code = 'GL-P' WHERE id = (SELECT permit_use_id FROM permits WHERE id = %s)", unpaid["id"])
    sql("UPDATE permits SET created_at = '2026-01-10 12:00+00' WHERE id = %s", unpaid["id"])
    entry(partly, "payment", 5000, "2026-02-02 05:30+00")  # still February 1 in Chicago
    entry(partly, "refund", 1000, None)
    entry(marked, "payment", 3000, "2026-03-05 12:00+00")
    sql("UPDATE permits SET payment_status = 'paid' WHERE id = %s", marked["id"])
    return [p["permit_number"] for p in (unpaid, partly, marked)]


def test_each_permit_with_a_fee_is_a_line_after_the_bills(admin_client, applicant_client, permits):
    unpaid, partly, marked = permits
    make_permit(admin_client, applicant_client, "")
    bill = make_bill(admin_client)
    rows = exported(admin_client)
    assert [r["Reference #"] for r in rows] == [bill["reference_number"], marked, partly, unpaid]
    paid = {r["Reference #"]: (r["Total Billed"], r["Collected"], r["Payment Status"], r["Paid At"][:10]) for r in rows[1:]}
    assert paid[unpaid] == ("$100.00", "$0.00", "Unpaid", "")
    assert paid[partly][:3] == ("$80.00", "$40.00", "Unpaid") and paid[partly][3]
    assert paid[marked] == ("$30.00", "$30.00", "Paid", "2026-03-05")
    line = rows[-1]
    use, kind, address = sql("SELECT permit_use_name, permit_type_name, property_address FROM permits WHERE permit_number = %s", unpaid)
    assert line == {
        "Reference #": unpaid, "Bill Type": "Permit", "GL Account Code": "GL-P", "Account #": "P-1",
        "Payer Name": "Alex Applicant", "Service Address": address, "Description": f"{kind} - {use}",
        "Total Billed": "$100.00", "Collected": "$0.00", "Outstanding": "$100.00", "Payment Status": "Unpaid", "Paid At": "",
        "Payment Method": "", "Payment Ref": "",
    }


def test_the_file_says_how_a_permit_was_paid_and_when_by_the_clocks_in_the_city(admin_client, permits):
    _unpaid, partly, marked = permits
    sql("UPDATE permit_fee_entries SET payment_method = 'check', reference_number = '77' WHERE amount_cents = 3000")
    sql("UPDATE permit_fee_entries SET payment_method = 'stripe', reference_number = 'cs_1' WHERE amount_cents IN (5000, 1000)")
    entry({"id": sql("SELECT id FROM permits WHERE permit_number = %s", partly)[0]}, "payment", 100, "2026-01-02 12:00+00")
    lines = {r["Reference #"]: (r["Paid At"], r["Payment Method"], r["Payment Ref"]) for r in exported(admin_client, bill_type="permit")}
    assert lines[partly] == ("2026-02-01 11:30 PM", "Online card payment", "cs_1")
    assert lines[marked] == ("2026-03-05 6:00 AM", "Check", "77")
    sql("UPDATE permit_fee_entries SET payment_method = 'cash', reference_number = 'back', paid_at = '2026-04-01' WHERE entry_type = 'refund'")
    [refunded] = [r for r in exported(admin_client, bill_type="permit") if r["Reference #"] == partly]
    assert (refunded["Payment Method"], refunded["Payment Ref"]) == ("Online card payment", "cs_1")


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


def test_a_draft_and_what_an_ended_permit_left_unpaid_are_not_outstanding(admin_client, applicant_client):
    draft, denied, waived = (make_permit(admin_client, applicant_client, "$100.00") for _ in range(3))
    sql("UPDATE permits SET status = 'draft' WHERE id = %s", draft["id"])
    sql("UPDATE permits SET status = 'denied' WHERE id = %s", denied["id"])
    ok(agree(admin_client, "POST", f"/api/permits/{waived['id']}/fees", json={
        "entry_type": "waiver", "description": "Hardship", "amount_dollars": 100}), 201)
    [total] = ok(admin_client.get(URL, params={"bill_type": "permit"}))["summary"]
    assert (total["count"], total["billed"], total["collected"], total["outstanding"]) == (2, "$200.00", "$0.00", "$0.00")


def test_a_part_waived_permit_counts_as_paid_only_what_was_paid(admin_client, applicant_client):
    permit = make_permit(admin_client, applicant_client, "$200.00")
    for kind, dollars in (("waiver", 50), ("payment", 150)):
        ok(agree(admin_client, "POST", f"/api/permits/{permit['id']}/fees", json={
            "entry_type": kind, "description": kind, "amount_dollars": dollars}), 201)
    [line] = exported(admin_client, bill_type="permit")
    [total] = ok(admin_client.get(URL, params={"bill_type": "permit"}))["summary"]
    assert (line["Total Billed"], line["Collected"], line["Outstanding"]) == ("$200.00", "$150.00", "$0.00")
    assert (total["billed"], total["collected"], total["outstanding"]) == ("$200.00", "$150.00", "$0.00")


def test_the_report_the_queue_and_the_revenue_page_agree_on_permits(admin_client, applicant_client, permits):
    """A listed fee with no ledger row used to be in the first two only, and a draft in the first."""
    draft = make_permit(admin_client, applicant_client, "$500.00")
    sql("UPDATE permits SET status = 'draft' WHERE id = %s", draft["id"])
    [billed, collected, outstanding] = [
        sum(round(float(r[name].strip("$").replace(",", "")) * 100) for r in exported(admin_client, bill_type="permit"))
        for name in ("Total Billed", "Collected", "Outstanding")
    ]
    revenue = ok(admin_client.get("/api/permits/reports/summary"))["revenue"]
    queue = [p["fee_summary"] for p in ok(admin_client.get("/api/permits"))]
    names = ("fees_assessed_cents", "payments_cents", "balance_due_cents")
    assert (billed, collected, outstanding) == (21000, 7000, 14000)
    assert tuple(revenue[n] for n in names) == tuple(sum(s[n] for s in queue) for n in names) == (billed, collected, outstanding)
