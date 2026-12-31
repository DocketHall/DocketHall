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

"""Connecting a Stripe account."""

import io
import urllib.error

import pytest

from app.payments import stripe_api
from tests.support.payments import ok, sql, turn_off

URL = "/api/payments/admin/stripe"


@pytest.mark.parametrize("url", [
    "javascript:alert(1)", "ftp://pay.example", "https://", "https://pay.example\\@evil.example",
    "https://pay.example/%5Cevil", "https://pay.example/\n", "/pay",
])
def test_unsafe_external_payment_pages_are_refused(admin_client, url):
    assert admin_client.put(URL, json={"external_payment_url": url}).status_code == 400


def test_external_payment_page_is_shown_to_the_public(admin_client, anon_client):
    ok(admin_client.put(URL, json={"external_payment_url": "https://pay.example/city"}))
    assert ok(anon_client.get("/api/payments/config"))["external_payment_url"] == "https://pay.example/city"


def test_spaces_pasted_around_the_payment_page_are_dropped(admin_client):
    saved = ok(admin_client.put(URL, json={"external_payment_url": " https://pay.example/city "}))
    assert saved["external_payment_url"] == "https://pay.example/city"


def test_the_permit_payment_page_is_used_when_the_city_has_not_set_one(admin_client, anon_client):
    def shown():
        return ok(anon_client.get("/api/payments/config"))["external_payment_url"]

    assert shown() == ""
    settings = ok(admin_client.get("/api/permits/admin/catalog"))["settings"]
    ok(admin_client.put("/api/permits/admin/settings", json={**settings, "payment_url": "https://pay.example/permits"}))
    assert shown() == "https://pay.example/permits"
    turn_off("permits")
    assert shown() == "https://pay.example/permits"
    ok(admin_client.put(URL, json={"external_payment_url": "https://pay.example/city"}))
    assert shown() == "https://pay.example/city"


def test_changing_settings_needs_an_admin_who_recently_gave_their_password(admin_client, applicant_client, monkeypatch):
    from app.auth import sessions as auth_sessions

    change = {"external_payment_url": "https://pay.example"}
    assert applicant_client.put(URL, json=change).status_code == 403
    asked = []
    real = auth_sessions.verify_recent_reauth_for_user
    monkeypatch.setattr(auth_sessions, "verify_recent_reauth_for_user", lambda *a, **k: asked.append(1) or real(*a, **k))
    ok(admin_client.put(URL, json=change))
    assert asked


def test_demo_sites_keep_their_settings(admin_client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    assert admin_client.put(URL, json={"external_payment_url": "https://pay.example"}).status_code == 403


def test_keys_are_checked_with_stripe_stored_encrypted_and_never_shown(admin_client, monkeypatch):

    monkeypatch.setattr(stripe_api, "stripe_request", lambda *_a, **_k: {"id": "acct_1"})
    res = admin_client.put(URL, json={"secret_key": "sk_live_SECRET1", "webhook_secret": "whsec_SECRET2", "enabled": True})
    assert ok(res)["enabled"] is True
    assert "Live mode: acct_1" in res.text
    assert "SECRET1" not in res.text and "SECRET2" not in res.text
    stored = str(sql("SELECT api_key, config FROM core_integrations WHERE provider = 'stripe'"))
    assert "SECRET1" not in stored and "SECRET2" not in stored


def _stripe_answers(monkeypatch, answer):
    from app.payments import stripe_api

    def urlopen(*_a, **_k):
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(answer)

    monkeypatch.setattr(stripe_api.urllib.request, "urlopen", urlopen)


def test_stripe_error_details_stay_out_of_the_answer(admin_client, monkeypatch):
    error = urllib.error.HTTPError("https://api.stripe.com", 401, "no", {}, io.BytesIO(b'{"error":{"message":"bad sk_test_PRIVATE"}}'))
    _stripe_answers(monkeypatch, error)
    res = admin_client.put(URL, json={"secret_key": "sk_test_PRIVATE"})
    assert (res.status_code, res.json()["detail"]) == (400, "Payment provider rejected the request")


def test_an_endless_answer_from_stripe_is_cut_off(admin_client, monkeypatch):
    from app.payments import stripe_api

    class Endless(io.BytesIO):
        def read(self, size=-1):
            assert 0 <= size <= stripe_api._MAX_STRIPE_RESP_BYTES + 1, "read without a limit"
            asked.append(size)
            return b" " * size

    asked = []
    monkeypatch.setattr(stripe_api.urllib.request, "urlopen", lambda *_a, **_k: Endless())
    assert admin_client.put(URL, json={"secret_key": "sk_test_1"}).status_code == 502
    assert asked


def test_a_change_of_settings_is_in_the_audit_log(admin_client):
    ok(admin_client.put(URL, json={"external_payment_url": "https://pay.example"}))
    assert sql("SELECT count(*) FROM core_audit_log WHERE action = 'integrations.stripe_update'")[0] == 1


def test_online_payments_cannot_be_switched_on_without_a_secret_key(admin_client):
    res = admin_client.put(URL, json={"enabled": True, "webhook_secret": "whsec_1"})
    assert res.status_code == 400 and "Secret Key is required" in res.json()["detail"]
