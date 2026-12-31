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
"""Source rules for billing that no request could show."""
"""An amount a person types is read the same way in every form, import and assistant tool."""

import pytest
from app.values import money

from tests.support.assistant import done, refused
from tests.support.payments import make_bill, make_permit, ok, sql, upload
from tests.support.questions import agree

UNCLEAR = ["1,23", "1,2345", "$10 + $20", "abc", "1.005", "nan"]


@pytest.mark.parametrize(("text", "cents"), [
    ("$1,234.50", 123450), (19.8, 1980), (100, 10000), ("-$5.00", -500), ("- $5", -500), ("-0", 0), ("", None), (None, None), (0, 0),
])
def test_a_credit_is_read_and_written_back(text, cents):
    assert money.read_signed_cents(text) == cents
    if cents is not None:
        assert money.read_signed_cents(money.format_cents(cents)) == cents


def test_half_a_cent_is_written_as_a_whole_one():
    assert (money.format_dollars(1.125), money.format_dollars(-1.125), money.format_dollars(1.12)) == ("$1.13", "-$1.13", "$1.12")


@pytest.mark.parametrize(("typed", "problem"), [
    *((text, "Enter a dollar amount") for text in UNCLEAR),
    ("", "above zero"), ("0.00", "above zero"), ("-5", "above zero"), ("20,000,000.01", "at most $20,000,000.00"),
])
def test_a_bill_or_a_payment_is_not_guessed(admin_client, typed, problem):
    bill = make_bill(admin_client, amount_due="1,234.50")
    assert bill["amount_due"] == "$1,234.50"
    paid = admin_client.post(f"/api/payments/bills/{bill['id']}/record-payment", json={"payment_amount": typed, "payment_method": "Cash"})
    for field, answer in {
        "amount_due": admin_client.patch(f"/api/payments/bills/{bill['id']}", json={"amount_due": typed}),
        "payment_amount": paid,
    }.items():
        assert answer.status_code in (400, 422), answer.text
        [said] = answer.json()["detail"]
        assert said["loc"][-1] == field and problem in said["msg"]


def test_the_largest_amount_is_taken():
    assert money.cents_above_zero("20,000,000.00") == 2_000_000_000
    assert money.cents_above_zero("0.01") == 1
    assert money.optional_amount("", "fee") == 0


@pytest.mark.parametrize(("typed", "problem"), [*((text, "Enter a dollar amount") for text in UNCLEAR), ("0", "above zero"), (-5, "above zero")])
def test_a_permit_fee_is_not_guessed(admin_client, applicant_client, typed, problem):
    url = f"/api/permits/{make_permit(admin_client, applicant_client)['id']}/fees"
    refusal = admin_client.post(url, json={"entry_type": "fee", "description": "Review", "amount_dollars": typed})
    assert refusal.status_code == 422
    [said] = refusal.json()["detail"]
    assert said["loc"][-1] == "amount_dollars" and problem in said["msg"]
    permit = ok(agree(admin_client, "POST", url, json={"entry_type": "fee", "description": "Review", "amount_dollars": "1,234.50"}), 201)
    assert [e["amount_cents"] for e in permit["fee_entries"] if e["description"] == "Review"] == [123450]


@pytest.mark.usefixtures("admin_client")
def test_the_assistant_reads_amounts_as_the_forms_do():
    bill = done("create_citation", payer_name="Pat", description="Parking", amount_due="1,234.50")["reference_number"]
    assert sql("SELECT amount_due_cents FROM municipal_bills WHERE reference_number = %s", bill)[0] == 123450
    for text in UNCLEAR:
        assert refused("create_citation", payer_name="Pat", description="Parking", amount_due=text).startswith("amount_due: Enter a dollar amount")
        assert "Enter a dollar amount" in refused("record_bill_payment", reference_number=bill, amount_paid=text)
    assert "at most $1,000,000.00" in refused("record_bill_payment", reference_number=bill, amount_paid="1,000,000.01")
    assert "above zero" in refused("record_bill_payment", reference_number=bill, amount_paid="0")


def test_an_imported_bill_is_not_guessed(admin_client):
    head = "bill_type,payer_name,amount_due,due_date\n"
    answer = upload(admin_client, "/api/payments/bills/import-csv", head + 'misc,Pat,"1,23",2099-01-01\nmisc,Pat,"1,234.50",2099-01-01\n')
    assert "Enter a dollar amount" in answer.text, answer.text


@pytest.mark.parametrize(("amount", "answer"), [("1,23", None), ("-$5.00", "-$5.00"), (12, "$12.00"), ("1,000,000.01", None), ("1,000,000", "$1,000,000.00"), ("", None)])
def test_a_utility_charge_typed_by_staff(amount, answer):
    from app.modules.utilities.rates import LineItemOverrideIn

    if answer:
        assert LineItemOverrideIn(label="Hydrant", amount=amount).amount == answer
    else:
        with pytest.raises(ValueError, match="amount"):
            LineItemOverrideIn(label="Hydrant", amount=amount)


def test_an_amount_of_a_field_has_the_limit_of_every_entered_amount():
    assert money.require_one_amount("$20,000,000") == "$20,000,000" and money.require_one_amount("") == ""
    with pytest.raises(ValueError, match=r"Enter at most \$20,000,000.00"):
        money.require_one_amount("$20,000,000.01")


def test_a_rate_or_deposit_may_be_as_large_as_any_amount_and_no_larger():
    from app.refusals import Refusal
    from app.values.money import MAX_ENTERED_CENTS, require_plain_amount

    assert require_plain_amount("20000000.00", "deposit") == MAX_ENTERED_CENTS
    with pytest.raises(Refusal):
        require_plain_amount("20000000.01", "deposit")
