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

"""Bills."""

from __future__ import annotations

import unittest
import uuid
from datetime import date, timedelta

import pytest
from app.db import pool
from app.payments import bill_access
from app.payments import bills as bills_mod
from app.payments.bill_fields import BillLineItemIn
from fastapi import HTTPException
from pydantic import ValidationError

from tests.support.payments import account, days_ago, make_account, make_bill, ok, post_bill, sql
from tests.support.rows import row


def _uid() -> str:
    return uuid.uuid4().hex[:8].upper()

def _create_bill(client, **over) -> dict:
    body = {"bill_type": "citation", "payer_name": "Pat Payer", "amount_due": "$100.00", **over}
    return post_bill(client, body)


@pytest.mark.parametrize(
    ("name", "address", "proof", "accepted"),
    [
        ("Jane Doe", "412 Oak Ave, Millbrook, MN 55001", "412", True),
        ("Jane Doe", "412 Oak Ave, Millbrook, MN 55001", "55001", False),
        ("Jane Doe", "412 Oak Ave, Millbrook, MN 55001", "DOE", True),
        ("Doe, Jane", "412 Oak Ave", "doe", True),
        ("Jane Van Dyke Jr.", "412 Oak Ave", "van dyke", True),
        ("Jane Doe", "412 Oak Ave, Millbrook, MN 55001", "ave", False),
        ("Jane Doe", "412 Oak Ave, Millbrook, MN 55001", "oak", False),
        ("Jane Doe", "412 Oak Ave, Millbrook, MN 55001", "mn", False),
        ("Jane Doe", "412 Oak Ave", "jane", False),
        ("Doe, Jane", "412 Oak Ave", "jane", False),
        ("Jane Doe Jr.", "412 Oak Ave", "jr", False),
        ("Oakdale Properties LLC", "412 Oak Ave", "llc", False),
        ("Oakdale Properties LLC", "412 Oak Ave", "properties", False),
        ("Oakdale Properties LLC", "412 Oak Ave", "oakdale properties", True),
        ("Doe Jane M", "412 Oak Ave", "m", False),
        ("Jane Doe, PhD", "412 Oak Ave", "doe", True),  # what follows the comma is a title, not a first name
    ],
)
def test_account_lookup_proof(name, address, proof, accepted):
    bill = row(
        id=1, reference_number="UTIL-1", bill_type="utility", account_number="ACCT-1", payer_name=name,
        payer_email="", service_address=address, description="", amount_due_cents=8417, line_items=None, amount_paid_cents=None,
    )
    assert bill_access._matches_bill_verify(bill, proof) is accepted


def test_my_account_shows_what_is_still_owed(anon_client, admin_client):
    email = f"owner_{_uid().lower()}@example.com"
    reg = anon_client.post("/api/register", json={"first_name": "Pat", "username": f"own_{_uid().lower()}", "email": email, "password": "TestPassword123!"})
    assert reg.status_code == 201, reg.text
    with pool.connection() as conn:
        conn.execute("UPDATE users SET email_verified = TRUE WHERE email = %s", (email,))
    partial = _create_bill(admin_client, bill_type="misc", payer_email=email)
    waived = _create_bill(admin_client, bill_type="misc", payer_email=email)
    admin_client.post(f"/api/payments/bills/{partial['id']}/record-payment", json={"payment_amount": "40"})
    admin_client.patch(f"/api/payments/bills/{waived['id']}", json={"payment_status": "waived"})
    summary = anon_client.get("/api/my-account/summary").json()
    assert {b["id"]: b["balance_due"] for b in summary["bills"]} == {partial["id"]: "$60.00", waived["id"]: ""}
    assert summary["counts"]["unpaid_items"] == 1


def test_public_bill_lookup_redacts_statement_meta_pii_and_citation_contest_no_overwrite(admin_client, anon_client):
    ref = f"CIT-SEC-{uuid.uuid4().hex[:6].upper()}"
    created = admin_client.post(
        "/api/payments/bills",
        json={
            "bill_type": "citation",
            "reference_number": ref,
            "account_number": "ACC-999",
            "service_address": "100 Main St",
            "description": "Parking",
            "amount_due": "$75.00",
            "due_date": (date.today() + timedelta(days=30)).isoformat(),
        },
    )
    assert created.status_code == 201, created.text
    with pool.connection() as conn:
        conn.execute(
            """UPDATE municipal_bills
               SET statement_meta = '{"customer_name": "Jane Confidential", "mailing_address": "99 Private Way", "cycle": "2026-Q4"}'::jsonb
               WHERE reference_number = %s""",
            (ref,),
        )

    lk = anon_client.get(f"/api/payments/bills/public-lookup?q={ref}&verify=100")
    assert lk.status_code == 200, lk.text
    bills = lk.json()
    assert len(bills) == 1
    meta = bills[0]["statement_meta"]
    assert "customer_name" not in meta
    assert "mailing_address" not in meta
    assert meta.get("cycle") == "2026-Q4"

    # First contest succeeds; second contest must not overwrite dispute_notes
    c1 = anon_client.post(
        "/api/payments/public/bills/contest",
        json={"reference_number": ref, "verify": "100", "reason": "First legitimate dispute", "contact_phone": "651-555-0100"},
    )
    assert c1.status_code == 200, c1.text
    c2 = anon_client.post(
        "/api/payments/public/bills/contest",
        json={"reference_number": ref, "verify": "100", "reason": "Overwritten malicious text", "contact_phone": "651-555-0100"},
    )
    assert c2.status_code == 409


@pytest.mark.parametrize("status", ["paid", "certified_to_tax", "rolled_over"])
def test_the_money_on_a_settled_bill_cannot_be_changed(admin_client, status):
    bill = make_bill(admin_client)
    url = f"/api/payments/bills/{bill['id']}"
    sql("UPDATE municipal_bills SET payment_status = %s WHERE id = %s", status, bill["id"])
    for change in ({"amount_due": "1"}, {"amount_paid": "1"}, {"payment_status": "unpaid"}, {"line_items": []}, {"bill_type": "misc"}):
        res = admin_client.patch(url, json=change)
        assert res.status_code == 409 and status.replace("_", " ") in res.json()["detail"], change
    assert admin_client.delete(url).status_code == 409
    ok(admin_client.patch(url, json={"notes": "Called the customer"}))


@pytest.mark.parametrize(("status", "words"), [("certified_to_tax", "property taxes"), ("rolled_over", "rolled-over")])
def test_money_on_a_bill_moved_elsewhere_cannot_be_refunded(admin_client, status, words):
    bill = make_bill(admin_client)
    sql("UPDATE municipal_bills SET payment_status = %s, amount_paid_cents = 5000 WHERE id = %s", status, bill["id"])
    res = admin_client.post(f"/api/payments/bills/{bill['id']}/refund", json={"refund_amount": "10"})
    assert res.status_code == 409 and words in res.json()["detail"]


@pytest.mark.parametrize("change", [
    {"amount_due": "-5"}, {"amount_due": "0"}, {"amount_due": "$10 + $20"}, {"amount_paid": "-5"}, {"amount_paid": "lots"},
    {"due_date": "2026-02-30"}, {"dispute_status": "maybe"},
])
def test_a_bill_cannot_be_changed_to_nonsense(admin_client, change):
    bill = make_bill(admin_client)
    assert admin_client.patch(f"/api/payments/bills/{bill['id']}", json=change).status_code == 400
    assert sql("SELECT amount_due_cents, amount_paid_cents, due_date, dispute_status FROM municipal_bills WHERE id = %s", bill["id"]) == (10000, None, "", "")


def test_deleting_a_bill_leaves_the_others(admin_client):
    wrong, right = make_bill(admin_client), make_bill(admin_client)
    ok(admin_client.delete(f"/api/payments/bills/{wrong['id']}"))
    assert sql("SELECT array_agg(id) FROM municipal_bills") == ([right["id"]],)


def test_the_account_balance_follows_a_deleted_bill(admin_client):
    made = make_account(admin_client)
    bill = make_bill(admin_client, bill_type="utility", account_number=made["account_number"])
    assert account(made["id"])["previous_balance"] == 100
    ok(admin_client.delete(f"/api/payments/bills/{bill['id']}"))
    assert account(made["id"])["previous_balance"] == 0


class BillsTests(unittest.TestCase):
    def test_row_to_bill_public_uses_strict_meta_allowlist(self):
        from app.payments.bills import row_to_bill

        columns = dict.fromkeys(bills_mod._BILL_COLS.split(", "))
        fake_row = row(**{
            **columns,
            "id": 1,
            "reference_number": "UTL-2026-0001",
            "bill_type": "utility",
            "statement_meta": {
                "billing_period": "2026-Q1",
                "meter_number": "MTR-42",
                "internal_audit_note": "staff-only",
                "private_staff_flag": "hidden",
            },
        })
        pub = row_to_bill(fake_row, include_private=False)
        self.assertEqual(pub["statement_meta"].get("billing_period"), "2026-Q1")
        self.assertEqual(pub["statement_meta"].get("meter_number"), "MTR-42")
        self.assertNotIn("internal_audit_note", pub["statement_meta"])
        self.assertNotIn("private_staff_flag", pub["statement_meta"])

        priv = row_to_bill(fake_row, include_private=True)
        self.assertEqual(priv["statement_meta"].get("internal_audit_note"), "staff-only")

    def test_bill_verify_token_matching(self) -> None:
        fake_row = row(
            id=1, reference_number="UTIL-2026-1234", bill_type="utility", account_number="ACCT-1001",
            payer_name="Jane Doe", payer_email="", service_address="412 Oak St, Millbrook, MN 55001",
            description="", amount_due_cents=8417, line_items=None, amount_paid_cents=None,
        )
        self.assertTrue(bill_access._matches_bill_verify(fake_row, "412"))
        self.assertTrue(bill_access._matches_bill_verify(fake_row, "ACCT-1001"))
        self.assertTrue(bill_access._matches_bill_verify(fake_row, "$84.17"))
        # Most customers in a small city share a ZIP code, so it verifies nothing.
        self.assertFalse(bill_access._matches_bill_verify(fake_row, "55001"))
        self.assertTrue(bill_access._matches_bill_verify(fake_row, "Doe"))
        self.assertFalse(bill_access._matches_bill_verify(fake_row, "999"))

    def test_parse_fee_cents_sums_composite_deposit_fees(self):
        from app.money import parse_fee_cents

        self.assertEqual(parse_fee_cents("$50.00"), 5000)
        self.assertEqual(parse_fee_cents("$50.00 + $100.00 deposit"), 15000)
        self.assertEqual(parse_fee_cents("$0.00 + $25.00 deposit"), 2500)
        self.assertEqual(parse_fee_cents("$1,250.50 + $250.00 deposit"), 150050)
        self.assertEqual(parse_fee_cents("Free"), 0)

    def test_validate_bill_amount_rejects_negative_and_composite_and_canonicalizes(self):
        from app.payments.bills import validate_bill_amount

        self.assertEqual(validate_bill_amount("$45.5", field_name="amount_due"), "$45.50")
        self.assertEqual(validate_bill_amount("1,234.50", field_name="amount_due"), "$1234.50")
        self.assertEqual(validate_bill_amount("0.00", field_name="flat_fee", allow_zero=True), "$0.00")

        for bad in ("-50.00", "$50.00 (2 units)", "abc", "$10 + $20"):
            with self.assertRaises(HTTPException) as ctx:
                validate_bill_amount(bad, field_name="amount_due", allow_zero=True)
            self.assertEqual(ctx.exception.status_code, 400)

    def test_bill_line_items_typed_and_rejects_extra_or_bad_amounts(self):
        from app.payments.bills import BillIn, BillPatchIn

        ok = BillIn(line_items=[{"label": "Water", "amount": "$25.00"}])
        self.assertEqual(ok.line_items[0].amount, "$25.00")

        with self.assertRaises(ValidationError):
            BillIn(line_items=[{"label": "Water", "amount": "10.00", "nested": {"deep": 1}}])

        with self.assertRaises(ValidationError):
            BillPatchIn(line_items=[{"label": "Water", "amount": "-10.00"}])

    def test_parse_fee_cents_handles_dirty_trailing_text_and_strict_amounts(self):
        from app.money import parse_fee_cents

        self.assertEqual(parse_fee_cents("$50.00"), 5000)
        self.assertEqual(parse_fee_cents("1,234.56"), 123456)
        self.assertEqual(parse_fee_cents("50.00 - water"), 5000)
        self.assertEqual(parse_fee_cents("-50.00"), 0)
        self.assertEqual(parse_fee_cents(""), 0)

    def test_h2_parse_fee_cents_prose_and_precision_safety(self) -> None:
        from app.money import parse_fee_cents

        self.assertEqual(parse_fee_cents("$50.00"), 5000)
        self.assertEqual(parse_fee_cents("50.00"), 5000)
        self.assertEqual(parse_fee_cents("$50.00 + $100.00 deposit"), 15000)
        self.assertEqual(parse_fee_cents("50.00 + 25.00"), 7500)
        self.assertEqual(parse_fee_cents("$50.00 for 4 hours"), 5000)
        self.assertEqual(parse_fee_cents("$25.00 (ages 6-12)"), 2500)
        self.assertEqual(parse_fee_cents("$75.00 (Ord. 12.04)"), 7500)
        self.assertEqual(parse_fee_cents("Fee is $50."), 5000)
        self.assertEqual(parse_fee_cents("12.345"), 0)
        self.assertEqual(parse_fee_cents("$12.345"), 0)
        self.assertEqual(parse_fee_cents("-$50.00"), 0)
        self.assertEqual(parse_fee_cents("-50.00"), 0)
        self.assertEqual(parse_fee_cents("Ages 6+ (12 sessions)"), 0)


@pytest.mark.parametrize(("change", "field", "words"), [
    ({"amount_due": ""}, "amount_due", "Enter an amount above zero, such as $65.00"),
    ({"amount_due": "0"}, "amount_due", "Enter an amount above zero, such as $65.00"),
    ({"amount_due": "abc"}, "amount_due", "Enter a dollar amount, such as $65.00"),
    ({"due_date": "soon"}, "due_date", "Enter a valid date, such as 2026-12-31"),
    ({"due_date": "2026-02-30"}, "due_date", "Enter a valid date, such as 2026-12-31"),
])
def test_a_refused_bill_names_the_field_for_the_form_and_not_in_its_words(admin_client, change, field, words):
    res = admin_client.post("/api/payments/bills", json={"bill_type": "citation", "amount_due": "$5.00", **change})
    assert res.status_code == 400
    assert [(e["loc"], e["msg"]) for e in res.json()["detail"]] == [(["body", field], words)]


def test_an_edit_is_checked_against_the_bill_named(admin_client):
    older = make_bill(admin_client)
    sql("UPDATE municipal_bills SET payment_status = 'rolled_over' WHERE id = %s", older["id"])
    bill = make_bill(admin_client)
    res = admin_client.patch(f"/api/payments/bills/{bill['id']}", json={"amount_due": "50"})
    assert res.status_code == 200, res.text


def test_a_bill_that_does_not_exist_cannot_be_changed(admin_client):
    assert admin_client.patch("/api/payments/bills/999999", json={"notes": "x"}).status_code == 404


def test_a_line_of_a_bill_needs_more_than_spaces_for_its_name():
    with pytest.raises(ValidationError, match="at least 1 character"):
        BillLineItemIn(label="   ", amount="1.00")


def test_a_line_item_may_be_free_or_have_no_amount(admin_client):
    items = [{"label": "Water", "amount": "$100.00"}, {"label": "Meter note", "amount": ""}, {"label": "Fee waived", "amount": "0"}]
    res = admin_client.post("/api/payments/bills", json={
        "bill_type": "citation", "payer_name": "Pat Payer", "description": "Water", "amount_due": "$100.00", "line_items": items})
    assert res.status_code == 201, res.text
    assert [line["amount"] for line in res.json()["line_items"]] == ["$100.00", "", "$0.00"]


def test_a_due_date_without_dashes_is_refused(admin_client):
    res = admin_client.post("/api/payments/bills", json={
        "bill_type": "citation", "payer_name": "Pat Payer", "amount_due": "$100.00", "due_date": "20260701"})
    assert res.status_code == 400, res.text


def test_a_due_date_cannot_be_moved_into_the_past(admin_client):
    bill = make_bill(admin_client, due_date=days_ago(-5))
    url = f"/api/payments/bills/{bill['id']}"
    refused = admin_client.patch(url, json={"due_date": days_ago(1)})
    assert refused.status_code == 400
    assert [(e["loc"], e["msg"]) for e in refused.json()["detail"]] == [(["body", "due_date"], "The due date cannot be in the past")]
    assert ok(admin_client.patch(url, json={"due_date": days_ago(0)}))["due_date"] == days_ago(0)


def test_an_overdue_bill_can_be_changed_with_the_date_it_has(admin_client):
    bill = make_bill(admin_client)
    sql("UPDATE municipal_bills SET due_date = %s WHERE id = %s", days_ago(9), bill["id"])
    saved = ok(admin_client.patch(f"/api/payments/bills/{bill['id']}", json={"due_date": days_ago(9), "notes": "Called"}))
    assert (saved["due_date"], saved["notes"]) == (days_ago(9), "Called")


def test_amounts_over_a_thousand_have_a_comma(admin_client):
    bill = make_bill(admin_client, amount_due="1250.50")
    url = f"/api/payments/bills/{bill['id']}"
    more = admin_client.post(f"{url}/record-payment", json={"payment_amount": "2000"})
    assert "A payment of $2,000.00 is more than the $1,250.50 still owed" in more.text
    ok(admin_client.post(f"{url}/record-payment", json={"payment_amount": "1250.50"}))
    assert [t["amount"] for t in ok(admin_client.get(f"{url}/transactions"))] == ["$1,250.50"]
