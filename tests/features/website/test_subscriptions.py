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

"""Signing up for email alerts: what a stranger can and cannot change, and when mail is held back."""

import threading

import pytest

from tests.support.payments import ok, sql
from tests.support.website import outgoing_mail, subscribe


@pytest.fixture()
def sent(monkeypatch):
    return outgoing_mail(monkeypatch)


def sign_up(client, email="pat@example.com", **over):
    return ok(client.post("/api/subscriptions/subscribe", json={"email": email, "topics": ["notices"], **over}))


def test_text_messages_are_never_switched_on_by_signing_up(anon_client):
    sign_up(anon_client, phone="555-0100", sms_enabled=True)
    assert sql("SELECT phone, sms_enabled FROM public_subscriptions") == ("5550100", False)


def test_signing_up_again_cannot_change_a_phone_number_or_text_messages(anon_client):
    subscribe("notices", "pat@example.com")
    sql("UPDATE public_subscriptions SET phone = '5550100', sms_enabled = TRUE")
    sign_up(anon_client, phone="555-0199", sms_enabled=False)
    assert sql("SELECT phone, sms_enabled, is_active FROM public_subscriptions") == ("5550100", True, True)


def test_one_address_gets_three_confirmation_emails_an_hour(anon_client, sent, monkeypatch):
    from app import rate_limit

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    rate_limit.rate_limiter.reset()
    try:
        assert [sign_up(anon_client)["email_sent"] for _ in range(4)] == [True, True, True, False]
        assert sign_up(anon_client, "sam@example.com")["email_sent"] is True
    finally:
        rate_limit.rate_limiter.reset()
    assert [m["to"] for m in sent] == [["pat@example.com"]] * 3 + [["sam@example.com"]]


def notify():
    from app import subscriptions
    from app.tenancy import tenant_context

    with tenant_context("default", "public"):
        subscriptions.notify_topic_subscribers("notices", "Subject", "Body")


def test_demo_sites_send_no_alerts(anon_client, sent, monkeypatch):
    subscribe("notices")
    notify()
    assert len(sent) == 1
    monkeypatch.setenv("DEMO_MODE", "true")
    notify()
    assert sign_up(anon_client)["email_sent"] is False
    assert len(sent) == 1


def test_alerts_are_dropped_while_the_mail_queue_is_full(anon_client, sent, monkeypatch):
    from app import subscriptions

    monkeypatch.setattr(subscriptions, "_SUBSCRIPTION_PENDING_SEM", threading.Semaphore(0))
    subscribe("notices")
    notify()
    assert sign_up(anon_client)["email_sent"] is False
    assert not sent


def test_a_finished_or_failed_mail_job_frees_its_place(monkeypatch):
    from app import subscriptions

    monkeypatch.setattr(subscriptions, "_SUBSCRIPTION_PENDING_SEM", threading.Semaphore(1))
    held = []
    monkeypatch.setattr(subscriptions._SUBSCRIPTION_EXECUTOR, "submit", held.append)

    def fail():
        raise RuntimeError("mail server is down")

    assert subscriptions._submit_subscription_job(fail) is True
    assert subscriptions._submit_subscription_job(fail) is False
    with pytest.raises(RuntimeError):
        held.pop()()
    assert subscriptions._submit_subscription_job(fail) is True


def test_demo_sites_keep_their_subscribers(admin_client, monkeypatch):
    subscribe("notices")
    url = f"/api/subscriptions/{sql('SELECT id FROM public_subscriptions')[0]}"
    monkeypatch.setenv("DEMO_MODE", "true")
    assert admin_client.delete(url).status_code == 403
    monkeypatch.delenv("DEMO_MODE")
    ok(admin_client.delete(url))
