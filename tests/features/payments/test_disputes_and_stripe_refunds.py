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

"""What staff learn when Stripe reports a disputed payment, or a refund that was not made in DocketHall."""

import urllib.parse

import pytest
from fastapi import HTTPException

from app import stripe_api
from tests.support.payments import clerk, deliver, event, make_bill, make_permit, ok, sql
from tests.support.questions import agree

REVERSALS = "/api/payments/reversals"
INTENT = "pi_test_1"


class Stripe:
    """What Stripe would answer about one payment."""

    def __init__(self):
        self.sessions, self.refunds, self.down = [], [], False

    def request(self, method, path, _key, **_kwargs):
        assert method == "GET"
        if self.down:
            raise HTTPException(status_code=502, detail="Could not reach Stripe")
        url = urllib.parse.urlsplit(path)
        assert urllib.parse.parse_qs(url.query)["payment_intent"] == [INTENT]
        return {"data": {"/v1/checkout/sessions": self.sessions, "/v1/refunds": self.refunds}[url.path]}


@pytest.fixture(autouse=True)
def stripe(monkeypatch):
    fake = Stripe()
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", "whsec_test", "usd"))
    monkeypatch.setattr(stripe_api, "stripe_request", fake.request)
    return fake


@pytest.fixture
def pay(anon_client, stripe):
    def send(item_type, item_id, cents=10000):
        paid = event(item_type, item_id, cents)
        ok(deliver(anon_client, paid))
        stripe.sessions = [paid["data"]["object"]]
        return stripe.sessions[0]["id"]
    return send


def dispute(**over):
    return {"type": "charge.dispute.created", "data": {"object": {
        "id": "dp_1", "payment_intent": INTENT, "amount": 10000, "currency": "usd", "reason": "product_not_received", "metadata": {}, **over}}}


REFUNDED = {"type": "charge.refunded", "data": {"object": {"id": "ch_1", "payment_intent": INTENT, "amount_refunded": 4000, "metadata": {}}}}


def refund(refund_id="re_1", cents=4000, status="succeeded", **metadata):
    return {"id": refund_id, "amount": cents, "currency": "usd", "status": status, "reason": None, "metadata": metadata}


def bill_state(bill):
    return sql("SELECT payment_status, amount_paid_cents FROM municipal_bills WHERE id = %s", bill["id"])


def listed(client):
    return [(r["kind"], r["reference_number"], r["amount"], r["reason"]) for r in ok(client.get(REVERSALS))]


def test_a_disputed_payment_is_listed_once_and_changes_nothing(admin_client, anon_client, pay):
    bill = make_bill(admin_client)
    pay("bill", bill["id"])
    for _ in range(2):
        ok(deliver(anon_client, dispute()))
    assert listed(admin_client) == [("dispute", bill["reference_number"], "$100.00", "product not received")]
    assert bill_state(bill) == ("paid", 10000)
    bell = [i["badge"] for i in ok(admin_client.get("/api/notifications/pending"))["items"]]
    assert bell.count("Payment Disputed") == 1


def test_a_permit_stays_issued_when_its_payment_is_disputed(admin_client, applicant_client, anon_client, pay):
    permit = make_permit(admin_client, applicant_client)
    pay("permit", permit["id"])
    ok(admin_client.patch(f"/api/permits/{permit['id']}", json={"status": "issued"}))
    ok(deliver(anon_client, dispute()))
    assert listed(admin_client)[0][1] == permit["permit_number"]
    assert ok(admin_client.get(f"/api/permits/{permit['id']}"))["status"] == "issued"


def test_only_refunds_made_in_stripe_are_listed_each_once(admin_client, anon_client, pay, stripe):
    bill = make_bill(admin_client)
    pay("bill", bill["id"])
    key, value = stripe_api.APP_REFUND_METADATA
    stripe.refunds = [refund("re_app", 1000, **{key: value}), refund("re_failed", 500, "failed"), refund()]
    ok(deliver(anon_client, REFUNDED))
    stripe.refunds.append(refund("re_2", 2500))
    for _ in range(2):
        ok(deliver(anon_client, REFUNDED))
    assert [(kind, amount) for kind, _, amount, _ in listed(admin_client)] == [("refund", "$40.00"), ("refund", "$25.00")]
    assert bill_state(bill) == ("paid", 10000)


def failed_refund(kind="refund.failed", status="failed", refund_id="re_1", **over):
    return {"type": kind, "data": {"object": {
        "id": refund_id, "payment_intent": INTENT, "amount": 4000, "currency": "usd", "status": status,
        "failure_reason": "expired_or_canceled_card" if status == "failed" else None, "metadata": {}, **over}}}


@pytest.mark.parametrize("kind,status,reason", [
    ("refund.failed", "failed", "expired or canceled card"),
    ("refund.updated", "canceled", "canceled"),
    ("charge.refund.updated", "failed", "expired or canceled card"),
])
def test_a_refund_that_fails_later_is_listed_once(admin_client, anon_client, pay, kind, status, reason):
    bill = make_bill(admin_client)
    pay("bill", bill["id"])
    key, value = stripe_api.APP_REFUND_METADATA
    for _ in range(2):  # a refund started here counts too
        ok(deliver(anon_client, failed_refund(kind, status, metadata={key: value})))
    assert listed(admin_client) == [("refund_failed", bill["reference_number"], "$40.00", reason)]
    assert [i["badge"] for i in ok(admin_client.get("/api/notifications/pending"))["items"]].count("Refund Failed") == 1


def test_a_listed_refund_that_then_fails_is_reopened_as_failed(admin_client, anon_client, pay, stripe):
    bill = make_bill(admin_client)
    pay("bill", bill["id"])
    stripe.refunds = [refund()]
    ok(deliver(anon_client, REFUNDED))
    [row] = ok(admin_client.get(REVERSALS))
    ok(agree(admin_client, "POST", f"{REVERSALS}/{row['id']}/resolve", json={"note": "Recorded the refund"}))
    ok(deliver(anon_client, failed_refund()))
    assert [kind for kind, *_ in listed(admin_client)] == ["refund_failed"]


def test_a_refund_update_that_is_not_a_failure_is_ignored(admin_client, anon_client, pay):
    pay("bill", make_bill(admin_client)["id"])
    ok(deliver(anon_client, failed_refund("refund.updated", "succeeded")))
    assert listed(admin_client) == []


def test_a_refund_of_a_payment_that_was_never_credited_is_noted_on_it(admin_client, anon_client, pay, stripe):
    bill = make_bill(admin_client)
    sql("UPDATE municipal_bills SET payment_status = 'waived' WHERE id = %s", bill["id"])
    pay("bill", bill["id"])
    stripe.refunds = [refund(cents=10000)]
    for _ in range(2):
        ok(deliver(anon_client, REFUNDED))
    assert listed(admin_client) == []
    [held] = ok(admin_client.get("/api/payments/unapplied"))
    assert held["reason"].count("$100.00 refunded in Stripe") == 1


def test_a_held_payment_applied_to_a_bill_counts_for_that_bill(admin_client, anon_client, pay):
    waived, owed = make_bill(admin_client), make_bill(admin_client)
    sql("UPDATE municipal_bills SET payment_status = 'waived' WHERE id = %s", waived["id"])
    pay("bill", waived["id"])
    [held] = ok(admin_client.get("/api/payments/unapplied"))
    ok(agree(admin_client, "POST", f"/api/payments/unapplied/{held['id']}/resolve",
                         json={"action": "apply_to_bill", "reference_number": owed["reference_number"]}))
    ok(deliver(anon_client, dispute()))
    assert listed(admin_client)[0][1] == owed["reference_number"]


@pytest.mark.parametrize("metadata", [
    None, {}, {"item_type": "bill", "item_id": "1", "tenant_slug": "another-city"}, {"item_type": "tshirt", "item_id": "1"},
])
def test_payments_made_elsewhere_with_the_same_stripe_account_are_ignored(admin_client, anon_client, stripe, metadata):
    if metadata is not None:
        stripe.sessions = [{"id": "cs_test_other", "metadata": metadata}]
    stripe.refunds = [refund()]
    ok(deliver(anon_client, dispute()))
    ok(deliver(anon_client, REFUNDED))
    ok(deliver(anon_client, dispute(payment_intent=None)))
    assert listed(admin_client) == []


def test_an_unsigned_report_is_refused(admin_client, anon_client, pay):
    pay("bill", make_bill(admin_client)["id"])
    assert deliver(anon_client, dispute(), secret="whsec_wrong").status_code == 400
    assert listed(admin_client) == []


def test_stripe_is_told_to_try_again_when_the_payment_cannot_be_looked_up(admin_client, anon_client, pay, stripe):
    pay("bill", make_bill(admin_client)["id"])
    stripe.down = True
    assert deliver(anon_client, dispute()).status_code == 502
    stripe.down = False
    ok(deliver(anon_client, dispute()))
    assert len(listed(admin_client)) == 1


def test_only_the_department_sees_and_settles_a_dispute(admin_client, anon_client, pay):
    pay("bill", make_bill(admin_client, bill_type="utility")["id"])
    ok(deliver(anon_client, dispute()))
    utilities, citations = clerk("utilities.manage"), clerk("citations.manage")
    [row] = ok(utilities.get(REVERSALS))
    url = f"{REVERSALS}/{row['id']}/resolve"
    assert listed(citations) == []
    assert citations.post(url, json={"note": "Done"}).status_code == 404
    assert utilities.post(url, json={"note": " "}).status_code == 422
    ok(agree(utilities, "POST", url, json={"note": "Sent our evidence"}))
    assert utilities.post(url, json={"note": "Again"}).status_code == 409
    assert listed(utilities) == []


def test_a_dispute_names_the_permit_that_was_paid_for(admin_client, applicant_client, anon_client, pay):
    first, second = (make_permit(admin_client, applicant_client) for _ in range(2))
    for permit in (first, second):
        pay("permit", permit["id"])
    ok(deliver(anon_client, dispute()))
    assert [reference for _, reference, *_ in listed(admin_client)] == [second["permit_number"]]


def test_a_refund_adds_nothing_to_a_held_payment_that_staff_have_handled(admin_client, anon_client, pay, stripe):
    bill = make_bill(admin_client)
    sql("UPDATE municipal_bills SET payment_status = 'waived' WHERE id = %s", bill["id"])
    pay("bill", bill["id"])
    [held] = ok(admin_client.get("/api/payments/unapplied"))
    ok(agree(admin_client, "POST", f"/api/payments/unapplied/{held['id']}/resolve", json={"action": "refunded"}))
    stripe.refunds = [refund(cents=10000)]
    ok(deliver(anon_client, REFUNDED))
    assert sql("SELECT reason FROM unapplied_payments WHERE id = %s", held["id"]) == (held["reason"],)


def test_a_dispute_is_listed_against_the_bill_that_was_paid_with_it(admin_client, anon_client, pay):
    earlier, disputed = make_bill(admin_client), make_bill(admin_client)
    pay("bill", earlier["id"])
    pay("bill", disputed["id"])
    ok(deliver(anon_client, dispute()))
    assert listed(admin_client)[0][1] == disputed["reference_number"]


def test_a_refund_is_listed_when_only_another_payment_is_held(admin_client, anon_client, pay, stripe):
    waived, paid = make_bill(admin_client), make_bill(admin_client)
    sql("UPDATE municipal_bills SET payment_status = 'waived' WHERE id = %s", waived["id"])
    pay("bill", waived["id"])
    pay("bill", paid["id"])
    stripe.refunds = [refund()]
    ok(deliver(anon_client, REFUNDED))
    assert [reference for _, reference, *_ in listed(admin_client)] == [paid["reference_number"]]


def test_a_refund_is_noted_on_its_own_held_payment_only(admin_client, anon_client, pay, stripe):
    for bill in (make_bill(admin_client), make_bill(admin_client)):
        sql("UPDATE municipal_bills SET payment_status = 'waived' WHERE id = %s", bill["id"])
        pay("bill", bill["id"])
    stripe.refunds = [refund(cents=10000)]
    ok(deliver(anon_client, REFUNDED))
    other, refunded = ok(admin_client.get("/api/payments/unapplied"))
    assert "refunded in Stripe" in refunded["reason"] and "refunded in Stripe" not in other["reason"]


def test_a_dispute_goes_to_the_department_of_the_bill_disputed(admin_client, anon_client, pay):
    make_bill(admin_client)  # an older citation
    pay("bill", make_bill(admin_client, bill_type="utility")["id"])
    ok(deliver(anon_client, dispute()))
    assert len(listed(clerk("utilities.manage"))) == 1
    assert listed(clerk("citations.manage")) == []


def test_the_audit_log_says_whether_it_was_a_dispute_or_a_refund(admin_client, anon_client, pay, stripe):
    pay("bill", make_bill(admin_client)["id"])
    ok(deliver(anon_client, dispute()))
    stripe.refunds = [refund()]
    ok(deliver(anon_client, REFUNDED))
    for kind, words in (("dispute", "$100.00 disputed with the card company (dp_1)"), ("refund", "$40.00 refunded in Stripe (re_1)")):
        assert sql("SELECT summary FROM core_audit_log WHERE action = %s", f"payment.{kind}_reported") == (words,)


def test_settling_one_reversal_leaves_the_others_waiting(admin_client, anon_client, pay):
    pay("bill", make_bill(admin_client)["id"])
    for dispute_id in ("dp_1", "dp_2"):
        ok(deliver(anon_client, dispute(id=dispute_id)))
    first, second = ok(admin_client.get(REVERSALS))
    ok(agree(admin_client, "POST", f"{REVERSALS}/{first['id']}/resolve", json={"note": "Done"}))
    assert [r["id"] for r in ok(admin_client.get(REVERSALS))] == [second["id"]]
    bell = [i["key"] for i in ok(admin_client.get("/api/notifications/pending"))["items"]]
    assert [key for key in bell if key.startswith("payment-reversal")] == [f"payment-reversal-{second['id']}"]
    ok(agree(admin_client, "POST", f"{REVERSALS}/{second['id']}/resolve", json={"note": "Done"}))


def test_a_non_refund_failed_event_does_not_overwrite_an_existing_reversal(admin_client, anon_client, pay):
    from app.db import pool
    from app.payments.reversals import _flag

    bill = make_bill(admin_client)
    pay("bill", bill["id"])
    session = {"id": "cs_test_keep", "metadata": {"item_type": "bill", "item_id": str(bill["id"])}}
    with pool.connection() as conn:
        _flag(conn, "refund", session, "re_keep", 4000, "usd", "original reason")
        _flag(conn, "dispute", session, "re_keep", 4000, "usd", "should not overwrite")
    assert sql("SELECT kind, reason FROM payment_reversals WHERE stripe_id = 're_keep'") == ("refund", "original reason")


def test_a_held_payment_in_another_currency_is_not_applied_to_a_bill(admin_client, anon_client):
    bill = make_bill(admin_client)
    ok(deliver(anon_client, event("bill", bill["id"], 10000, currency="cad")))
    [held] = ok(admin_client.get("/api/payments/unapplied"))
    refused = agree(admin_client, "POST", f"/api/payments/unapplied/{held['id']}/resolve",
                    json={"action": "apply_to_bill", "reference_number": bill["reference_number"]})
    assert (refused.status_code, refused.json()["detail"]) == (409, "This payment was made in CAD. Refund it in Stripe.")
    assert bill_state(bill) == ("unpaid", None)


def test_a_failed_refund_that_staff_handled_is_not_listed_again(admin_client, anon_client, pay):
    from app.db import pool
    from app.payments.reversals import _flag

    bill = make_bill(admin_client)
    session = {"id": "cs_test_failed", "metadata": {"item_type": "bill", "item_id": str(bill["id"])}}
    with pool.connection() as conn:
        _flag(conn, "refund_failed", session, "re_failed", 4000, "usd", "")
    [reversal] = ok(admin_client.get(REVERSALS))
    ok(agree(admin_client, "POST", f"{REVERSALS}/{reversal['id']}/resolve", json={"note": "Sent a check"}))
    with pool.connection() as conn:
        _flag(conn, "refund_failed", session, "re_failed", 4000, "usd", "")
    assert ok(admin_client.get(REVERSALS)) == []


def test_a_refund_that_names_a_card_payment_is_not_taken_for_it(admin_client):
    from app.db import pool
    from app.payments.transaction_queries import add_transaction, bill_paid_with

    refunded, paid = make_bill(admin_client), make_bill(admin_client)
    with pool.connection() as conn:
        for bill, kind in ((refunded, "refund"), (paid, "payment")):
            add_transaction(conn, bill["id"], kind, 100, method="stripe", payment_ref="cs_test_named", username="admin")
        assert bill_paid_with(conn, "cs_test_named") == paid["id"]
