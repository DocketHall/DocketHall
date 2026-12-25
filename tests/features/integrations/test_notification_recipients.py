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

"""Who can be chosen to receive the city's notices, and which addresses are accepted."""

import pytest

from tests.support.outbox import deliver, deliver_after_requests
from tests.support.integrations import audits, staff
from tests.support.payments import ok, sql

ROUTING = "/api/integrations/notifications/permits"
TEST = "/api/integrations/email/test"
BAD = ["not-an-address", "a@example.com, nope", "a@example.com;b@example.com", "a@example.com\nBcc: b@example.com",
       ", ".join(f"p{n}@example.com" for n in range(26))]


@pytest.fixture()
def sent(api_client, monkeypatch):
    """Working mail settings. Returns the addresses of each message."""
    from app import mail_server
    from app.crypto import encrypt_secret

    messages = []
    sql("INSERT INTO core_integrations (provider, enabled, api_key, project_id) VALUES ('gmail_smtp', TRUE, %s, 'city@example.com')",
        encrypt_secret("app-password"))
    monkeypatch.setattr(mail_server, "send_smtp_mail", lambda *args, **_: messages.append(args[4]))
    deliver_after_requests(monkeypatch)
    return messages


def route(client, **rule):
    return client.put(ROUTING, json={"rules": {"permits_new": rule}})


@pytest.mark.parametrize("addresses", BAD)
def test_addresses_that_cannot_be_right_are_refused(admin_client, sent, addresses):
    ok(route(admin_client, extra_emails="clerk@example.com"))
    assert route(admin_client, extra_emails=addresses).status_code == 400
    assert ok(admin_client.get(ROUTING))["rules"]["permits_new"]["extra_emails"] == "clerk@example.com"
    assert admin_client.post(TEST, json={"to_email": addresses}).status_code == 400
    assert sent == []


def test_a_test_message_is_logged_whether_it_arrives_or_not(admin_client, sent, monkeypatch):
    ok(admin_client.post(TEST, json={"to_email": "pat@example.com, sam@example.com"}))
    assert sent == [["pat@example.com", "sam@example.com"]]

    def refuse(*_, **__):
        raise OSError("535 bad password app-password")

    monkeypatch.setattr("app.mail_server.send_smtp_mail", refuse)
    failed = admin_client.post(TEST, json={"to_email": "pat@example.com"})
    assert failed.status_code == 400 and "535" not in failed.text
    assert audits("integrations.") == [
        ("admin", "integrations.email_tested", "core_integrations", "gmail_smtp"),
        ("admin", "integrations.email_test_failed", "core_integrations", "gmail_smtp"),
    ]


def test_checking_a_google_key_is_logged(admin_client, monkeypatch):
    monkeypatch.setattr("app.integrations.google_cloud._validate_google_api_key", lambda key: (False, "Rejected"))
    assert ok(admin_client.post("/api/integrations/google-cloud/validate", json={"api_key": "k"}))["valid"] is False
    assert audits("integrations.") == [("admin", "integrations.google_cloud_validated", "core_integrations", "google_cloud")]


@pytest.mark.parametrize("role", ["applicant", "read_only"])
def test_only_staff_can_be_chosen(admin_client, sent, role):
    from app.mail import send_notification_email

    clerk, resident = staff(), staff(role=role)
    deliver()
    sent.clear()  # the mail about their own accounts
    offered = {u["id"] for u in ok(admin_client.get("/api/integrations/notification-users"))}
    assert clerk.user_id in offered and resident.user_id not in offered
    assert route(admin_client, user_ids=[resident.user_id]).status_code == 400
    ok(route(admin_client, user_ids=[clerk.user_id]))
    assert send_notification_email("permits_new", "New permit", "Text") == 1
    deliver()
    assert sent == [[clerk.email]]
    sql("UPDATE users SET role = %s WHERE id = %s", role, clerk.user_id)  # no longer on staff
    assert send_notification_email("permits_new", "New permit", "Text") == 0
    assert len(sent) == 1
