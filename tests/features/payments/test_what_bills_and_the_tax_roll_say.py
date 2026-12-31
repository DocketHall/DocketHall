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
"""The words and amounts printed on receipts, utility statements and the county's tax roll."""

import csv
import io

import pytest

from tests.support.payments import make_account, make_bill, ok, sql
from tests.support.permits import pdf_text
from tests.support.questions import agree

ROLL = "/api/utilities/tax-certification"


def paper(admin, bill):
    res = admin.get(f"/api/payments/bills/{bill['id']}/receipt.pdf")
    assert res.status_code == 200, res.text
    return pdf_text(res.content)


def test_a_receipt_lists_each_charge_the_total_and_what_was_paid(admin_client):
    bill = make_bill(admin_client, amount_due="$1,234.50", service_address="12 Elm St", due_date="2030-02-03", line_items=[
        {"label": "Fine", "amount": "$900.00"}, {"label": "Court fee", "amount": "$334.50"}])
    ok(admin_client.post(f"/api/payments/bills/{bill['id']}/record-payment", json={"payment_amount": "34.25"}))
    text = paper(admin_client, bill)
    assert f"Reference#{bill['reference_number']}TypeMunicipalCitationStatusPartlypaid" in text
    assert "12ElmSt" in text and "DueDate3Feb2030" in text
    assert "Fine$900.00Courtfee$334.50TotalBilled$1,234.50AmountPaid$34.25" in text


def test_the_lines_still_add_up_after_a_late_fee(admin_client):
    plain = make_bill(admin_client, description="Broken fence", due_date="2026-01-10")
    itemized = make_bill(admin_client, due_date="2026-01-10", line_items=[{"label": "Fine", "amount": "$100.00"}])
    ok(agree(admin_client, "POST", "/api/payments/bills/apply-late-fees", json={"bill_type": "citation", "flat_fee": "15"}))
    for bill, label in ((plain, "Brokenfence"), (itemized, "Fine")):
        assert f"{label}$100.00Past-DueLateFee$15.00TotalBilled$115.00" in paper(admin_client, bill)


def test_a_statement_shows_the_old_balance_the_charges_and_the_price_of_paying_late(admin_client):
    ok(admin_client.put("/api/utilities/settings", json={
        "utility_name": "Oakridge Water", "payable_to": "City of Oakridge", "late_fee_mode": "flat", "late_fee_flat": 15}))
    made = make_account(admin_client, previous_balance=12.34)
    bill = ok(agree(admin_client, "POST", "/api/utilities/generate-bill", json={
        "account_id": made["id"], "due_date": "2030-02-03", "payments": 2, "line_items_override": [
            {"label": "WATER", "amount": "$60.10"}, {"label": "SEWER", "amount": "$40.01"}]}), 201)
    text = paper(admin_client, bill)
    for part in ("OakridgeWater", "WaterCustomer", f"AccountNumber{made['account_number']}", "DueDate3Feb2030",
                 "PreviousBalance$12.34Payments$2.00", "WATER$60.10SEWER$40.01TotalDue$110.45",
                 "paidafterDueDateof3Feb2030", "$125.45", "PAYABLETO:CITYOFOAKRIDGE"):
        assert part.upper() in text.upper(), part


@pytest.mark.parametrize("adjustments, printed", [(5, "$5.00"), (0, "None")])
def test_a_statement_shows_the_adjustment_or_says_there_is_none(admin_client, adjustments, printed):
    made = make_account(admin_client)
    bill = ok(agree(admin_client, "POST", "/api/utilities/generate-bill", json={
        "account_id": made["id"], "adjustments": adjustments, "line_items_override": [{"label": "WATER", "amount": "$20.00"}]}), 201)
    assert f"ADJUSTMENTS{printed}".upper() in paper(admin_client, bill).upper()


def test_the_tax_roll_has_the_right_accounts_and_sums(admin_client):
    ok(admin_client.put("/api/utilities/settings", json={"tax_cert_min_balance": 50, "tax_cert_admin_fee": 35.5}))
    numbers = [make_account(admin_client, f"R-{n}", parcel_id=f"PAR-{n}", previous_balance=owed)["account_number"]
               for n, owed in enumerate((1234.56, 50.01, 50, 0))]

    def roll():
        rows = list(csv.reader(io.StringIO(admin_client.get(f"{ROLL}.csv?year=2030").text)))[1:]
        return pdf_text(admin_client.get(f"{ROLL}.pdf?year=2030").content), [(r[3], *r[6:]) for r in rows]

    sums = [("R-0", "1234.56", "35.50", "1270.06"), ("R-1", "50.01", "35.50", "85.51")]
    text, rows = roll()
    assert rows == sums
    assert "PendingCertification(2030)" in text and "Accounts:2·TotalAssessment:$1,355.57" in text
    assert "$1,234.56$35.50$1,270.06" in text and "$50.01$35.50$85.51" in text
    assert not any(n in text for n in numbers[2:])
    done = ok(agree(admin_client, "POST", f"{ROLL}/certify?year=2030"))
    assert done["certified_count"] == 2
    # The county keeps the amounts it was sent, whatever changes here later.
    ok(admin_client.put("/api/utilities/settings", json={"tax_cert_admin_fee": 99}))
    sql("UPDATE utility_accounts SET previous_balance_cents = 70000, customer_name = 'New Owner'")
    text, rows = roll()
    assert rows == sums
    assert "CertifiedtoPropertyTaxes(2030)" in text and "TotalAssessment:$1,355.57" in text and "NewOwner" not in text
