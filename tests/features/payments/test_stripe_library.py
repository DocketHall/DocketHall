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
"""What is sent to Stripe through its library, and what its answers become."""

import hashlib
import hmac
import time

import pytest
from app.payments import stripe_api
from app.refusals import OutsideFailure, Refusal

from tests.support.stripe_network import stripe_answers


@pytest.fixture()
def answering(monkeypatch):
    return lambda **how: stripe_answers(monkeypatch, **how)


def test_a_checkout_is_sent_as_stripe_expects(answering):
    network = answering(body={"id": "cs_1", "payment_intent": {"id": "pi_1"}})
    form = {"mode": "payment", "line_items[0][price_data][product_data][name]": "Permit & fee", "metadata[item_id]": "7"}
    assert stripe_api.stripe_request("POST", "/v1/checkout/sessions", "sk_test_1", form_data=form, idempotency_key="once") == {
        "id": "cs_1", "payment_intent": {"id": "pi_1"},
    }
    [(method, url, headers, sent)] = network.asked
    assert (method, url) == ("post", "https://api.stripe.com/v1/checkout/sessions")
    assert "line_items[0][price_data][product_data][name]=Permit+%26+fee" in sent
    assert "metadata[item_id]=7" in sent
    assert (headers["Authorization"], headers["Idempotency-Key"]) == ("Bearer sk_test_1", "once")
    assert "X-Stripe-Client-Telemetry" not in headers


def test_a_lost_connection_is_tried_once_more_without_charging_twice(answering):
    network = answering(fails=1, body={"id": "re_1"})
    assert stripe_api.stripe_request("POST", "/v1/refunds", "sk_test_1", form_data={"payment_intent": "pi_1"})["id"] == "re_1"
    keys = [headers["Idempotency-Key"] for _, _, headers, _ in network.asked]
    assert len(keys) == 2
    assert keys[0] == keys[1] != ""


@pytest.mark.parametrize(("how", "refusal", "words"), [
    ({"fails": 9}, OutsideFailure, "Could not reach Stripe"),
    ({"code": 500, "body": {"error": {"message": "internal"}}}, OutsideFailure, "Could not reach Stripe"),
    ({"code": 400, "body": {"error": {"message": "No such price"}}}, Refusal, "Payment provider rejected the request"),
    ({"code": 401, "body": {"error": {"message": "Invalid key"}}}, stripe_api.StripeKeyRejected, "Payment provider rejected the request"),
])
def test_a_failure_says_nothing_of_the_inside(answering, how, refusal, words):
    answering(**how)
    with pytest.raises(Refusal) as refused:
        stripe_api.stripe_request("GET", "/v1/account", "sk_test_1")
    assert type(refused.value) is refusal
    assert refused.value.detail == words


def _signed(payload: bytes, at: int) -> str:
    return hmac.new(b"whsec_1", f"{at}.".encode() + payload, hashlib.sha256).hexdigest()


def test_a_webhook_counts_only_with_a_fresh_signature_of_this_city():
    payload, now = b'{"id":"evt_1"}', int(time.time())
    good = _signed(payload, now)
    # Two signatures are sent while the secret is being changed.
    assert stripe_api.is_from_stripe(payload, f"t={now},v1=0000,v1={good}", "whsec_1")
    for header in (f"t={now},v1=0000", f"t={now - 301},v1={_signed(payload, now - 301)}", f"t={now},v0={good}", f"v1={good}", "nonsense", ""):
        assert not stripe_api.is_from_stripe(payload, header, "whsec_1"), header
    assert not stripe_api.is_from_stripe(payload + b" ", f"t={now},v1={good}", "whsec_1")
    assert not stripe_api.is_from_stripe(payload, f"t={now},v1={good}", "whsec_of_another_city")
    assert not stripe_api.is_from_stripe(payload, f"t={now},v1=é", "whsec_1")
    assert not stripe_api.is_from_stripe(b"\xff", f"t={now},v1={good}", "whsec_1")


def test_stripe_gets_twelve_seconds_to_answer(monkeypatch):
    import stripe

    given = []
    network = stripe_answers(monkeypatch)
    monkeypatch.setattr(stripe, "RequestsClient", lambda **how: given.append(how) or network)
    stripe_api.stripe_request("GET", "/v1/account", "sk_test_1")
    assert given == [{"timeout": 12}]  # a person waits for this
