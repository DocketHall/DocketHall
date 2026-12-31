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

"""Email and webhook messages are saved with the change that caused them and sent afterwards."""

from concurrent.futures import ThreadPoolExecutor
import threading

import pytest

from tests.support.integrations import audits, staff
from tests.support.outbox import deliver, mail_settings, make_due
from tests.support.payments import ok, sql
from tests.support.questions import agree
from tests.support.waiting import wait_until

URL = "/api/integrations/outbox"
TAG = "[DocketHall] "  # who a message is from, in front of its subject


@pytest.fixture()
def mail(api_client, monkeypatch):
    """Working mail settings and a mail server that can be made to fail. Returns what arrived."""
    from app.messages import mail_server

    class Server(list):
        down = False

    server = Server()

    def receive(host, port, sender, password, to, subject, body, **kwargs):
        if server.down:
            raise OSError("cannot connect to app-password")
        server.append((to, subject.removeprefix(TAG), body))

    mail_settings()
    monkeypatch.setattr(mail_server, "send_smtp_mail", receive)
    return server


def queue(subject="Hello", body="Open https://city.example.com/?reset=secret-token", **kwargs) -> int:
    from app.messages.mail import send_direct_email

    return send_direct_email(["pat@example.com"], subject, body, **kwargs)


def rows() -> int:
    return sql("SELECT count(*) FROM core_outbox")[0]


def test_a_waiting_message_survives_a_restart(mail):
    from app.setup.startup import bootstrap_tenant_schema

    queue()
    bootstrap_tenant_schema("default", "public")  # what a starting process does to the saved city
    assert rows() == 1 and mail == []
    assert deliver() == 1
    assert [subject for _, subject, _ in mail] == ["Hello"]
    assert rows() == 0


def test_the_body_is_not_readable_in_the_database(mail):
    queue()
    assert "secret-token" not in sql("SELECT payload || subject || recipient || last_error FROM core_outbox")[0]


def test_a_message_is_retried_later_after_a_failure(mail):
    mail.down = True
    queue()
    assert deliver() == 1
    assert deliver() == 0  # not again straight away
    error, waits = sql("SELECT last_error, next_attempt_at > now() FROM core_outbox")
    assert waits and error == "Could not send the email (OSError)"
    mail.down = False
    make_due()
    assert deliver() == 1
    assert len(mail) == 1 and rows() == 0


def test_a_message_that_keeps_failing_is_shown_to_staff_and_can_be_sent_again(admin_client, mail):
    mail.down = True
    queue()
    for _ in range(6):
        make_due()
        assert deliver() == 1
    make_due()
    assert deliver() == 0
    listed = ok(admin_client.get(URL))
    assert (listed["waiting"], listed["failed"]) == (0, 1)
    message, = listed["messages"]
    assert (message["status"], message["attempts"], message["can_retry"]) == ("failed", 6, True)
    assert message["recipient"] == "pat@example.com" and "secret-token" not in str(listed)

    mail.down = False
    ok(admin_client.post(f"{URL}/{message['id']}/retry"))
    assert deliver() == 1
    assert len(mail) == 1 and ok(admin_client.get(URL))["messages"] == []
    assert audits("integrations.message") == [("admin", "integrations.message_retry", "core_outbox", str(message["id"]))]
    assert admin_client.post(f"{URL}/{message['id']}/retry").status_code == 404


def test_only_administrators_see_failed_messages(mail):
    clerk = staff(role="non_admin_staff")
    assert clerk.get(URL).status_code == 403
    assert clerk.post(f"{URL}/1/retry").status_code == 403


def test_the_body_of_an_expired_message_is_cleared(admin_client, mail):
    queue()
    sql("UPDATE core_outbox SET expires_at = now()")
    assert deliver() == 0 and mail == []
    assert sql("SELECT payload, status FROM core_outbox") == ("", "failed")
    message, = ok(admin_client.get(URL))["messages"]
    assert message["can_retry"] is False


def test_no_more_messages_are_taken_than_asked_for(mail):
    from app.messages import outbox
    from app.tenancy import tenant_context

    for subject in ("one", "two", "three"):
        queue(subject)
    with tenant_context("default", "public"):
        assert outbox.dispatch_due(2) == 2
    assert (len(mail), rows()) == (2, 1)


def test_the_reason_is_kept_when_email_was_turned_off_while_a_message_waited(mail):
    queue()
    sql("UPDATE core_integrations SET enabled = FALSE WHERE provider = 'gmail_smtp'")
    assert deliver() == 1
    assert sql("SELECT last_error FROM core_outbox")[0] == "Outgoing email is turned off or incomplete"
    assert mail == []


def test_a_waiting_alert_is_not_sent_to_someone_who_has_unsubscribed(mail):
    from app import subscriptions

    sql("INSERT INTO public_subscriptions (email, topic, token) VALUES "
        "('pat@example.com', 'agendas', 't'), ('sam@example.com', 'agendas', 's')")
    subscriptions.notify_topic_subscribers("agendas", "Meeting", "Tonight")
    assert rows() == 2
    sql("UPDATE public_subscriptions SET is_active = FALSE WHERE email = 'pat@example.com'")
    assert deliver() == 2
    (to, _, _), = mail
    assert "sam@example.com" in to and rows() == 0


def test_a_text_message_is_dropped_when_there_is_no_longer_a_service_to_take_it(api_client, monkeypatch):
    from app.messages import outbox
    from app.db import pool

    monkeypatch.delenv("SMS_WEBHOOK_URL", raising=False)
    with pool.connection() as conn:
        outbox.enqueue(conn, "sms", {"to": "555-0100", "body": "Tonight"}, label="sms", recipient="555-0100")
    assert deliver() == 1
    assert rows() == 0


def test_a_message_that_is_still_waiting_cannot_be_sent_again(admin_client, mail):
    mail.down = True
    queue()
    assert deliver() == 1
    message, = ok(admin_client.get(URL))["messages"]
    assert admin_client.post(f"{URL}/{message['id']}/retry").status_code == 404
    assert sql("SELECT status, attempts FROM core_outbox") == ("pending", 1)


def test_a_failed_message_that_has_expired_cannot_be_sent_again(admin_client, mail):
    queue()
    # Expired, and the dispatcher has not yet cleared its body.
    message = sql("UPDATE core_outbox SET status = 'failed', expires_at = now() RETURNING id")[0]
    assert admin_client.post(f"{URL}/{message}/retry").status_code == 404


def test_two_dispatchers_send_each_message_once(mail, monkeypatch):
    from app.messages import mail_server

    queue("one")
    queue("two")
    first_is_sending, release = threading.Event(), threading.Event()
    sent = []

    def slow(*args, **_):
        sent.append(args[5].removeprefix(TAG))
        if len(sent) == 1:
            first_is_sending.set()
            assert release.wait(10)

    monkeypatch.setattr(mail_server, "send_smtp_mail", slow)
    with ThreadPoolExecutor(max_workers=2) as dispatchers:
        first = dispatchers.submit(deliver)
        try:
            assert first_is_sending.wait(10)
            second = dispatchers.submit(deliver).result(10)  # runs while the first still holds its message
        finally:
            release.set()
        assert first.result(10) + second == 2
    assert sorted(sent) == ["one", "two"]


def test_a_message_is_dropped_with_its_transaction(mail):
    from app.db import pool

    with pytest.raises(RuntimeError), pool.connection() as conn, conn.transaction():
        assert queue(conn=conn) == 1
        raise RuntimeError("the change failed")
    assert rows() == 0


def test_a_change_is_not_kept_when_its_message_cannot_be_saved(admin_client, mail, monkeypatch):
    from app.messages import outbox

    def broken(*_, **__):
        raise RuntimeError("cannot save the message")

    ok(admin_client.put("/api/integrations/notifications/notices",
                        json={"rules": {"notices_published": {"extra_emails": "clerk@example.com"}}}))
    monkeypatch.setattr(outbox, "enqueue", broken)
    with pytest.raises(RuntimeError):
        agree(admin_client, "POST", "/api/notices", json={"title": "Road closed", "category": "news", "is_published": True})
    assert sql("SELECT count(*) FROM city_notices WHERE title = 'Road closed'")[0] == 0


def test_no_message_is_lost_when_many_are_waiting(mail):
    for n in range(100):
        assert queue(f"message {n}") == 1
    assert rows() == 100
    assert deliver() == 100
    assert len(mail) == 100


def test_a_demo_site_saves_and_sends_nothing(mail, monkeypatch):
    queue()
    monkeypatch.setenv("DEMO_MODE", "true")
    queue()
    assert rows() == 1  # the second was not saved
    assert deliver() == 0
    assert rows() == 0 and mail == []


def test_nothing_is_sent_for_a_module_that_was_switched_off(mail):
    from app.messages import webhooks

    sql("INSERT INTO outbound_webhooks (name, target_url, events) VALUES ('Hook', 'https://hooks.example.com/a', '[\"*\"]'::jsonb)")
    webhooks.dispatch_webhook_event("agenda.finalized", {"agenda_id": 1})
    assert rows() == 1
    sql("UPDATE core_modules SET enabled = FALSE WHERE module_id = 'agendas'")
    deliver()
    assert rows() == 0 and sql("SELECT count(*) FROM outbound_webhook_deliveries")[0] == 0


def test_a_webhook_is_retried_until_it_is_accepted(api_client, monkeypatch):
    from app.messages import webhook_delivery, webhooks

    answers = [False, True]
    monkeypatch.setattr(webhook_delivery, "send_delivery",
                        lambda *_: {"success": answers.pop(0), "error_message": "HTTP 500", "status_code": 500})
    sql("INSERT INTO outbound_webhooks (name, target_url, events) VALUES ('Hook', 'https://hooks.example.com/a', '[\"*\"]'::jsonb)")
    webhooks.dispatch_webhook_event("permit.created", {"id": 1})
    deliver()
    assert sql("SELECT last_error, attempts FROM core_outbox") == ("HTTP 500", 1)
    make_due()
    deliver()
    assert rows() == 0 and answers == []


def test_the_background_dispatcher_sends_what_is_saved(mail):
    from app.messages import outbox

    queue()
    outbox.start_dispatcher()
    try:
        wait_until(lambda: mail, timeout=20, required=False)
    finally:
        outbox.stop_dispatcher()
    assert len(mail) == 1


def test_a_message_that_expires_while_another_is_sent_is_not_sent(mail, monkeypatch):
    from app.messages import mail_server

    sent = []

    def send(*args, **_):
        sent.append(args[5].removeprefix(TAG))
        sql("UPDATE core_outbox SET expires_at = now() WHERE subject = %s", TAG + "two")

    monkeypatch.setattr(mail_server, "send_smtp_mail", send)
    queue("one")
    queue("two")
    assert deliver() == 1
    assert sent == ["one"]


def test_a_message_that_cannot_be_read_says_so(mail):
    queue()
    sql("UPDATE core_outbox SET payload = 'enc:v1:unreadable'")
    assert deliver() == 1
    assert sql("SELECT last_error FROM core_outbox")[0] == "The saved message cannot be decrypted"


def test_sending_one_message_leaves_the_others_alone(mail, monkeypatch):
    from app.messages import mail_server

    failures = {"one": OSError, "two": TimeoutError}

    def send(*args, **_):
        if error := failures.get(args[5].removeprefix(TAG)):
            raise error("no")

    monkeypatch.setattr(mail_server, "send_smtp_mail", send)
    for subject in ("one", "two", "three"):
        queue(subject)
    assert deliver() == 3
    assert sql("SELECT array_agg(subject || ': ' || last_error ORDER BY id) FROM core_outbox")[0] == [
        f"{TAG}one: Could not send the email (OSError)", f"{TAG}two: Could not send the email (TimeoutError)"]


@pytest.mark.parametrize("fails", [False, True])
def test_a_dispatcher_does_not_touch_a_message_another_has_taken_over(mail, monkeypatch, fails):
    from app.messages import mail_server

    def send(*_args, **_):
        sql("UPDATE core_outbox SET attempts = attempts + 1")  # as the other dispatcher's claim does
        if fails:
            raise OSError("no")

    monkeypatch.setattr(mail_server, "send_smtp_mail", send)
    queue()
    assert deliver() == 1
    assert sql("SELECT status, attempts, last_error FROM core_outbox") == ("pending", 2, "")


def test_a_webhook_that_was_switched_off_while_a_message_waited_gets_nothing(api_client, monkeypatch):
    from app.messages import webhook_delivery, webhooks

    calls = []
    monkeypatch.setattr(webhook_delivery, "send_delivery", lambda *a: calls.append(a) or {"success": True})
    sql("INSERT INTO outbound_webhooks (name, target_url, events) VALUES ('Hook', 'https://hooks.example.com/a', '[\"*\"]'::jsonb)")
    webhooks.dispatch_webhook_event("permit.created", {"id": 1})
    sql("UPDATE outbound_webhooks SET enabled = FALSE")
    assert deliver() == 1
    assert (calls, rows()) == ([], 0)


def test_staff_see_and_retry_one_problem_at_a_time(admin_client, mail):
    for subject in ("gave up", "gave up too", "will retry", "not tried yet"):
        queue(subject)
    sql("UPDATE core_outbox SET status = 'failed', last_error = 'no' WHERE subject LIKE %s", TAG + "gave up%")
    sql("UPDATE core_outbox SET last_error = 'no' WHERE subject = %s", TAG + "will retry")
    listed = ok(admin_client.get(URL))
    assert (listed["waiting"], listed["failed"]) == (2, 2)
    assert [(m["subject"].removeprefix(TAG), m["next_attempt_at"] is not None) for m in listed["messages"]] == [
        ("will retry", True), ("gave up too", False), ("gave up", False)]

    page = admin_client.get(URL, params={"limit": 2})
    assert (len(ok(page)["messages"]), page.headers["X-Has-More"]) == (2, "true")

    ok(admin_client.post(f"{URL}/{listed['messages'][2]['id']}/retry"))
    assert sql("SELECT status FROM core_outbox WHERE subject = %s", TAG + "gave up too")[0] == "failed"


def test_signed_rewrites_subject_when_present_and_handles_missing_subject():
    from app.messages.outbox import _signed

    with_subject = _signed({"subject": "Notice", "body": "Details"}, "Oakridge")
    assert with_subject == {"subject": "[Oakridge] Notice", "body": "Details\n\nOakridge"}

    without_subject = _signed({"body": "Details"}, "Oakridge")
    assert without_subject == {"body": "Details\n\nOakridge"}


def test_staff_are_told_only_of_email_that_was_given_up_on(admin_client, mail):
    from app.messages import outbox_queries
    from app.db import pool

    def told():
        with pool.connection() as conn:
            failed = outbox_queries.failed_emails(conn)
        return failed and failed["count"]

    queue()
    queue()
    assert told() is None
    sql("UPDATE core_outbox SET status = 'failed' WHERE id = (SELECT min(id) FROM core_outbox)")
    assert told() == 1
