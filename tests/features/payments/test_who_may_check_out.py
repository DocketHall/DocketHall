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
from app.modules.reservations import online_payments as calendar_payments
from app.payments import bill_checkout, bill_kinds
from app.modules.permits.fees import online_payments as permit_payments
from fastapi import HTTPException
from tests.support.payments import clerk, make_bill, make_registration, make_reservation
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
        for module in (bill_kinds, calendar_payments):
            monkeypatch.setattr(module, "is_public_card_enabled", lambda _card: shown)

    show(True)
    return show


def test_an_unpaid_submitted_permit_can_be_paid():
    permit_payments._refuse_unpayable_permit("unpaid", "submitted")


@pytest.mark.parametrize(("payment_status", "status"), [
    ("paid", "issued"), ("waived", "issued"), ("refunded", "issued"), ("unpaid", "draft"), ("unpaid", " Revoked "),
    ("unpaid", "cancelled"), ("unpaid", " Denied "), ("unpaid", "withdrawn"),
])
def test_a_settled_unsubmitted_or_ended_permit_cannot_be_paid(payment_status, status):
    assert _status(lambda: permit_payments._refuse_unpayable_permit(payment_status, status)) == 400


@pytest.mark.parametrize("status", [" Expired ", "closed"])
def test_an_ended_permit_can_still_be_paid(status):
    permit_payments._refuse_unpayable_permit("unpaid", status)


@pytest.mark.parametrize("payment_status", ["paid", "waived", "rolled_over", "certified_to_tax", "refunded"])
def test_a_settled_or_moved_bill_cannot_be_paid(payment_status):
    assert _status(lambda: bill_checkout._refuse_unpayable_bill(payment_status)) == 400


@pytest.mark.parametrize("payment_status", ["unpaid", "partial"])
def test_an_open_bill_can_be_paid(payment_status):
    bill_checkout._refuse_unpayable_bill(payment_status)


@pytest.mark.parametrize("bill_type", ["utility", "citation"])
def test_a_public_bill_accepts_its_own_number(public_cards, bill_type):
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


def test_other_bills_are_paid_by_number_while_the_pay_bills_page_is_shown(public_cards):
    bill = _bill("license", number="LIC-1", email="owner@example.com")
    bill_checkout._require_bill_payer(None, bill, " lic-1 ")
    assert _status(lambda: bill_checkout._require_bill_payer(None, bill, "LIC-2")) == 404
    public_cards(False)
    assert _status(lambda: bill_checkout._require_bill_payer(None, bill, "LIC-1")) == 404
    assert _status(lambda: bill_checkout._require_bill_payer(VERIFIED, bill, "LIC-1")) == 404
    bill_checkout._require_bill_payer({"permissions": ["licensing.manage"]}, bill, "")


def test_an_unverified_address_does_not_make_someone_the_owner(public_cards):
    public_cards(False)
    user = {**VERIFIED, "email_verified": False}
    assert _status(lambda: bill_checkout._require_bill_payer(user, _bill("utility"), "")) == 404


@pytest.fixture()
def pay(monkeypatch):
    """Start a checkout, and return its status and what the checkout page was sent."""
    from app.payments import stripe_api

    forms = []
    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", "whsec_test", "usd"))
    monkeypatch.setattr(stripe_api, "stripe_request", lambda *_a, form_data=None, **_kw: forms.append(form_data) or {
        "id": "cs_test_1", "url": "https://checkout.stripe.com/c/1"})

    def start(client, bill, **over):
        forms.clear()
        res = client.post("/api/payments/checkout", json={
            "item_type": "bill", "item_id": bill["id"], "reference_number": bill["reference_number"], **over})
        return res.status_code, str(forms) + res.text

    return start


def test_the_public_needs_a_second_detail_to_start_a_checkout(admin_client, anon_client, pay):
    bill = make_bill(admin_client, bill_type="utility", account_number="ACCT-9", service_address="12 Oak St", amount_due="$83.17")
    for proof in ({}, {"verify": "ACCT-8"}):
        status, shown = pay(anon_client, bill, **proof)
        assert status == 404 and "8317" not in shown and "83.17" not in shown
    assert pay(anon_client, bill, verify="ACCT-9")[0] == 200


def test_a_wrong_number_is_answered_and_counted_like_a_wrong_detail(admin_client, anon_client, pay):
    bills = [make_bill(admin_client, bill_type=kind) for kind in ("utility", "license")]
    wrong_detail = pay(anon_client, bills[0], verify="nobody")
    assert wrong_detail[0] == 404
    # Neither the type of a bill nor whether there is one shows without its number.
    for bill in (*bills, {"id": 999999, "reference_number": ""}):
        assert pay(anon_client, bill, reference_number="NONE", verify="Payer") == wrong_detail
        assert pay(anon_client, bill, reference_number="", verify="Payer") == wrong_detail
    for n in range(11):  # with the four above, 15 wrong tries
        assert pay(anon_client, bills[0], reference_number=f"NONE-{n}", verify="Payer") == wrong_detail
    assert pay(anon_client, bills[0], verify="Payer")[0] == 429
    assert pay(anon_client, bills[1])[0] == 429
    assert pay(anon_client, bills[0], reference_number="NONE", verify="Payer")[0] == 429


def test_the_second_detail_for_a_receipt_can_be_guessed_only_so_often(admin_client, anon_client):
    bill = make_bill(admin_client, bill_type="utility", payer_name="Jane Doe")
    url = f"/api/payments/public/bills/{bill['reference_number']}/receipt.pdf"
    tried = [anon_client.get(url, params={"verify": f"Nobody{n}"}).status_code for n in range(20)]
    assert tried[0] == 404 and tried[-1] == 429
    assert anon_client.get(url, params={"verify": "Doe"}).status_code == 429


def test_a_settled_bill_is_not_described_without_the_second_detail(admin_client, anon_client, pay):
    from tests.support.payments import sql

    bill = make_bill(admin_client)
    sql("UPDATE municipal_bills SET payment_status = 'waived' WHERE id = %s", bill["id"])
    assert pay(anon_client, bill)[0] == 404
    assert pay(anon_client, bill, verify="Payer")[0] == 400


def test_billing_staff_start_a_checkout_only_for_their_own_bills(admin_client, pay):
    citation = make_bill(admin_client, description="Noise citation")
    status, shown = pay(clerk("utilities.manage"), citation, reference_number="")
    assert status == 404 and "Noise citation" not in shown
    assert pay(clerk("citations.manage"), citation, reference_number="")[0] == 200


def _calendar(user, row, number):
    calendar_payments._require_calendar_payer(user, row, number, disabled="off", missing="gone")


def test_calendar_fees_are_paid_by_number_owner_or_calendar_staff(public_cards):
    reservation = row(
        id=1, reference_number="RES-1", facility_name="Hall", event_date="", fee_amount_cents=500, deposit_amount_cents=0,
        payment_status="unpaid", payer_email="pat@example.com", status="approved",
    )
    _calendar(None, reservation, "res-1")
    assert _status(lambda: _calendar(None, reservation, "RES-2")) == 404
    for other in ("settings.manage", "utilities.manage"):  # staff, but not of the calendar or of these payments
        assert _status(lambda staff={"permissions": [other]}: _calendar(staff, reservation, "")) == 404
    _calendar({"permissions": ["billing.manage"]}, reservation, "")
    assert _status(lambda: _calendar(None, None, "RES-1")) == 404
    public_cards(False)
    assert _status(lambda: _calendar(None, reservation, "RES-1")) == 404
    _calendar(VERIFIED, reservation, "")
    _calendar({"permissions": ["calendar.manage"]}, reservation, "")
    assert _status(lambda: _calendar({"permissions": ["calendar.manage"]}, None, "")) == 404


def _charge(kind, number, reference):
    from app.db import pool
    from app.modules.reservations.online_payments import CALENDAR_PAYMENTS

    [payable] = [p for p in CALENDAR_PAYMENTS if p.item_type == kind]
    with pool.connection() as conn:
        return payable.charge(conn, number, reference, None, "https://city.example")


def test_each_rental_is_charged_and_named_as_itself(api_client):
    from app.db import pool
    from app.payments.bill_checkout import payable_kind

    halls = [make_reservation("$80.00"), make_reservation("$25.00")]
    assert [_charge("reservation", h["id"], h["number"]).cents for h in halls] == [8000, 2500]
    with pool.connection() as conn:
        assert [payable_kind("reservation").describe(conn, h["id"]).reference for h in halls] == [h["number"] for h in halls]


def test_a_free_rental_is_not_paid_for_online(api_client):
    hall = make_reservation("$0.00")
    assert _status(lambda: _charge("reservation", hall["id"], hall["number"])) == 400


def test_each_registration_is_named_as_itself(admin_client, anon_client):
    from app.db import pool
    from app.payments.bill_checkout import payable_kind

    made = [make_registration(admin_client, anon_client) for _ in range(2)]
    with pool.connection() as conn:
        describe = payable_kind("program_registration").describe
        assert [describe(conn, r["id"]).reference for r in made] == [r["number"] for r in made]
        assert describe(conn, 999999) is None
