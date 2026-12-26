"""The address in emailed links comes from the server's settings, never from the browser that caused the email."""

import re

import pytest

from tests.support.email_links import request_host_links
from tests.support.mailbox import working_mail
from tests.support.payments import ok, sql
from tests.support.website import staff_client

HOSTS = ["127.0.0.1:8080", "localhost", "another-name.example"]
PENDING = "/api/notifications/pending"


def address_items(client):
    return [i for i in ok(client.get(PENDING))["items"] if i["key"].startswith("mail-address-")]


@pytest.mark.parametrize("host", HOSTS)
def test_public_and_staff_mail_links_to_the_configured_address(admin_client, anon_client, monkeypatch, host):
    waiting = working_mail(monkeypatch)
    here = {"Host": host}
    ok(anon_client.post("/api/subscriptions/subscribe", json={"email": "pat@example.com", "topics": ["agendas"]}, headers=here))
    ok(anon_client.post("/api/register", json={"first_name": "Pat", "email": "new@example.com", "password": "Quiet-Harbor-2026"}, headers=here), 201)
    ok(admin_client.post("/api/users", json={"username": "new.clerk", "role": "admin_staff", "email": "clerk@example.com"}, headers=here), 201)
    bodies = [body for _, _, body in waiting()]
    assert len(bodies) == 3
    for body in bodies:
        links = re.findall(r"https?://[^/\s)]+", body)
        assert links and set(links) == {"https://city.example"}


@pytest.mark.parametrize("host", HOSTS)
def test_every_way_to_queue_mail_ignores_the_request(api_client, monkeypatch, host):
    from app import mail, subscriptions

    from tests.support.accounts import request_to

    waiting = working_mail(monkeypatch)
    monkeypatch.setattr(mail, "resolve_event_recipients", lambda *_: ["staff@example.com"])
    sql("INSERT INTO public_subscriptions (email, topic, token, is_active) VALUES ('pat@example.com', 'agendas', 'tok-1', TRUE)")
    asked = request_to(host=host, origin=f"http://{host}")
    mail.send_direct_email(["pat@example.com"], "A", "Hello", link_path="/x", request=asked)
    mail.send_notification_email("permit_submitted", "B", "Hello", link_path="/x", request=asked)
    subscriptions.notify_topic_subscribers("agendas", "C", "Hello", link_path="/x", request=asked)
    bodies = [body for _, _, body in waiting()]
    assert len(bodies) == 3 and all("https://city.example/x" in body and host not in body for body in bodies)


def test_a_link_to_this_computer_counts_only_when_it_is_configured(monkeypatch):
    text = "Open http://127.0.0.1:8080/x or http://localhost/y or https://city.example/z"
    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    assert request_host_links(text) == ["http://127.0.0.1:8080/x", "http://localhost/y"]
    monkeypatch.setenv("APP_BASE_URL", "http://localhost")
    assert request_host_links(text) == ["http://127.0.0.1:8080/x"]


def test_mail_without_an_address_is_sent_without_its_link_and_logged(api_client, monkeypatch, caplog):
    from app.mail import send_direct_email

    waiting = working_mail(monkeypatch)
    monkeypatch.setenv("APP_BASE_URL", "")
    send_direct_email(["pat@example.com"], "News", "Hello", link_path="/x")
    assert [body for _, _, body in waiting()] == ["Hello"]
    assert "without its link, because APP_BASE_URL is not set" in caplog.text


def test_a_message_with_no_link_to_make_logs_nothing(api_client, monkeypatch, caplog):
    from app.mail import send_direct_email

    working_mail(monkeypatch)
    monkeypatch.setenv("APP_BASE_URL", "")
    send_direct_email(["pat@example.com"], "News", "Hello")
    assert "APP_BASE_URL" not in caplog.text


def test_administrators_are_warned_until_the_address_is_set(admin_client, monkeypatch):
    status = "/api/notifications/mail-status"
    monkeypatch.setenv("APP_BASE_URL", "")
    [item] = address_items(admin_client)
    assert (item["severity"], item["title"]) == ("urgent", "The website address is not set")
    assert ok(admin_client.get(status))["has_site_address"] is False
    ok(admin_client.post("/api/notifications/resolve", json={"item_key": item["key"]}))
    monkeypatch.setenv("APP_BASE_URL", "http://testserver")
    assert address_items(admin_client) == []
    assert ok(admin_client.get(status))["has_site_address"] is True


def test_the_warning_comes_back_the_day_after_it_was_resolved(admin_client, monkeypatch):
    monkeypatch.setenv("APP_BASE_URL", "")
    [item] = address_items(admin_client)
    ok(admin_client.post("/api/notifications/resolve", json={"item_key": item["key"]}))
    assert address_items(admin_client) == []
    sql("UPDATE user_notification_resolutions SET item_key = 'mail-address-2026-01-01'")
    assert len(address_items(admin_client)) == 1


def test_failed_mail_is_counted_and_other_messages_are_not(admin_client):
    def failed(kind, error):
        sql("INSERT INTO core_outbox (kind, status, last_error, expires_at) VALUES (%s, 'failed', %s, now())", kind, error)

    failed("email", "The first")
    failed("email", "The latest")
    failed("webhook", "Not an email")
    sql("INSERT INTO core_outbox (kind, status, last_error, expires_at) VALUES ('email', 'pending', 'Will be tried again', now())")
    [item] = [i for i in ok(admin_client.get(PENDING))["items"] if i["key"].startswith("mail-failed-")]
    assert (item["title"], item["detail"]) == ("2 emails could not be sent", "The latest")


def test_only_administrators_are_told_about_mail(admin_client, monkeypatch):
    monkeypatch.setenv("APP_BASE_URL", "")
    sql("INSERT INTO core_outbox (kind, status, last_error, expires_at) VALUES ('email', 'failed', 'Refused', now())")

    def about_mail(client):
        return [i["key"] for i in ok(client.get(PENDING))["items"] if i["category"] == "mail"]

    assert len(about_mail(admin_client)) == 2
    assert about_mail(staff_client(admin_client, "citations.manage")) == []
