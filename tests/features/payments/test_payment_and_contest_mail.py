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

"""Who is written to when a card payment arrives, a citation is contested and a contest is decided."""

import re

import pytest

from app.limits import rate_limit
from app.payments import stripe_api
from tests.support.mailbox import working_mail
from tests.support.payments import (
    WEBHOOK_SECRET, deliver, event, make_bill, make_permit, make_registration, make_reservation, ok, sql,
)
from tests.support.questions import agree, question

CONTEST = "/api/payments/public/bills/contest"


@pytest.fixture()
def mail(monkeypatch):
    return working_mail(monkeypatch)


@pytest.fixture()
def stripe_on(monkeypatch):
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", WEBHOOK_SECRET, "usd"))


def paid(client, item_type, item_id, cents, typed=None, **over):
    body = event(item_type, item_id, cents, **over)
    if typed:
        body["data"]["object"]["customer_details"] = {"email": typed}
    ok(deliver(client, body))
    return body


def receipts(mail):
    return [m for m in mail() if "Payment receipt" in m[1]]


def test_a_card_payment_is_receipted_once(admin_client, anon_client, stripe_on, mail):
    make_bill(admin_client, payer_email="someone.else@example.com")
    bill = make_bill(admin_client, payer_email="owner@example.com")
    body = paid(anon_client, "bill", bill["id"], 10000, typed="typed@example.com")
    ok(deliver(anon_client, body))
    [(to, subject, text)] = receipts(mail)
    assert (to, subject) == ("owner@example.com", f"[DocketHall] Payment receipt: bill {bill['reference_number']}")
    opening = f"We received your card payment of $100.00 USD for bill {bill['reference_number']} on "
    assert re.match(re.escape(opening) + r"\d{1,2} [A-Z][a-z]{2} \d{4}\.", text)
    assert "Keep this email as your receipt." in text


def test_without_an_address_on_the_bill_the_receipt_goes_to_the_one_given_to_stripe(admin_client, anon_client, stripe_on, mail):
    bill = make_bill(admin_client)
    paid(anon_client, "bill", bill["id"], 10000, typed="typed@example.com", currency="")
    [(to, _, text)] = receipts(mail)
    assert to == "typed@example.com" and "$100.00 USD for bill" in text


def test_permits_reservations_and_programs_are_receipted(admin_client, applicant_client, anon_client, stripe_on, mail):
    me = ok(applicant_client.get("/api/me"))
    sql("UPDATE users SET email_verified = TRUE WHERE username = %s", me["username"])
    # Others, saved first, whose receipts these must not become.
    make_permit(admin_client, admin_client, applicant_email="someone.else@example.com")
    make_reservation(email="someone.else@example.com")
    other = make_registration(admin_client, anon_client)
    permit = make_permit(admin_client, applicant_client)
    hall = make_reservation(email="renter@example.com")
    camp = make_registration(admin_client, anon_client)
    sql("UPDATE program_registrations SET contact_email = 'someone.else@example.com' WHERE id = %s", other["id"])
    sql("UPDATE program_registrations SET contact_email = 'parent@example.com' WHERE id = %s", camp["id"])
    paid(anon_client, "permit", permit["id"], 10000)
    paid(anon_client, "reservation", hall["id"], 8000)
    paid(anon_client, "program_registration", camp["id"], 5000)
    assert [(m[0], m[1]) for m in receipts(mail)] == [
        (me["email"], f"[DocketHall] Payment receipt: permit {permit['permit_number']}"),
        ("renter@example.com", f"[DocketHall] Payment receipt: facility reservation {hall['number']}"),
        ("parent@example.com", f"[DocketHall] Payment receipt: program registration {camp['number']}"),
    ]


def test_a_receipt_that_cannot_be_queued_does_not_undo_the_payment(admin_client, anon_client, stripe_on, mail, monkeypatch):
    def broken(*_a, **_k):
        raise RuntimeError("no mail")

    bill = make_bill(admin_client, payer_email="owner@example.com")
    monkeypatch.setattr("app.messages.mail.send_direct_email", broken)
    paid(anon_client, "bill", bill["id"], 10000)
    assert sql("SELECT payment_status FROM municipal_bills WHERE id = %s", bill["id"])[0] == "paid"


def test_spots_send_their_own_confirmation_instead(api_client, monkeypatch):
    from app.payments import stripe_routes
    from app.payments.bill_checkout import payable_kind

    assert payable_kind("spot_order").sends_own_receipt is True
    assert payable_kind("bill").sends_own_receipt is False

    looked_up = []

    class Spot:
        sends_own_receipt = True

        def describe(self, *a):
            looked_up.append(a)

    monkeypatch.setattr(stripe_routes, "payable_kind", lambda _type: Spot())
    stripe_routes._email_receipt("spot_order", 1, 100, "usd", "pat@example.com")
    assert looked_up == []


@pytest.mark.parametrize("item_type", ["bill", "permit", "reservation", "program_registration"])
def test_nothing_is_described_for_what_is_not_there(api_client, item_type):
    from app.db import pool
    from app.payments.bill_checkout import payable_kind

    with pool.connection() as conn:
        assert payable_kind(item_type).describe(conn, 999999) is None


def contest(client, ref, **contact):
    return client.post(CONTEST, json={"reference_number": ref, "verify": "payer", "reason": "Not my car", **contact})


def test_whoever_contests_is_told_it_arrived(admin_client, anon_client, mail):
    ref = make_bill(admin_client)["reference_number"]
    ok(contest(anon_client, ref, contact_email="pat@example.com"))
    [(to, subject, text)] = mail()
    assert (to, subject) == ("pat@example.com", f"[DocketHall] We received your contest of citation {ref}")
    assert "Not my car" not in text and f"https://city.example/pay?ref={ref}" in text


def test_a_contest_by_telephone_sends_no_email(admin_client, anon_client, mail):
    ok(contest(anon_client, make_bill(admin_client)["reference_number"], contact_phone="651-555-0100"))
    assert mail() == []


def test_one_address_is_not_flooded_with_contest_emails(admin_client, anon_client, mail, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    rate_limit.rate_limiter.reset()
    for _ in range(4):
        ok(contest(anon_client, make_bill(admin_client)["reference_number"], contact_email="pat@example.com"))
    rate_limit.rate_limiter.reset()
    assert len(mail()) == 3


def decisions(mail):
    return [m for m in mail() if "Decision on your contest" in m[1]]


@pytest.mark.parametrize(("decision", "words"), [
    ("upheld", "was upheld: it still stands"), ("dismissed", "was dismissed"), ("waived", "was waived"),
])
def test_the_decision_on_a_contest_is_emailed(admin_client, anon_client, mail, decision, words):
    bill = make_bill(admin_client, payer_email="owner@example.com")
    ref = bill["reference_number"]
    ok(contest(anon_client, ref, contact_email="pat@example.com"))
    url = f"/api/payments/bills/{bill['id']}"
    ok(admin_client.patch(url, json={"dispute_notes": "Heard on Monday"}))
    ok(admin_client.patch(url, json={"dispute_status": "contested"}))
    assert decisions(mail) == []
    ok(agree(admin_client, "PATCH", url, json={"dispute_status": decision}))
    ok(agree(admin_client, "PATCH", url, json={"dispute_status": decision}))
    [(to, subject, text)] = decisions(mail)
    assert (to, subject) == ("pat@example.com", f"[DocketHall] Decision on your contest: {ref}")
    assert f"Citation {ref} {words}." in text and "Heard on Monday" not in text


def test_the_decision_goes_to_the_payer_when_the_contest_gave_only_a_phone_number(admin_client, anon_client, mail):
    bill = make_bill(admin_client, payer_email="owner@example.com")
    ok(contest(anon_client, bill["reference_number"], contact_phone="651-555-0100"))
    ok(admin_client.patch(f"/api/payments/bills/{bill['id']}", json={"dispute_status": "upheld"}))
    assert [m[0] for m in decisions(mail)] == ["owner@example.com"]


def test_no_decision_is_announced_for_a_bill_nobody_contested(admin_client, mail):
    bill = make_bill(admin_client, payer_email="owner@example.com")
    ok(agree(admin_client, "PATCH", f"/api/payments/bills/{bill['id']}", json={"dispute_status": "dismissed"}))
    assert decisions(mail) == []


def test_a_contested_bill_that_is_not_a_citation_is_called_a_bill(admin_client, mail):
    bill = make_bill(admin_client, bill_type="utility", payer_email="owner@example.com")
    url = f"/api/payments/bills/{bill['id']}"
    ok(admin_client.patch(url, json={"dispute_status": "contested"}))
    ok(agree(admin_client, "PATCH", url, json={"dispute_status": "dismissed"}))
    assert f"Bill {bill['reference_number']} was dismissed." in decisions(mail)[0][2]


@pytest.fixture()
def part_paid(admin_client, anon_client):
    """A contested citation of $100 with $40 paid."""
    bill = make_bill(admin_client, payer_email="pat@example.com")
    url = f"/api/payments/bills/{bill['id']}"
    ok(admin_client.post(f"{url}/record-payment", json={"payment_amount": "40"}))
    assert ok(contest(anon_client, bill["reference_number"], contact_email="pat@example.com"))["dispute_status"] == "contested"
    return url


@pytest.mark.parametrize("decision", ["dismissed", "waived"])
def test_dropping_a_partly_paid_citation_says_that_the_money_is_kept_and_staff_can_refund_it(admin_client, part_paid, mail, decision):
    body = {"dispute_status": decision, "payment_status": "waived"}
    because = question(admin_client.patch(part_paid, json=body))["because"]
    assert because[:2] == [
        "$60.00 will no longer be owed.",
        "$40.00 was already paid. It stays on record and is not given back by this. To give it back, use Refund on the bill afterwards."]
    dropped = ok(agree(admin_client, "PATCH", part_paid, json=body))
    assert (dropped["payment_status"], dropped["amount_paid"], dropped["balance_due"]) == ("waived", "$40.00", "$0.00")
    assert "$40.00 was already paid. This decision does not refund it by itself. Contact City Hall about that money." in mail()[-1][2]
    refunded = ok(agree(admin_client, "POST", f"{part_paid}/refund", json={"refund_amount": "40"}))
    assert (refunded["payment_status"], refunded["amount_paid"]) == ("waived", "$0.00")


def test_upholding_a_partly_paid_citation_leaves_the_rest_owed(admin_client, part_paid, mail):
    upheld = ok(admin_client.patch(part_paid, json={"dispute_status": "upheld", "amount_due": "50"}))
    assert (upheld["payment_status"], upheld["balance_due"]) == ("partial", "$10.00")
    assert "already paid" not in mail()[-1][2]


def test_dropping_a_citation_that_nobody_paid_says_nothing_of_a_refund(admin_client, anon_client, mail):
    bill = make_bill(admin_client, payer_email="pat@example.com")
    ok(contest(anon_client, bill["reference_number"], contact_email="pat@example.com"))
    ok(agree(admin_client, "PATCH", f"/api/payments/bills/{bill['id']}", json={"dispute_status": "dismissed", "payment_status": "waived"}))
    assert "already paid" not in mail()[-1][2] and "was dismissed" in mail()[-1][2]


@pytest.fixture()
def paid_since(admin_client, part_paid):
    """The same citation, with the other $60 paid after it was contested."""
    ok(admin_client.post(f"{part_paid}/record-payment", json={"payment_amount": "60"}))
    return part_paid


@pytest.mark.parametrize("decision", ["dismissed", "waived"])
def test_a_contested_citation_paid_since_can_be_dropped_and_a_refund_does_not_bring_it_back(admin_client, paid_since, mail, decision):
    body = {"dispute_status": decision, "payment_status": "waived"}
    because = question(admin_client.patch(paid_since, json=body))["because"]
    assert because[0].startswith("$100.00 was already paid. It stays on record")
    dropped = ok(agree(admin_client, "PATCH", paid_since, json=body))
    assert (dropped["payment_status"], dropped["amount_paid"], dropped["balance_due"]) == ("waived", "$100.00", "$0.00")
    assert "$100.00 was already paid. This decision does not refund it by itself." in decisions(mail)[-1][2]
    refunded = ok(agree(admin_client, "POST", f"{paid_since}/refund", json={"refund_amount": "100"}))
    assert (refunded["payment_status"], refunded["balance_due"]) == ("waived", "$0.00")


@pytest.mark.parametrize("body", [
    {"payment_status": "waived"},
    {"dispute_status": "upheld", "payment_status": "waived"},
    {"dispute_status": "dismissed", "payment_status": "unpaid"},
    {"dispute_status": "dismissed", "payment_status": "waived", "amount_paid": "10"},
    {"dispute_status": "dismissed", "payment_status": "waived", "amount_due": "10"},
])
def test_nothing_else_about_the_money_of_a_paid_citation_changes(admin_client, paid_since, body):
    assert admin_client.patch(paid_since, json=body).status_code == 409


@pytest.mark.parametrize(("bill_type", "contested"), [("citation", False), ("misc", True)])
def test_other_paid_bills_are_not_waived_by_a_decision(admin_client, bill_type, contested):
    url = f"/api/payments/bills/{make_bill(admin_client, bill_type=bill_type)['id']}"
    if contested:
        ok(admin_client.patch(url, json={"dispute_status": "contested"}))
    ok(admin_client.post(f"{url}/record-payment", json={"payment_amount": "100"}))
    assert admin_client.patch(url, json={"dispute_status": "dismissed", "payment_status": "waived"}).status_code == 409


@pytest.mark.parametrize("decision", ["dismissed", "waived"])
def test_reopening_a_dropped_citation_clears_the_decision(admin_client, anon_client, decision):
    bill = make_bill(admin_client, due_date="2099-01-05")
    url, ref = f"/api/payments/bills/{bill['id']}", bill["reference_number"]
    ok(contest(anon_client, ref, contact_email="pat@example.com"))
    ok(agree(admin_client, "PATCH", url, json={"dispute_status": decision, "payment_status": "waived"}))
    cleared = "The decision to drop it no longer counts. It can be contested again, and late fees can be added."
    assert cleared in question(admin_client.post(f"{url}/reopen"))["because"]
    reopened = ok(agree(admin_client, "POST", f"{url}/reopen", reason="Dismissed in error"))
    assert (reopened["payment_status"], reopened["dispute_status"]) == ("unpaid", "")
    assert ok(contest(anon_client, ref, contact_email="pat@example.com"))["dispute_status"] == "contested"


def test_reopening_an_upheld_citation_keeps_the_decision(admin_client):
    url = f"/api/payments/bills/{make_bill(admin_client)['id']}"
    ok(admin_client.patch(url, json={"dispute_status": "contested"}))
    ok(admin_client.patch(url, json={"dispute_status": "upheld"}))
    ok(admin_client.post(f"{url}/record-payment", json={"payment_amount": "100"}))
    assert not any("decision" in line for line in question(admin_client.post(f"{url}/reopen"))["because"])
    assert ok(agree(admin_client, "POST", f"{url}/reopen", reason="Paid by mistake"))["dispute_status"] == "upheld"
