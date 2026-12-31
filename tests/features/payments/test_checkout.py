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

"""Starting an online payment: who may pay for what, and what Stripe is asked to charge."""

import pytest

from app.payments import stripe_api
from tests.support.payments import make_bill, make_permit, make_registration, make_reservation, ok, sql


@pytest.fixture()
def stripe(monkeypatch):
    """Online payments switched on. Returns the forms sent to Stripe."""

    forms = []

    def request(method, path, key, form_data=None, **_):
        forms.append(form_data)
        return {"id": "cs_test_1", "url": "https://checkout.stripe.com/c/1"}

    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", "whsec_test", "usd"))
    monkeypatch.setattr(stripe_api, "stripe_request", request)
    return forms


def checkout(client, item_type, item_id, reference="", **over):
    return client.post(
        "/api/payments/checkout", json={"item_type": item_type, "item_id": item_id, "reference_number": reference, **over}
    )


def refused(res, status, words):
    assert res.status_code == status, res.text
    assert words in res.json()["detail"]


def disable(monkeypatch, *modules):
    from app.modules.reservations import online_payments as calendar_payments
    from app.payments import bill_checkout
    from app.modules.permits.fees import online_payments as permit_payments

    for module in (bill_checkout, calendar_payments, permit_payments):
        monkeypatch.setattr(module, "is_module_enabled", lambda m: m not in modules)


def test_checkout_charges_only_what_is_still_owed(admin_client, anon_client, stripe):
    bill = make_bill(admin_client)
    ok(admin_client.post(f"/api/payments/bills/{bill['id']}/record-payment", json={"payment_amount": "30.00", "payment_method": "cash"}))
    assert ok(checkout(anon_client, "bill", bill["id"], bill["reference_number"], verify="Payer"))["session_id"] == "cs_test_1"
    form = stripe[0]
    assert form["line_items[0][price_data][unit_amount]"] == "7000"
    assert form["line_items[0][price_data][currency]"] == "usd"
    assert (form["metadata[item_type]"], form["metadata[item_id]"]) == ("bill", str(bill["id"]))
    assert form["success_url"].startswith("https://city.example/")


def test_the_payer_comes_back_to_the_bill_and_nothing_private_is_in_the_address(admin_client, anon_client, stripe):
    bill = make_bill(admin_client, reference_number="CIT/1 & 2", payer_email="pat@example.com", account_number="A-77")
    ok(checkout(anon_client, "bill", bill["id"], bill["reference_number"], verify="Payer"))
    form = stripe[0]
    assert form["success_url"] == "https://city.example/?payment=success&session_id={CHECKOUT_SESSION_ID}&ref=CIT%2F1%20%26%202#pay"
    assert form["cancel_url"] == "https://city.example/?payment=cancelled&ref=CIT%2F1%20%26%202#pay"
    # The payment page would show the address on the bill to whoever is paying it.
    assert "customer_email" not in form


def test_only_the_verified_owners_email_is_filled_in_at_stripe(admin_client, applicant_client, stripe):
    me = ok(applicant_client.get("/api/me"))
    sql("UPDATE users SET email_verified = TRUE WHERE username = %s", me["username"])
    own = make_bill(admin_client, payer_email=me["email"].upper())
    other = make_bill(admin_client, payer_email="other@example.com")
    ok(checkout(applicant_client, "bill", own["id"]))
    ok(checkout(applicant_client, "bill", other["id"], other["reference_number"], verify="Payer"))
    ok(checkout(admin_client, "bill", own["id"]))
    assert [form.get("customer_email") for form in stripe] == [me["email"], None, None]


@pytest.mark.parametrize(("status", "words"), [
    ("paid", "already paid"), ("waived", "waived"), ("rolled_over", "rolled over"),
    ("certified_to_tax", "certified to county"), ("refunded", "refunded"),
])
def test_a_settled_bill_cannot_be_paid(admin_client, stripe, status, words):
    bill = make_bill(admin_client)
    sql("UPDATE municipal_bills SET payment_status = %s WHERE id = %s", status, bill["id"])
    refused(checkout(admin_client, "bill", bill["id"]), 400, words)
    assert not stripe


@pytest.mark.parametrize("make", ["bill", "reservation", "program_registration"])
def test_a_stranger_needs_the_reference_number(admin_client, anon_client, applicant_client, stripe, make):
    if make == "bill":
        item = make_bill(admin_client)
        number = item["reference_number"]
    else:
        item = make_reservation() if make == "reservation" else make_registration(admin_client, anon_client)
        number = item["number"]
    for client in (anon_client, applicant_client):  # signing in alone proves nothing
        refused(checkout(client, make, item["id"]), 404, "not found")
        refused(checkout(client, make, item["id"], "WRONG-1"), 404, "not found")
    assert not stripe
    ok(checkout(anon_client, make, item["id"], number.lower(), verify="Payer"))


def test_the_verified_owner_needs_no_reference_number(applicant_client, stripe):
    me = ok(applicant_client.get("/api/me"))
    item = make_reservation(email=me["email"])
    refused(checkout(applicant_client, "reservation", item["id"]), 404, "not found")
    sql("UPDATE users SET email_verified = TRUE WHERE username = %s RETURNING id", me["username"])
    ok(checkout(applicant_client, "reservation", item["id"]))


@pytest.mark.parametrize(("status", "payment_status", "words"), [
    ("approved", "waived", "waived"), ("approved", "paid", "already paid"), ("cancelled", "unpaid", "cancelled"),
    ("declined", "unpaid", "declined"), ("pending", "unpaid", "approved by staff"),
])
def test_a_reservation_must_be_approved_and_owed(admin_client, stripe, status, payment_status, words):
    item = make_reservation(status=status, payment_status=payment_status)
    refused(checkout(admin_client, "reservation", item["id"]), 400, words)
    assert not stripe


@pytest.mark.parametrize(("status", "payment_status", "words"), [
    ("confirmed", "waived", "waived"), ("confirmed", "paid", "already paid"), ("cancelled", "unpaid", "cancelled"),
    ("declined", "unpaid", "declined"), ("waitlisted", "unpaid", "Waitlisted"),
])
def test_a_registration_must_be_confirmed_and_owed(admin_client, anon_client, stripe, status, payment_status, words):
    item = make_registration(admin_client, anon_client, status=status, payment_status=payment_status)
    refused(checkout(admin_client, "program_registration", item["id"]), 400, words)
    assert not stripe


def test_only_the_applicant_or_permit_staff_can_pay_a_permit(admin_client, applicant_client, anon_client, stripe):
    permit = make_permit(admin_client, applicant_client)
    refused(checkout(anon_client, "permit", permit["id"]), 401, "Sign in")
    other = make_permit(admin_client, admin_client)
    refused(checkout(applicant_client, "permit", other["id"]), 403, "Access denied")
    assert not stripe
    ok(checkout(applicant_client, "permit", permit["id"]))
    ok(checkout(admin_client, "permit", permit["id"]))
    assert [f["line_items[0][price_data][unit_amount]"] for f in stripe] == ["10000", "10000"]


def test_a_partly_paid_permit_is_charged_the_rest(admin_client, applicant_client, stripe):
    permit = make_permit(admin_client, applicant_client)
    for kind, cents in (("fee", 10000), ("payment", 3000)):
        sql("INSERT INTO permit_fee_entries (permit_id, entry_type, description, amount_cents, status) "
            "VALUES (%s, %s, 'x', %s, 'unpaid')", permit["id"], kind, cents)
    ok(checkout(applicant_client, "permit", permit["id"]))
    assert stripe[0]["line_items[0][price_data][unit_amount]"] == "7000"


@pytest.mark.parametrize("status", ["expired", "closed"])
def test_a_finished_permit_can_still_be_paid(admin_client, applicant_client, stripe, status):
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE permits SET status = %s WHERE id = %s", status, permit["id"])
    ok(checkout(applicant_client, "permit", permit["id"]))
    assert stripe[0]["line_items[0][price_data][unit_amount]"] == "10000"


@pytest.mark.parametrize("status", ["cancelled", "revoked", "denied", "withdrawn"])
def test_a_revoked_permit_cannot_be_paid_online(admin_client, applicant_client, stripe, status):
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE permits SET status = %s WHERE id = %s", status, permit["id"])
    refused(checkout(applicant_client, "permit", permit["id"]), 400, status)
    assert not stripe


@pytest.mark.parametrize("payment_status", ["paid", "waived", "refunded"])
def test_a_permit_that_owes_nothing_cannot_be_paid(admin_client, applicant_client, stripe, payment_status):
    permit = make_permit(admin_client, applicant_client)
    sql("UPDATE permits SET payment_status = %s WHERE id = %s", payment_status, permit["id"])
    refused(checkout(applicant_client, "permit", permit["id"]), 400, payment_status)
    assert not stripe


def test_nothing_can_be_paid_in_a_module_that_is_off(admin_client, applicant_client, anon_client, stripe, monkeypatch):
    items = [
        ("permits", "permit", make_permit(admin_client, applicant_client)["id"]),
        ("citations", "bill", make_bill(admin_client)["id"]),
        ("utilities", "bill", make_bill(admin_client, bill_type="utility")["id"]),
        ("permits", "bill", make_bill(admin_client, bill_type="license")["id"]),
        ("reservations", "reservation", make_reservation()["id"]),
    ]
    registration = make_registration(admin_client, anon_client)["id"]
    for module, kind, item_id in items:
        disable(monkeypatch, module)
        refused(checkout(admin_client, kind, item_id), 404, "disabled")
    refused(checkout(admin_client, "program_registration", registration), 404, "disabled")
    assert not stripe


def test_demo_sites_take_no_payments(admin_client, stripe, monkeypatch):
    bill = make_bill(admin_client)
    monkeypatch.setenv("DEMO_MODE", "true")
    refused(checkout(admin_client, "bill", bill["id"]), 403, "demo")
    refused(admin_client.post("/api/payments/verify-session", json={"session_id": "cs_test_1"}), 403, "demo")
    assert not stripe


def test_the_public_can_pay_a_bill_that_is_not_the_oldest(admin_client, anon_client, stripe):
    make_bill(admin_client)
    bill = make_bill(admin_client)
    ok(checkout(anon_client, "bill", bill["id"], bill["reference_number"], verify="Payer"))


def test_a_bill_whose_type_no_module_handles_cannot_be_paid(admin_client, stripe, monkeypatch):
    from app.payments import bill_checkout

    bill = make_bill(admin_client)
    monkeypatch.setattr(bill_checkout, "find_bill_kind", lambda _bill_type: None)
    refused(checkout(admin_client, "bill", bill["id"]), 404, "disabled")
    assert not stripe


def test_an_open_bill_with_nothing_owed_is_not_sent_to_stripe(admin_client, stripe):
    bill = make_bill(admin_client)
    sql("UPDATE municipal_bills SET amount_due_cents = 0 WHERE id = %s", bill["id"])
    refused(checkout(admin_client, "bill", bill["id"]), 400, "No payable dollar amount")
    assert not stripe
