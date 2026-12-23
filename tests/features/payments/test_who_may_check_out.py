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

"""Who may start a payment, and which permits and bills can still be paid."""

import pytest
from app.city_calendar import online_payments as calendar_payments
from app.payments import bill_checkout
from app.permits import online_payments as permit_payments
from fastapi import HTTPException
from tests.support.rows import row

VERIFIED = {"id": 5, "email": "Pat@Example.com", "email_verified": True, "permissions": []}


def _status(call) -> int:
    with pytest.raises(HTTPException) as refused:
        call()
    return refused.value.status_code


def _bill(bill_type, number="CIT-1", email="pat@example.com"):
    return row(
        id=1, reference_number=number, bill_type=bill_type, account_number="", description="",
        amount_due_cents=1000, payment_status="unpaid", amount_paid_cents=None, payer_email=email,
    )


@pytest.fixture()
def public_cards(monkeypatch):
    """Sets whether residents' payment cards are shown, without a database."""

    def show(shown):
        for module in (bill_checkout, calendar_payments):
            monkeypatch.setattr(module, "is_public_card_enabled", lambda _card: shown)

    show(True)
    return show


def test_an_unpaid_submitted_permit_can_be_paid():
    permit_payments._refuse_unpayable_permit("unpaid", "submitted")


@pytest.mark.parametrize(("payment_status", "status"), [
    ("paid", "issued"), ("waived", "issued"), ("refunded", "issued"), ("unpaid", "draft"), ("unpaid", " Denied "),
    ("unpaid", "withdrawn"), ("unpaid", "expired"), ("unpaid", "cancelled"), ("unpaid", "revoked"), ("unpaid", "closed"),
])
def test_a_settled_unsubmitted_or_ended_permit_cannot_be_paid(payment_status, status):
    assert _status(lambda: permit_payments._refuse_unpayable_permit(payment_status, status)) == 400


@pytest.mark.parametrize("payment_status", ["paid", "waived", "rolled_over", "certified_to_tax", "refunded"])
def test_a_settled_or_moved_bill_cannot_be_paid(payment_status):
    assert _status(lambda: bill_checkout._refuse_unpayable_bill(payment_status)) == 400


@pytest.mark.parametrize("payment_status", ["unpaid", "partial"])
def test_an_open_bill_can_be_paid(payment_status):
    bill_checkout._refuse_unpayable_bill(payment_status)


@pytest.mark.parametrize("bill_type", ["utility", "citation"])
def test_anyone_with_the_number_may_pay_a_public_bill(public_cards, bill_type):
    bill_checkout._require_bill_payer(None, _bill(bill_type), " cit-1 ")


@pytest.mark.parametrize("number", ["", "CIT-2"])
def test_a_public_bill_needs_its_own_number(public_cards, number):
    assert _status(lambda: bill_checkout._require_bill_payer(None, _bill("citation"), number)) == 404


def test_a_hidden_payment_card_closes_public_payment_but_not_to_the_owner_or_billing_staff(public_cards):
    public_cards(False)
    bill = _bill("utility")
    assert _status(lambda: bill_checkout._require_bill_payer(None, bill, "CIT-1")) == 404
    bill_checkout._require_bill_payer(VERIFIED, bill, "")
    bill_checkout._require_bill_payer({"permissions": ["utilities.manage"]}, bill, "")


def test_other_bill_types_need_the_owner_or_billing_staff(public_cards):
    bill = _bill("license", email="owner@example.com")
    assert _status(lambda: bill_checkout._require_bill_payer(None, bill, "CIT-1")) == 401
    assert _status(lambda: bill_checkout._require_bill_payer(VERIFIED, bill, "CIT-1")) == 403


def test_an_unverified_address_does_not_make_someone_the_owner(public_cards):
    public_cards(False)
    user = {**VERIFIED, "email_verified": False}
    assert _status(lambda: bill_checkout._require_bill_payer(user, _bill("utility"), "")) == 404


def _calendar(user, row, number):
    calendar_payments._require_calendar_payer(user, row, number, disabled="off", missing="gone")


def test_calendar_fees_are_paid_by_number_owner_or_calendar_staff(public_cards):
    reservation = row(
        id=1, reference_number="RES-1", facility_name="Hall", event_date="", fee_amount="$5.00",
        payment_status="unpaid", payer_email="pat@example.com", status="approved",
    )
    _calendar(None, reservation, "res-1")
    assert _status(lambda: _calendar(None, reservation, "RES-2")) == 404
    assert _status(lambda: _calendar(None, None, "RES-1")) == 404
    public_cards(False)
    assert _status(lambda: _calendar(None, reservation, "RES-1")) == 404
    _calendar(VERIFIED, reservation, "")
    _calendar({"permissions": ["calendar.manage"]}, reservation, "")
    assert _status(lambda: _calendar({"permissions": ["calendar.manage"]}, None, "")) == 404
