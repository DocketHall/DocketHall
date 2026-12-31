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

"""A Stripe key that Stripe does not accept: residents are not sent to a payment that fails, and staff are told."""

import io
import urllib.error

import pytest

from app.payments import stripe_api
from tests.support.outbox import mail_settings
from tests.support.payments import WEBHOOK_SECRET, clerk, make_bill, make_permit, ok, sql, uid

SETTINGS = "/api/payments/admin/stripe"
UNAVAILABLE = "Card payment is not available right now. Please pay another way, or contact City Hall."


@pytest.fixture()
def answers(monkeypatch):
    """What Stripe answers next: a body, or an HTTP status to refuse with. Returns the settings and the calls."""
    state = {"answer": b'{"id": "acct_1"}', "calls": 0}

    def urlopen(*_a, **_k):
        state["calls"] += 1
        if isinstance(state["answer"], int):
            raise urllib.error.HTTPError("https://api.stripe.com", state["answer"], "no", {}, io.BytesIO(b"{}"))
        return io.BytesIO(state["answer"])

    monkeypatch.setattr(stripe_api.urllib.request, "urlopen", urlopen)
    mail_settings()  # another service saved first, which nothing about Stripe may read
    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    return state


def switch_on(admin):
    """Card payment on with a key that was saved without asking Stripe."""
    return ok(admin.put(SETTINGS, json={
        "secret_key": "sk_test_fake", "webhook_secret": WEBHOOK_SECRET, "enabled": True, "validate_key": False}))


def saved():
    return tuple(sql("SELECT last_status, validated_at IS NOT NULL FROM core_integrations WHERE provider = 'stripe'"))


def pay(client, bill):
    return client.post("/api/payments/checkout", json={
        "item_type": "bill", "item_id": bill["id"], "reference_number": bill["reference_number"], "verify": "Payer"})


def offered(client):
    return ok(client.get("/api/payments/config"))["enabled"]


def key_items(client):
    return [i for i in ok(client.get("/api/notifications/pending"))["items"] if i["key"].startswith("payment-stripekey-")]


def test_a_rejected_key_is_said_plainly_and_card_payment_is_withdrawn(admin_client, anon_client, answers):
    switch_on(admin_client)
    bill = make_bill(admin_client)
    assert offered(anon_client) is True
    answers["answer"] = 401
    res = pay(anon_client, bill)
    assert (res.status_code, res.json()["detail"]) == (400, UNAVAILABLE)
    assert saved() == ("Stripe rejected the secret key", False)
    assert offered(anon_client) is False
    [item] = key_items(admin_client)
    assert (item["title"], item["route"]) == ("Stripe rejected the secret key", "#integrations/payments")


def test_another_refusal_leaves_card_payment_offered(admin_client, anon_client, answers):
    switch_on(admin_client)
    bill = make_bill(admin_client)
    answers["answer"] = 403
    res = pay(anon_client, bill)
    assert (res.status_code, res.json()["detail"]) == (400, "Payment provider rejected the request")
    assert offered(anon_client) is True


def test_saving_with_the_key_left_blank_checks_the_saved_key(admin_client, anon_client, answers):
    switch_on(admin_client)
    answers["answer"] = 401
    assert ok(admin_client.put(SETTINGS, json={"enabled": True, "validate_key": True}))["validated_at"] is None
    assert saved() == ("Stripe rejected the secret key", False)
    assert offered(anon_client) is False
    answers["answer"] = 500
    ok(admin_client.put(SETTINGS, json={"enabled": True, "validate_key": True}))
    assert saved() == ("Stripe rejected the secret key", False)
    answers["answer"] = b'{"id": "acct_1"}'
    assert ok(admin_client.put(SETTINGS, json={"enabled": True, "validate_key": True}))["validated_at"]
    assert saved() == ("Validated (Test mode: acct_1)", True)
    assert offered(anon_client) is True
    assert key_items(admin_client) == []


@pytest.mark.parametrize("change", [
    {"external_payment_url": "https://pay.example"},
    {"enabled": True, "validate_key": False},
    {"enabled": False, "validate_key": True},
])
def test_stripe_is_asked_only_when_a_check_is_wanted(admin_client, answers, change):
    switch_on(admin_client)
    ok(admin_client.put(SETTINGS, json=change))
    assert answers["calls"] == 0


def test_only_administrators_are_told_of_an_unconfirmed_key(admin_client, answers):
    assert key_items(admin_client) == []
    switch_on(admin_client)
    [item] = key_items(admin_client)
    assert item["title"] == "Stripe has not confirmed the secret key"
    assert key_items(clerk("billing.manage")) == []
    ok(admin_client.post("/api/notifications/resolve", json={"item_key": item["key"]}))
    assert key_items(admin_client) == []
    ok(admin_client.put(SETTINGS, json={"enabled": False}))
    sql("DELETE FROM user_notification_resolutions")
    assert key_items(admin_client) == []


def test_my_account_and_permit_emails_stop_offering_cards(admin_client, applicant_client, answers):
    from app.db import pool
    from app.modules.permits.notices import build_payment_context

    switch_on(admin_client)
    permit = make_permit(admin_client, applicant_client)

    def told():
        with pool.connection() as conn:
            return build_payment_context(conn, permit)["stripe_enabled"]

    assert (ok(applicant_client.get("/api/my-account/summary"))["stripe_enabled"], told()) == (True, True)
    stripe_api.mark_key_rejected()
    assert (ok(applicant_client.get("/api/my-account/summary"))["stripe_enabled"], told()) == (False, False)


def test_spots_that_must_be_paid_by_card_are_not_held_on_a_rejected_key(admin_client, anon_client, answers):
    switch_on(admin_client)
    made = ok(admin_client.post("/api/calendar/spots/maps", json={"name": f"Harbor {uid()}"}), 201)["id"]
    layout = ok(admin_client.post(f"/api/calendar/spots/maps/{made}/groups", json={"rows": 1, "cols": 2}), 201)
    period = ok(admin_client.post("/api/calendar/spots/periods", json={
        "name": "Season", "sales_open_at": "2020-03-01T08:00", "starts_at": "2031-04-01T00:00",
        "ends_at": "2031-10-31T23:59", "price_cents": 4000, "map_ids": [made]}), 201)["id"]
    stripe_api.mark_key_rejected()
    res = anon_client.post("/api/calendar/spots/public/orders", json={
        "period_id": period, "spot_ids": [layout["groups"][0]["spots"][0]["id"]], "name": "Pat", "email": "pat@example.com"})
    assert (res.status_code, "Online reservations are not available" in res.json()["detail"]) == (400, True)


@pytest.mark.parametrize("answer, is_offered, then", [
    (b'{"id": "acct_1"}', True, ("Validated (Test mode: acct_1)", True)),
    (401, False, ("Stripe rejected the secret key", False)),
    (500, True, ("Saved without validation", False)),
])
def test_a_key_never_confirmed_is_checked_before_a_resident_is_offered_it(
    admin_client, anon_client, answers, answer, is_offered, then
):
    switch_on(admin_client)
    answers["answer"] = answer
    assert offered(anon_client) is is_offered
    assert saved() == then
