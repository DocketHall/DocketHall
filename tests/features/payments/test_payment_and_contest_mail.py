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

from app import rate_limit, stripe_api
from tests.support.mailbox import working_mail
from tests.support.payments import (
    WEBHOOK_SECRET, deliver, event, make_bill, make_permit, make_registration, make_reservation, ok, sql,
)
from tests.support.questions import agree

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
    monkeypatch.setattr("app.mail.send_direct_email", broken)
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
