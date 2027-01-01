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

"""Webhooks: which addresses and events are accepted, and how each delivery is sent and remembered."""

import hashlib
import hmac
import time

import pytest

from tests.support.outbox import deliver
from tests.support.integrations import open_network, web_server  # noqa: F401
from tests.support.payments import ok, sql

URL = "/api/integrations/webhooks"


@pytest.fixture()
def public_addresses(monkeypatch):
    """Every web address is accepted, without looking its name up."""
    monkeypatch.setattr("app.other_sites.external_search.validate_public_url", lambda url, **_: url)


@pytest.fixture()
def at_once(monkeypatch):
    """Events are delivered before the call that caused them returns."""
    from app.messages import webhooks

    original = webhooks.dispatch_webhook_event

    def dispatch(event_type, data, **kwargs):
        original(event_type, data, **kwargs)
        deliver()

    monkeypatch.setattr(webhooks, "dispatch_webhook_event", dispatch)


def make_hook(url="https://hooks.example.com/a", secret="", events='["*"]') -> int:
    return sql("INSERT INTO outbound_webhooks (name, target_url, secret, events) VALUES ('Hook', %s, %s, %s::jsonb) RETURNING id",
               url, secret, events)[0]


def body(**over):
    return {"name": "Hook", "target_url": "https://hooks.example.com/a", **over}


@pytest.mark.parametrize("address", ["https://127.0.0.1/hook", "https://10.0.0.5/hook", "https://169.254.169.254/latest", "https://localhost/hook"])
def test_addresses_inside_the_network_are_refused(admin_client, address):
    hook = make_hook()
    assert admin_client.post(URL, json=body(target_url=address)).status_code == 400
    assert admin_client.patch(f"{URL}/{hook}", json={"target_url": address}).status_code == 400
    assert sql("SELECT array_agg(target_url) FROM outbound_webhooks")[0] == ["https://hooks.example.com/a"]


def test_an_address_must_use_https_unless_the_server_allows_http(admin_client, public_addresses, monkeypatch):
    plain = body(target_url="http://hooks.example.com/a")
    monkeypatch.delenv("ALLOW_INSECURE_HTTP_WEBHOOKS", raising=False)
    refused = admin_client.post(URL, json=plain)
    assert (refused.status_code, refused.json()["detail"]) == (400, "Webhook URL must use https://")
    ok(admin_client.post(URL, json=body()), 201)
    monkeypatch.setenv("ALLOW_INSECURE_HTTP_WEBHOOKS", "true")
    ok(admin_client.post(URL, json=plain), 201)


def test_a_saved_http_address_is_not_called_once_http_is_forbidden(admin_client, web_server, open_network, monkeypatch):  # noqa: F811
    hook = make_hook(f"{web_server.address}/hook")
    assert ok(admin_client.post(f"{URL}/{hook}/test"))["success"] is True
    monkeypatch.delenv("ALLOW_INSECURE_HTTP_WEBHOOKS")
    refused = ok(admin_client.post(f"{URL}/{hook}/test"))
    assert refused["success"] is False and "insecure" in refused["error_message"]
    assert web_server.paths() == ["/hook"]


def test_a_delivery_is_signed_together_with_its_time(admin_client, web_server, open_network):  # noqa: F811
    from app.credentials.crypto import encrypt_secret

    hook = make_hook(f"{web_server.address}/hook", encrypt_secret("signing-secret"))
    ok(admin_client.post(f"{URL}/{hook}/test"))
    _, headers, sent = web_server.asked[0]
    when = headers["X-DocketHall-Timestamp"]
    assert abs(time.time() - int(when)) < 60
    signature = hmac.new(b"signing-secret", f"{when}.".encode() + sent, hashlib.sha256).hexdigest()
    assert headers["X-DocketHall-Signature-V2"] == f"t={when},v1={signature}"


def test_a_delivery_does_not_follow_a_redirect(admin_client, web_server, open_network):  # noqa: F811
    web_server.moved_to = f"{web_server.address}/elsewhere"
    hook = make_hook(f"{web_server.address}/hook")
    assert ok(admin_client.post(f"{URL}/{hook}/test"))["success"] is False
    assert web_server.paths() == ["/hook"]


def test_only_known_events_can_be_chosen(admin_client, public_addresses):
    hook = make_hook(events='["permit.created"]')
    for events in (["permit.created", "no.such.event"], ["permit"]):
        for res in (admin_client.post(URL, json=body(events=events)), admin_client.patch(f"{URL}/{hook}", json={"events": events})):
            assert res.status_code == 400 and "Not a webhook event" in res.json()["detail"]
    assert admin_client.patch(f"{URL}/{hook}", json={"events": []}).status_code == 400
    assert ok(admin_client.patch(f"{URL}/{hook}", json={"events": ["complaint.created"]}))["events"] == ["complaint.created"]


def test_a_city_can_have_twenty_five_webhooks(admin_client, public_addresses):
    for _ in range(24):
        make_hook()
    ok(admin_client.post(URL, json=body()), 201)
    refused = admin_client.post(URL, json=body())
    assert refused.status_code == 429 and "25" in refused.json()["detail"]
    assert sql("SELECT count(*) FROM outbound_webhooks")[0] == 25


def test_only_the_latest_hundred_deliveries_of_each_webhook_are_kept(admin_client, web_server, open_network):  # noqa: F811
    hook, other = make_hook(f"{web_server.address}/hook"), make_hook()
    for each in (hook, other):
        sql("INSERT INTO outbound_webhook_deliveries (webhook_id, event_type) SELECT %s, 'old' FROM generate_series(1, 105)", each)
    ok(admin_client.post(f"{URL}/{hook}/test"))
    kept = "SELECT count(*), count(*) FILTER (WHERE event_type = 'webhook.test') FROM outbound_webhook_deliveries WHERE webhook_id = %s"
    assert sql(kept, hook) == (100, 1)
    assert sql(kept, other) == (105, 0)


def test_an_event_goes_only_to_webhooks_that_asked_for_it(api_client, web_server, open_network, at_once):  # noqa: F811
    from app.messages.webhooks import dispatch_webhook_event

    make_hook(f"{web_server.address}/all")
    make_hook(f"{web_server.address}/permits", events='["permit.created"]')
    make_hook(f"{web_server.address}/complaints", events='["complaint.created"]')
    dispatch_webhook_event("permit.created", {"id": 1})
    assert sorted(web_server.paths()) == ["/all", "/permits"]


def test_a_demo_site_delivers_nothing(api_client, web_server, open_network, at_once, monkeypatch):  # noqa: F811
    from app.messages.webhooks import dispatch_webhook_event

    make_hook(f"{web_server.address}/hook")
    monkeypatch.setenv("DEMO_MODE", "true")
    dispatch_webhook_event("permit.created", {"id": 1})
    assert web_server.paths() == []
    monkeypatch.delenv("DEMO_MODE")
    dispatch_webhook_event("permit.created", {"id": 1})
    assert web_server.paths() == ["/hook"]
