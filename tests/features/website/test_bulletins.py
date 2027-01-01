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

import pytest

from tests.support.payments import ok, sql
from tests.support.questions import agree, question
from tests.support.website import audits, outgoing_mail, staff_client, subscribe

URL = "/api/subscriptions/bulletin"
NOTICES = "News, Notices & Bids"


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
        res = agree(clerk, "POST", URL, json=bulletin(other))
        assert res.status_code == (200 if other == topic else 403), f"{other}: {res.text}"
    assert [m["to"] for m in sent if m["subject"] == "[DocketHall] Update"] == [[readers[topic]]]  # not the new clerk's own mail


def test_a_bulletin_says_how_to_stop_them(admin_client, sent, monkeypatch):
    from app.env import settings

    subscribe("notices")
    sql("UPDATE site_settings SET office_phone = '555-0100'")
    monkeypatch.setattr(settings, "app_base_url", "")
    ok(agree(admin_client, "POST", URL, json=bulletin(link_path="https://city.example/map")))
    ok(agree(admin_client, "POST", URL, json=bulletin("all")))
    monkeypatch.setattr(settings, "app_base_url", "https://city.example")
    ok(agree(admin_client, "POST", URL, json=bulletin("all")))
    ask = "You signed up for these emails. To stop getting them{}, contact City Hall (555-0100)."
    link = f"https://city.example/api/subscriptions/unsubscribe?token={sql('SELECT token FROM public_subscriptions')[0]}"
    assert [m["body"] for m in sent] == [
        f"Hello\n\nMore details: https://city.example/map\n\n---\n{ask.format(f' from {NOTICES}')}",
        f"Hello\n\n---\n{ask.format('')}",
        f"Hello\n\n---\nUnsubscribe: {link}",
    ]


@pytest.mark.parametrize(("readers", "people"), [(1, "1 person"), (2, "2 people")])
def test_a_bulletin_asks_first_and_says_how_many_people_get_it(admin_client, sent, readers, people):
    for _ in range(readers):
        subscribe("notices")
    asked = question(admin_client.post(URL, json=bulletin()))
    assert asked["title"] == f'Send the bulletin "Update" to {people}?'
    assert asked["because"] == [f"It goes to everyone signed up for {NOTICES}. A sent email cannot be recalled."]
    assert not sent


def test_administrators_may_write_to_everyone_once_each(admin_client, sent):
    for topic in ("notices", "blog"):
        subscribe(topic, "both@example.com")
    assert ok(agree(admin_client, "POST", URL, json=bulletin("all")))["recipient_count"] == 1
    assert [m["to"] for m in sent] == [["both@example.com"]]


def test_administrators_may_email_all_active_users(admin_client, sent):
    clerk = staff_client(admin_client, "notices.manage")
    sql("UPDATE users SET email = 'admin@example.com' WHERE username = 'admin'")
    assert agree(clerk, "POST", URL, json=bulletin("users")).status_code == 403
    res = ok(agree(admin_client, "POST", URL, json=bulletin("users")))
    assert res["recipient_count"] >= 1
    recipients = {m["to"][0] for m in sent if m["subject"] == "[DocketHall] Update"}
    assert "admin@example.com" in recipients
    assert any("active account with" in m["body"] for m in sent if m["to"] == ["admin@example.com"])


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
    ok(agree(admin_client, "POST", URL, json=bulletin(subject="S" * 200, body="B" * 10_000)))


def test_five_bulletins_with_their_questions_may_go_out_in_five_minutes(admin_client, sent, monkeypatch):
    from app.limits import rate_limit

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    rate_limit.rate_limiter.reset()
    subscribe("notices")
    try:
        assert [agree(admin_client, "POST", URL, json=bulletin()).status_code for _ in range(6)] == [200] * 5 + [429]
    finally:
        rate_limit.rate_limiter.reset()


def test_a_bulletin_is_audited(admin_client, sent):
    subscribe("notices")
    ok(agree(admin_client, "POST", URL, json=bulletin()))
    assert audits("subscription.") == [("admin", "subscription.bulletin_sent", "public_subscriptions", "notices")]


def test_demo_sites_send_no_bulletins(admin_client, sent, monkeypatch):
    subscribe("notices")
    monkeypatch.setenv("DEMO_MODE", "true")
    assert admin_client.post(URL, json=bulletin()).status_code == 403
    assert not sent


@pytest.mark.parametrize("topic", ["notices", "all"])
def test_nobody_who_stopped_a_topic_gets_its_bulletin(admin_client, sent, topic):
    reader, left = subscribe("notices"), subscribe("notices")
    sql("UPDATE public_subscriptions SET is_active = FALSE WHERE email = %s", left)
    assert ok(agree(admin_client, "POST", URL, json=bulletin(topic)))["recipient_count"] == 1
    assert [m["to"] for m in sent if m["subject"] == "[DocketHall] Update"] == [[reader]]
