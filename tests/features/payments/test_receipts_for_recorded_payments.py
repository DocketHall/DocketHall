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

"""Who gets a receipt when staff record a payment. Card payments made online send their own."""

import pytest

from app.values.civic_time import city_today
from app.values.dates import in_words
from tests.support.mail import collect, to
from tests.support.payments import make_bill, make_permit, make_registration, make_reservation, ok, sql
from tests.support.questions import agree

PAYER = "pat@example.com"


@pytest.fixture()
def sent(api_client, monkeypatch):
    return collect(monkeypatch)


def receipts(sent, address=PAYER) -> list[str]:
    return [m["body"] for m in to(sent, address) if "Payment receipt: " in m["subject"]]


def said(amount, what) -> str:
    return f"We received your payment of {amount} for {what}. It was recorded on {in_words(city_today())}."


@pytest.mark.parametrize(("kind", "name"), [("citation", "citation"), ("license", "bill")])
def test_a_payment_recorded_on_a_bill(admin_client, sent, kind, name):
    bill = make_bill(admin_client, bill_type=kind, amount_due="$65.00", payer_email=PAYER)
    sent.clear()
    ok(admin_client.post(f"/api/payments/bills/{bill['id']}/record-payment",
                         json={"payment_amount": "$20.00", "payment_method": "money_order"}))
    [body] = receipts(sent)
    assert said("$20.00 by money order", f"{name} {bill['reference_number']}") in body


def test_marking_a_bill_paid_receipts_what_was_still_owed_once(admin_client, sent):
    bill = make_bill(admin_client, amount_due="$65.00", payer_email=PAYER)
    url = f"/api/payments/bills/{bill['id']}"
    ok(admin_client.patch(url, json={"amount_paid": "$5.00"}))
    sent.clear()
    ok(agree(admin_client, "PATCH", url, json={"payment_status": "paid"}))
    [body] = receipts(sent)
    assert said("$60.00", f"citation {bill['reference_number']}") in body
    ok(admin_client.patch(url, json={"notes": "Filed"}))
    assert len(receipts(sent)) == 1


@pytest.fixture()
def permit(admin_client, applicant_client, sent):
    sql("UPDATE users SET email = %s, email_verified = TRUE WHERE role = 'applicant'", PAYER)
    made = make_permit(admin_client, applicant_client, fee="$100.00")
    sent.clear()
    return made


def entry(admin, permit, **body):
    ok(agree(admin, "POST", f"/api/permits/{permit['id']}/fees", json={"description": "Plan review", **body}), 201)
    return sql("SELECT max(id) FROM permit_fee_entries WHERE permit_id = %s", permit["id"])[0]


@pytest.mark.parametrize(("body", "amount"), [
    ({"entry_type": "payment", "amount_dollars": 40}, "$40.00"),
    ({"entry_type": "fee", "amount_dollars": 25, "status": "paid", "amount_paid_dollars": 25, "payment_method": "cash"}, "$25.00 by cash"),
    ({"entry_type": "fee", "amount_dollars": 25}, ""),
    ({"entry_type": "waiver", "amount_dollars": 25}, ""),
])
def test_money_recorded_on_a_permit(admin_client, permit, sent, body, amount):
    entry(admin_client, permit, **body)
    found = receipts(sent)
    assert len(found) == bool(amount)
    if amount:
        assert said(amount, f"permit {permit['permit_number']}") in found[0]


def test_marking_a_permit_fee_paid(admin_client, permit, sent):
    fee = entry(admin_client, permit, entry_type="fee", amount_dollars=25)
    sent.clear()
    ok(admin_client.patch(f"/api/permits/{permit['id']}/fees/{fee}",
                          json={"status": "paid", "amount_paid_dollars": 25, "payment_method": "check"}))
    [body] = receipts(sent)
    assert said("$25.00 by check", f"permit {permit['permit_number']}") in body


def test_a_rental_marked_paid_is_receipted_once(admin_client, sent):
    hall = make_reservation(fee="$80.00", email=PAYER)
    url = f"/api/calendar/reservations/{hall['id']}"
    ok(admin_client.patch(url, json={"staff_notes": "Called"}))
    assert receipts(sent) == []
    ok(agree(admin_client, "PATCH", url, json={"payment_status": "paid"}))
    assert len(receipts(sent)) == 1  # sent by the change to paid, not by saying it again
    ok(agree(admin_client, "PATCH", url, json={"payment_status": "paid"}))
    [body] = receipts(sent)
    assert said("$80.00", f"reservation {hall['number']}") in body


def test_a_registration_marked_paid_is_receipted_once(admin_client, anon_client, sent):
    reg = make_registration(admin_client, anon_client, fee="$50.00")
    sql("UPDATE program_registrations SET contact_email = %s WHERE id = %s", PAYER, reg["id"])
    url = f"/api/calendar/programs/registrations/{reg['id']}"
    ok(admin_client.patch(url, json={"staff_notes": "Called"}))
    assert receipts(sent) == []
    ok(agree(admin_client, "PATCH", url, json={"payment_status": "paid"}))
    ok(agree(admin_client, "PATCH", url, json={"payment_status": "paid"}))
    [body] = receipts(sent)
    assert said("$50.00", f"program registration {reg['number']}") in body


@pytest.mark.parametrize("status", ["waived", "unpaid"])
def test_no_money_means_no_receipt(admin_client, sent, status):
    hall = make_reservation(email=PAYER)
    ok(agree(admin_client, "PATCH", f"/api/calendar/reservations/{hall['id']}", json={"payment_status": status}))
    assert receipts(sent) == []
