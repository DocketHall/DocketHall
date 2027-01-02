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


"""Bills, citations and payments made through the assistant."""

import re

import pytest

from tests.support.assistant import ADMIN, done, refused, sql, staff, while_uncommitted
from tests.support.days import day

pytestmark = pytest.mark.usefixtures("admin_client")

BILLS = [("create_utility_bill", "UTIL"), ("create_citation", "CIT")]


@pytest.fixture()
def bill():
    return done("create_utility_bill", payer_name="Pat Payer", amount_due="50")["reference_number"]


def saved(ref):
    due, paid, status, day_due = sql(
        "SELECT amount_due_cents, amount_paid_cents, payment_status, due_date FROM municipal_bills WHERE reference_number = %s", ref)[0]
    return due, paid, status, str(day_due or "")


@pytest.mark.parametrize("amount", ["0", "-5", "nan", "inf", "-inf", "$0", "1000000.01", "ten", ""])
def test_amounts_must_be_real_and_reasonable(bill, amount):
    for tool, _ in BILLS:
        assert "amount_due" in refused(tool, payer_name="Pat", amount_due=amount)
    assert "amount_paid" in refused("record_bill_payment", reference_number=bill, amount_paid=amount)
    assert sql("SELECT count(*) FROM municipal_bills") == [(1,)]
    assert saved(bill)[:3] == (5000, None, "unpaid")


@pytest.mark.parametrize("amount", ["0", "-5", "nan", "inf", "ten"])
def test_a_bill_cannot_be_changed_to_an_impossible_amount(bill, amount):
    assert "amount_due" in refused("update_bill", reference_number=bill, amount_due=amount)
    assert saved(bill)[0] == 5000


@pytest.mark.parametrize("tool,prefix", BILLS)
def test_a_new_bill_is_saved_with_a_clean_amount_and_a_number_nobody_can_guess(tool, prefix):
    due = day(60)
    refs = [done(tool, payer_name="Pat", description="Parking", amount_due="$1,234.5", due_date=due)["reference_number"] for _ in range(2)]
    assert all(re.fullmatch(rf"{prefix}-\d{{5,}}-[0-9A-F]{{8}}", r) for r in refs), refs
    assert refs[0][-8:] != refs[1][-8:]
    assert saved(refs[0]) == (123450, None, "unpaid", due)


@pytest.mark.parametrize("due", ["02/30/2027", "2027-02-30", "soon"])
def test_due_dates_must_be_real_dates(bill, due):
    for tool, _ in BILLS:
        assert "due_date: Enter a valid date, such as 2026-12-31" in refused(tool, payer_name="Pat", amount_due="5", due_date=due)
    assert "YYYY-MM-DD" in refused("update_bill", reference_number=bill, due_date=due)
    assert sql("SELECT count(*) FROM municipal_bills") == [(1,)]


def test_payments_go_through_the_ledger_until_the_bill_is_settled(bill):
    assert done("record_bill_payment", reference_number=bill, amount_paid="$20")["payment_status"] == "partial"
    assert "payment_method" in refused("record_bill_payment", reference_number=bill, amount_paid="30", payment_method="bitcoin")
    done("record_bill_payment", reference_number=bill, amount_paid="30", payment_method="Cash", payment_ref="R-1")
    assert saved(bill)[2] == "paid"
    assert sql("SELECT kind, amount_cents, payment_method, recorded_by FROM bill_transactions ORDER BY id") == [
        ("payment", 2000, "check", "admin"), ("payment", 3000, "cash", "admin"),
    ]
    refused("record_bill_payment", reference_number=bill, amount_paid="1")
    assert "paid" in refused("update_bill", reference_number=bill, amount_due="10")


@pytest.mark.parametrize("tool,args", [("record_bill_payment", {"amount_paid": "5"}), ("update_bill", {"amount_due": "5"})])
@pytest.mark.parametrize("make,own,other,module", [
    ("create_utility_bill", "utilities.manage", "citations.manage", "utilities"),
    ("create_citation", "citations.manage", "utilities.manage", "citations"),
])
def test_a_bill_needs_the_permission_and_module_of_its_kind(admin_client, tool, args, make, own, other, module):
    ref = done(make, payer_name="Pat", description="Parking", amount_due="50")["reference_number"]
    refused(tool, staff(other), reference_number=ref, **args)
    assert saved(ref)[:3] == (5000, None, "unpaid")
    admin_client.patch(f"/api/modules/admin/{module}", json={"enabled": False})
    assert f"'{module}' module" in refused(tool, reference_number=ref, **args)
    admin_client.patch(f"/api/modules/admin/{module}", json={"enabled": True})
    done(tool, staff(own), reference_number=ref, **args)


def test_a_bill_being_paid_cannot_be_changed_at_the_same_moment(bill):
    error = while_uncommitted(
        "UPDATE municipal_bills SET payment_status = 'paid' WHERE reference_number = %s", (bill,),
        lambda: refused("update_bill", reference_number=bill, amount_due="1"),
    )
    assert "paid" in error and saved(bill)[0] == 5000


def test_unknown_bills_are_reported(bill):
    assert "not found" in refused("record_bill_payment", reference_number="UTL-0", amount_paid="5")
    assert "not found" in refused("update_bill", ADMIN, reference_number="UTL-0", amount_due="5")


def test_bill_lists_are_separate_and_can_be_searched(bill):
    citation = done("create_citation", payer_name="Sam Speeder", amount_due="75", description="Parking")["reference_number"]
    assert [b["reference_number"] for b in done("list_utility_bills", query="pat")["utility_bills"]] == [bill]
    assert [c["reference_number"] for c in done("list_citations", payment_status="UNPAID")["citations"]] == [citation]
    assert done("list_citations", query="Pat Payer")["citations"] == []


def test_the_answer_says_whether_the_payer_was_told():
    """The person who confirms sees only the summary."""
    from app.ai_assistant import execute_tool

    made, issued = execute_tool("create_citation", {"payer_name": "Pat", "description": "Parking", "amount_due": "50"}, ADMIN)
    ref = made["reference_number"]
    nobody = "No email address was given or confirmed, so tell them yourself."
    assert issued["summary"] == f"Issued citation {ref} ($50.00) to Pat. {nobody}"
    changed = execute_tool("update_bill", {"reference_number": ref, "notes": "Called"}, ADMIN)[1]
    assert changed["summary"] == f"Updated {ref}"
    paid = execute_tool("record_bill_payment", {"reference_number": ref, "amount_paid": "50"}, ADMIN)[1]
    assert paid["summary"] == f"Recorded $50.00 payment on {ref} (Pat). {nobody}"
