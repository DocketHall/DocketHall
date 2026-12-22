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

"""Bulletins to subscribers: who may send one, what it may hold, and what happens when mail is backed up."""

import threading

import pytest

from tests.support.payments import ok
from tests.support.website import audits, outgoing_mail, staff_client, subscribe

URL = "/api/subscriptions/bulletin"


def bulletin(topic="notices", **over):
    return {"topic": topic, "subject": "Update", "body": "Hello", **over}


@pytest.fixture()
def sent(monkeypatch):
    return outgoing_mail(monkeypatch)


TOPICS = {"agendas": "agendas", "codification": "codification", "records": "records", "notices": "communications",
          "blog": "communications"}


@pytest.mark.parametrize("topic", TOPICS)
def test_staff_write_only_to_followers_of_what_they_manage(admin_client, sent, topic):
    clerk = staff_client(admin_client, f"{topic}.manage")
    readers = {t: subscribe(t) for t in TOPICS}
    for other in [*TOPICS, "all"]:
        res = clerk.post(URL, json=bulletin(other))
        assert res.status_code == (200 if other == topic else 403), f"{other}: {res.text}"
    assert [m["to"] for m in sent] == [[readers[topic]]]


def test_administrators_may_write_to_everyone_once_each(admin_client, sent):
    for topic in ("notices", "blog"):
        subscribe(topic, "both@example.com")
    assert ok(admin_client.post(URL, json=bulletin("all")))["recipient_count"] == 1
    assert [m["to"] for m in sent] == [["both@example.com"]]


@pytest.mark.parametrize(("topic", "module"), TOPICS.items())
def test_no_bulletin_for_a_module_that_is_off(admin_client, sent, monkeypatch, topic, module):
    from app import subscriptions

    subscribe(topic)
    monkeypatch.setattr(subscriptions, "is_module_enabled", lambda m: m != module)
    assert admin_client.post(URL, json=bulletin(topic)).status_code == 404
    assert not sent


def test_unknown_topics_and_oversized_text_are_refused(admin_client, sent):
    subscribe("notices")
    subscribe("weather")  # left over from a topic that no longer exists
    assert admin_client.post(URL, json=bulletin("weather")).status_code == 400
    assert admin_client.post(URL, json=bulletin(subject="S" * 201)).status_code == 422
    assert admin_client.post(URL, json=bulletin(body="B" * 10_001)).status_code == 422
    assert not sent
    ok(admin_client.post(URL, json=bulletin(subject="S" * 200, body="B" * 10_000)))


def test_bulletins_are_limited_to_five_in_five_minutes(admin_client, sent, monkeypatch):
    from app import rate_limit

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    rate_limit.rate_limiter.reset()
    subscribe("notices")
    try:
        assert [admin_client.post(URL, json=bulletin()).status_code for _ in range(6)] == [200] * 5 + [429]
    finally:
        rate_limit.rate_limiter.reset()


def test_a_bulletin_is_audited(admin_client, sent):
    subscribe("notices")
    ok(admin_client.post(URL, json=bulletin()))
    assert audits("subscription.") == [("admin", "subscription.bulletin_sent", "public_subscriptions", "notices")]


def test_a_bulletin_is_refused_while_the_mail_queue_is_full(admin_client, sent, monkeypatch):
    from app import subscriptions

    subscribe("notices")
    monkeypatch.setattr(subscriptions, "_SUBSCRIPTION_PENDING_SEM", threading.Semaphore(0))
    assert admin_client.post(URL, json=bulletin()).status_code == 503
    assert not sent
    assert not audits("subscription.")


def test_demo_sites_send_no_bulletins(admin_client, sent, monkeypatch):
    subscribe("notices")
    monkeypatch.setenv("DEMO_MODE", "true")
    assert admin_client.post(URL, json=bulletin()).status_code == 403
    assert not sent
