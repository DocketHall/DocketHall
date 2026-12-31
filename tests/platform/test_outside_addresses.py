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


"""The app calls addresses other people chose. None of those calls may reach the city's own network."""

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from tests.support.outbox import deliver
from tests.support.payments import sql
from tests.support.platform import nothing_leaves_this_computer, outside_calls_blocked  # noqa: F401


@pytest.fixture()
def inside():
    """A service on the city's own network. `inside.asked` holds the paths anyone called."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.server.asked.append(self.path)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"id": "1"}')

        do_POST = do_PUT = do_HEAD = do_GET

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.asked, server.url = [], f"http://127.0.0.1:{server.server_port}/hook"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def _error_alert(url, admin, monkeypatch):
    from app.monitoring import observability

    monkeypatch.setenv("ERROR_ALERT_WEBHOOK_URL", url)
    monkeypatch.setattr(observability, "_LAST_ALERT_AT", {})
    monkeypatch.setattr(observability._ALERT_EXECUTOR, "submit", lambda job: job())
    observability.send_error_alert("RuntimeError", "/api/x")


def _text_messages(url, admin, monkeypatch):
    from app import subscriptions

    monkeypatch.setenv("SMS_WEBHOOK_URL", url)
    sql("INSERT INTO public_subscriptions (email, phone, sms_enabled, topic, token) VALUES ('pat@example.com', '555-0100', TRUE, 'agendas', 't')")
    subscriptions.notify_topic_subscribers("agendas", "Meeting", "Tonight")
    deliver()


def _webhook(url, admin, monkeypatch):
    from app.messages import webhook_delivery

    monkeypatch.setattr(webhook_delivery, "is_allowed_scheme", lambda _: True)
    hook = sql("INSERT INTO outbound_webhooks (name, target_url) VALUES ('Hook', %s) RETURNING id", url)[0]
    webhook_delivery.send_delivery(hook, url, "", "test", {})


def _mail_vendor(url, admin, monkeypatch):
    from app.modules.utilities.mailing import _send_letter_to_print_mail_api

    try:
        _send_letter_to_print_mail_api("custom_webhook", "key", {"api_url": url}, {}, b"%PDF-", "Bill", "UTIL-1")
    except ValueError as refused:
        assert "not allowed" in str(refused)


def _city_code_page(url, admin, monkeypatch):
    admin.post("/api/codification/discover-urls", json={"page_url": url})


def _city_code_pdf(url, admin, monkeypatch):
    admin.post("/api/codification/import-urls", json={"items": [{"url": url}]})


CALLS = [_error_alert, _text_messages, _webhook, _mail_vendor, _city_code_page, _city_code_pdf]


@pytest.mark.parametrize("call", CALLS)
def test_a_private_address_is_never_called(inside, admin_client, monkeypatch, call):
    call(inside.url, admin_client, monkeypatch)
    assert inside.asked == []


@pytest.mark.parametrize("call", CALLS)
def test_the_same_call_reaches_a_public_address(inside, admin_client, monkeypatch, call):
    from app.other_sites import external_search

    monkeypatch.setattr(external_search, "_is_public_ip", lambda _: True)
    call(inside.url, admin_client, monkeypatch)
    assert inside.asked
