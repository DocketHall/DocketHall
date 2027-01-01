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

import pytest

from tests.support.outbox import deliver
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
    from app.limits import rate_limit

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
    deliver()


def test_demo_sites_send_no_alerts(anon_client, sent, monkeypatch):
    subscribe("notices")
    notify()
    assert len(sent) == 1
    monkeypatch.setenv("DEMO_MODE", "true")
    notify()
    assert sign_up(anon_client)["email_sent"] is False
    assert len(sent) == 1


def test_demo_sites_keep_their_subscribers(admin_client, monkeypatch):
    subscribe("notices")
    url = f"/api/subscriptions/{sql('SELECT id FROM public_subscriptions')[0]}"
    monkeypatch.setenv("DEMO_MODE", "true")
    assert admin_client.delete(url).status_code == 403
    monkeypatch.delenv("DEMO_MODE")
    ok(admin_client.delete(url))


def test_signing_up_needs_a_topic(anon_client):
    res = anon_client.post("/api/subscriptions/subscribe", json={"email": "pat@example.com", "topics": []})
    assert (res.status_code, res.json()["detail"][0]["loc"]) == (400, ["body", "topics"])


def test_addresses_nobody_confirmed_are_forgotten_once_their_link_has_expired(anon_client):
    for email, active, age in (("active", True, 49), ("recent", False, 47), ("linked", False, 49), ("expired", False, 49), ("never", False, 49)):
        subscribe("notices", f"{email}@example.com")
        sql("UPDATE public_subscriptions SET is_active = %s, created_at = now() - make_interval(hours => %s) WHERE email = %s",
            active, age, f"{email}@example.com")
    for email, ends in (("linked", "1 hour"), ("expired", "-1 hour")):
        sql("INSERT INTO subscription_confirm_tokens (token_hash, subscription_id, expires_at) "
            "SELECT %s, id, now() + %s::interval FROM public_subscriptions WHERE email = %s", email, ends, f"{email}@example.com")
    sign_up(anon_client, "new@example.com")
    kept = sql("SELECT array_agg(split_part(email, '@', 1) ORDER BY email) FROM public_subscriptions")[0]
    assert kept == ["active", "linked", "new", "recent"]


def test_asking_again_starts_the_time_to_confirm_again(anon_client):
    age = "SELECT now() - created_at < interval '1 hour' FROM public_subscriptions"
    sign_up(anon_client)
    sql("UPDATE public_subscriptions SET created_at = now() - interval '47 hours'")
    sign_up(anon_client)
    assert sql(age) == (True,)
    sql("UPDATE public_subscriptions SET created_at = now() - interval '47 hours', is_active = TRUE")
    sign_up(anon_client)
    assert sql(age) == (False,)


def standing(client):
    [row] = ok(client.get("/api/subscriptions"))["subscribers"]
    return row["is_active"], row["unsubscribed"]


def test_staff_can_tell_who_unsubscribed_from_who_never_confirmed(admin_client, anon_client):
    sign_up(anon_client)
    assert standing(admin_client) == (False, False)
    sql("UPDATE public_subscriptions SET is_active = TRUE")
    token = sql("SELECT token FROM public_subscriptions")[0]
    assert anon_client.post("/api/subscriptions/unsubscribe", params={"token": token}).status_code == 200
    assert standing(admin_client) == (False, True)
    sign_up(anon_client)  # anyone can type the address, so it changes nothing until its owner confirms
    assert standing(admin_client) == (False, True)


def test_an_unsubscribe_link_stops_only_its_own_subscription(anon_client):
    for topic, email in (("notices", "pat@example.com"), ("agendas", "pat@example.com"), ("notices", "lee@example.com")):
        subscribe(topic, email)
    sql("UPDATE public_subscriptions SET is_active = TRUE")
    token = sql("SELECT token FROM public_subscriptions WHERE email = 'pat@example.com' AND topic = 'notices'")[0]
    assert anon_client.post("/api/subscriptions/unsubscribe", params={"token": token}).status_code == 200
    left = "SELECT array_agg(topic || ' ' || email ORDER BY topic, email) FROM public_subscriptions WHERE is_active AND unsubscribed_at IS NULL"
    assert sql(left)[0] == ["agendas pat@example.com", "notices lee@example.com"]


def test_a_stranger_cannot_take_back_that_somebody_unsubscribed(anon_client, sent):
    subscribe("notices", "pat@example.com")
    sql("UPDATE public_subscriptions SET is_active = FALSE, unsubscribed_at = now()")
    sign_up(anon_client)
    assert sql("SELECT is_active, unsubscribed_at IS NOT NULL FROM public_subscriptions") == (False, True)
    link = next(word for word in sent[-1]["body"].split() if "/confirm?token=" in word)
    assert anon_client.post(link[link.index("/api/"):]).status_code == 200
    assert sql("SELECT is_active, unsubscribed_at IS NULL FROM public_subscriptions") == (True, True)


def test_the_addresses_of_one_list_are_not_those_of_another(api_client):
    from app.db import pool
    from app.subscriptions.queries import addresses_on_topic

    with pool.connection() as conn:
        for email, topic, active in (("a@example.com", "news", True), ("b@example.com", "news", False), ("c@example.com", "alerts", True)):
            conn.execute("INSERT INTO public_subscriptions (email, topic, token, is_active) VALUES (%s, %s, %s, %s)", (email, topic, email, active))
        assert sorted(addresses_on_topic(conn, "news")) == ["a@example.com", "b@example.com"]
