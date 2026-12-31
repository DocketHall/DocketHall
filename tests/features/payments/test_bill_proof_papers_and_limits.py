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

"""What opens a bill to a stranger, what its papers say, how late fees are worked out, and import limits."""

from decimal import Decimal

import pytest

from tests.support.payments import make_bill, ok, sql, upload
from tests.support.permits import pdf_text

IMPORT = "/api/payments/bills/import-csv"


def bill_row(**over):
    return {"amount_due_cents": 10000, "amount_paid_cents": 3000, "line_items": [
        {"label": "Water", "amount": "$90.00"}, {"label": "Past-Due Late Fee", "amount": "$10.00"},
    ], **over}


def test_the_amounts_on_a_bill_are_what_was_billed_owed_and_billed_before_the_late_fee():
    from app.payments.bill_access import _bill_amounts_cents

    assert _bill_amounts_cents(bill_row()) == {10000, 9000, 7000}
    assert _bill_amounts_cents(bill_row(amount_paid_cents=10000)) == {10000, 9000}


def test_an_account_opens_with_the_customer_of_its_three_newest_bills_but_not_with_an_amount(admin_client, anon_client):
    for name, address in (("Ann Early", "8 Oak St"), ("Pat Doe", "9 Oak St"), ("Pat Doe", "9 Oak St"), ("Lee Roe", "9 Oak St")):
        bill = make_bill(
            admin_client, bill_type="utility", account_number="W-77", amount_due="22.00", payer_name=name, service_address=address
        )

    def found(detail):
        return len(ok(anon_client.get("/api/payments/bills/public-lookup", params={"q": "W-77", "verify": detail})))

    # Many accounts are billed the same amount, and an earlier customer may not see the bills of the next one.
    assert [found(detail) for detail in ("22.00", "early", "8", " ")] == [0, 0, 0, 0]
    assert [found(detail) for detail in ("Doe", "9", bill["reference_number"])] == [4, 4, 4]


def test_a_complaint_number_does_not_open_its_citation_with_a_name_or_street_number(admin_client, anon_client):
    make_bill(admin_client, reference_number="CIT-5", account_number="CMP-77", payer_name="Pat Doe", service_address="9 Oak St")
    for detail in ("Doe", "9"):
        assert ok(anon_client.get("/api/payments/bills/public-lookup", params={"q": "CMP-77", "verify": detail})) == []


def statement(**meta):
    return {"bill_type": "utility", "reference_number": "UTIL-1", "payment_status": "unpaid",
            "statement_meta": {"utility_name": "Water", **meta}}


def test_the_late_amount_is_printed_only_with_both_a_due_date_and_an_amount():
    from app.payments.bill_pdfs import _utility_statement_section_html

    def late_line(**meta):
        return "if paid after Due Date" in _utility_statement_section_html(statement(**meta))

    assert late_line(due_date="2030-01-05", after_due_date_amount="$11.00")
    assert not late_line(after_due_date_amount="$11.00")
    assert not late_line(due_date="2030-01-05")


@pytest.mark.parametrize(("meta", "title"), [
    ({"service_period": "June", "billing_date": "2030-07-01", "due_date": "2030-07-20"}, "Water statement, June"),
    ({"billing_date": "2030-07-01", "due_date": "2030-07-20"}, "Water statement, billed 1 Jul 2030"),
    ({"due_date": "2030-07-20"}, "Water statement, due 20 Jul 2030"),
])
def test_a_statement_is_titled_with_its_period(meta, title):
    from app.payments.bill_pdfs import _statements_title

    assert _statements_title([statement(**meta)]) == title


def test_a_batch_is_titled_with_a_period_only_when_all_share_it():
    from app.payments.bill_pdfs import _statements_title

    june, july = statement(service_period="June"), statement(service_period="July")
    assert _statements_title([june, june]) == "Water statements, June, 2 accounts"
    assert _statements_title([june, july]) == "Water statements, 2 accounts"


def test_a_bill_is_a_receipt_only_once_paid(admin_client):
    bill = make_bill(admin_client)

    def printed():
        res = admin_client.get(f"/api/payments/bills/{bill['id']}/receipt.pdf")
        assert res.status_code == 200, res.text
        return pdf_text(res.content)

    assert "BillingReceipt" not in printed()
    ok(admin_client.post(f"/api/payments/bills/{bill['id']}/record-payment", json={"payment_amount": "100.00"}))
    assert "BillingReceipt" in printed()


def test_only_a_utility_statement_needs_the_reference_added_to_its_file_name():
    from app.payments.bill_pdfs import _bill_file_name, render_bill_pdf

    bill = {"bill_type": "citation", "reference_number": "CIT-9", "payment_status": "unpaid"}
    pdf = render_bill_pdf(bill)

    def name(bill_type, meta):
        return _bill_file_name({**bill, "bill_type": bill_type, "statement_meta": meta}, pdf, "CIT-9")

    plain = name("citation", {})
    assert name("citation", {"cycle": "Q1"}) == plain
    assert name("utility", {}) == plain
    assert name("utility", {"cycle": "Q1"}) != plain


@pytest.mark.parametrize("mode", ["flat", "both", "percent"])
def test_nothing_owed_means_no_late_fee(mode):
    from app.modules.utilities.rates import late_fee_on

    settings = {"late_fee_mode": mode, "late_fee_flat": 15, "late_penalty_pct": 5}
    assert [late_fee_on(settings, Decimal(total)) for total in ("0", "-20")] == [0, 0]


def test_half_a_cent_of_a_late_fee_goes_up():
    from app.modules.utilities.rates import late_fee_on

    assert late_fee_on({"late_fee_mode": "flat", "late_fee_flat": 10.005}, Decimal(50)) == Decimal("10.01")


def test_each_water_tier_covers_the_usage_between_its_limit_and_the_one_before():
    from app.modules.utilities.rates import calculate_utility_charges

    tiers = [{"up_to": 1000, "rate": 1}, {"up_to": 3000, "rate": 2}, {"rate": 10}]
    charged = calculate_utility_charges({"water_tiers": tiers}, outside_city=False, water_consumption=4000, sewer_consumption=0)
    assert charged["line_items"] == [{"label": "WATER CONSUMPTION", "amount": "$15.00"}]


@pytest.mark.parametrize(("amount", "kept"), [(1_000_000, "$1,000,000.00"), (-1_000_000, "-$1,000,000.00")])
def test_a_line_item_may_be_exactly_a_million(amount, kept):
    from app.modules.utilities.rates import LineItemOverrideIn

    assert LineItemOverrideIn(label="Main replacement", amount=amount).amount == kept


@pytest.mark.parametrize(("rows", "status"), [(5000, 200), (5001, 400)])
def test_an_import_takes_five_thousand_rows(admin_client, rows, status):
    # Rows with no amount are left out one by one, which keeps a long file quick.
    assert upload(admin_client, IMPORT, "bill_type,amount_due\n" + "misc,\n" * rows).status_code == status


def test_an_import_sends_at_most_two_hundred_emails(admin_client, monkeypatch):
    from app.payments import bill_emails

    sent = []
    monkeypatch.setattr(bill_emails.mail, "send_direct_email", lambda to, *_a, **_k: sent.extend(to) or len(to))
    text = "bill_type,amount_due,payer_email\n" + "".join(f"misc,5.00,p{n}@example.com\n" for n in range(201))
    result = ok(upload(admin_client, IMPORT, text, send_emails="true"))
    assert (result["created"], result["emailed"], len(sent)) == (201, 200, 200)


def test_an_import_says_which_status_kept_a_bill_unchanged(admin_client):
    bill = make_bill(admin_client, bill_type="misc")
    sql("UPDATE municipal_bills SET payment_status = 'paid' WHERE id = %s", bill["id"])
    text = f"reference_number,bill_type,amount_due\n{bill['reference_number']},misc,5.00\n"
    assert [e["error"] for e in ok(upload(admin_client, IMPORT, text))["errors"]] == ["Bill is already paid and was not changed"]


def test_asking_to_reconcile_only_permit_fees_lists_no_bills(admin_client):
    make_bill(admin_client)
    assert ok(admin_client.get("/api/payments/reconciliation", params={"bill_type": "permit"}))["total_rows"] == 0
