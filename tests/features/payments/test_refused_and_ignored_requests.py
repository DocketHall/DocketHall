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

"""Requests to look up or pay bills, and events from Stripe, that are turned away or ignored."""

import hashlib
import hmac
import json
import time

import pytest

from app.payments import stripe_api
from tests.support.payments import deliver, event, make_bill, ok, sql

LOOKUP = "/api/payments/bills/public-lookup"
STRIPE = "/api/payments/admin/stripe"


@pytest.fixture()
def stripe_on(monkeypatch):
    asked = []
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_1", "whsec_test", "usd"))
    monkeypatch.setattr(stripe_api, "stripe_request", lambda *args, **_k: asked.append(args) or {})
    return asked


def held_count():
    return sql("SELECT count(*) FROM unapplied_payments")[0]


def status_of(bill):
    return sql("SELECT payment_status FROM municipal_bills WHERE id = %s", bill["id"])[0]


def test_public_lookup_is_closed_when_no_bill_service_is_shown(admin_client, anon_client):
    sql("UPDATE site_settings SET home_hidden_cards = to_jsonb(ARRAY['utilities', 'citations']) WHERE id = 1")
    assert anon_client.get(LOOKUP, params={"q": "ABC-1"}).status_code == 404
    assert admin_client.get(LOOKUP, params={"q": "ABC-1"}).status_code == 200


def test_a_lookup_needs_three_characters_besides_spaces(anon_client):
    assert anon_client.get(LOOKUP, params={"q": " ab "}).status_code == 400
    assert ok(anon_client.get(LOOKUP, params={"q": "abc"})) == []


def test_checkout_for_an_unknown_kind_of_payment_is_refused(anon_client, stripe_on):
    res = anon_client.post("/api/payments/checkout", json={"item_type": "nonsense", "item_id": 1})
    assert res.status_code == 422
    assert stripe_on == []


@pytest.mark.parametrize(("url", "body"), [
    ("/api/payments/checkout", {"item_type": "bill", "item_id": 1}),
    ("/api/payments/verify-session", {"session_id": "cs_test_1"}),
])
def test_nothing_is_paid_online_while_stripe_is_off(anon_client, monkeypatch, url, body):
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: None)
    assert anon_client.post(url, json=body).status_code == 400


@pytest.mark.parametrize("session_id", [" ", "nonsense", "cs_test_1/../../refunds"])
def test_only_a_checkout_session_id_is_sent_to_stripe(anon_client, stripe_on, session_id):
    assert anon_client.post("/api/payments/verify-session", json={"session_id": session_id}).status_code == 400
    assert stripe_on == []


def test_only_the_v1_signature_is_accepted(admin_client, anon_client, stripe_on):
    bill = make_bill(admin_client)
    raw = json.dumps(event("bill", bill["id"], 10000)).encode()
    ts = str(int(time.time()))
    signature = hmac.new(b"whsec_test", f"{ts}.".encode() + raw, hashlib.sha256).hexdigest()
    res = anon_client.post("/api/payments/webhook", content=raw, headers={"stripe-signature": f"t={ts},v0={signature}"})
    assert res.status_code == 400
    assert status_of(bill) == "unpaid"


def test_a_site_for_one_city_takes_a_payment_under_any_city_name(admin_client, anon_client, stripe_on):
    bill = make_bill(admin_client)
    ok(deliver(anon_client, event("bill", bill["id"], 10000, tenant="an-earlier-name")))
    assert status_of(bill) == "paid"


@pytest.mark.parametrize(("item_type", "item_id"), [("nonsense", 1), ("", ""), ("bill", 0), ("bill", "")])
def test_a_checkout_the_app_did_not_start_is_ignored(anon_client, stripe_on, item_type, item_id):
    ok(deliver(anon_client, event(item_type, item_id, 500)))
    assert held_count() == 0


def test_a_payment_that_is_held_keeps_the_type_of_its_own_bill(admin_client, anon_client, stripe_on):
    make_bill(admin_client, bill_type="utility")
    fine = make_bill(admin_client)
    ok(deliver(anon_client, event("bill", fine["id"], 10000, currency="eur")))
    assert sql("SELECT bill_type FROM unapplied_payments WHERE item_id = %s", fine["id"])[0] == "citation"


def test_saved_stripe_keys_are_found_among_other_integrations(admin_client, monkeypatch):
    sql("INSERT INTO core_integrations (provider, enabled, config) VALUES ('email_routing', TRUE, '{}'::jsonb) "
        "ON CONFLICT (provider) DO UPDATE SET enabled = TRUE")
    monkeypatch.setattr(stripe_api, "stripe_request", lambda *_a, **_k: {"id": "acct_1"})
    ok(admin_client.put(STRIPE, json={"secret_key": "sk_test_1", "webhook_secret": "whsec_1", "enabled": True}))
    assert ok(admin_client.put(STRIPE, json={"enabled": True, "currency": "cad"}))["has_secret_key"] is True
