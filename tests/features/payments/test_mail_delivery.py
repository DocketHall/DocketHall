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
"""Mailing utility statements through a print service, and the delivery reports it sends back."""

import base64
import hashlib
import hmac
import io
import json
import time

import pytest

from tests.support.payments import import_batch, ok, sql

SETTINGS = "/api/integrations/print-mail"
WEBHOOK = "/api/utilities/mail-webhook"
SECRET = "mail-secret"
SENDER = {"from_name": "Oakridge", "from_address_line1": "1 Hall St", "from_city": "Oakridge", "from_state": "MN", "from_zip": "55000"}


@pytest.fixture()
def mail_on(admin_client):
    ok(admin_client.put(SETTINGS, json={"enabled": True, "vendor": "lob", "api_key": "k", "webhook_secret": SECRET, **SENDER}))


@pytest.fixture()
def letters(mail_on, monkeypatch):
    """Reference numbers of the letters handed to the print service."""
    from app.modules.utilities import mailing as utility_mailing

    handed_over = []

    def send(*args):
        handed_over.append(args[-1])
        return f"ltr_{len(handed_over)}"

    monkeypatch.setattr(utility_mailing, "_send_letter_to_print_mail_api", send)
    return handed_over


def configure(**values):
    sql("UPDATE core_integrations SET config = config || %s::jsonb WHERE provider = 'print_mail'", json.dumps(values))


def mail(admin, batch, **params):
    return admin.post(f"/api/utilities/batches/{batch['batch_id']}/mail", params=params)


def stored(bill):
    return sql("SELECT mail_status, mail_job_id FROM municipal_bills WHERE id = %s", bill["id"])


def report(client, status="letter.delivered", job="ltr_1", secret=SECRET, age=0, headers=None):
    raw = json.dumps({"event_type": {"id": status}, "body": {"id": job}}).encode()
    ts = str(int(time.time()) - age)
    signature = hmac.new(secret.encode(), f"{ts}.".encode() + raw, hashlib.sha256).hexdigest()
    signed = {"Lob-Signature": signature, "Lob-Signature-Timestamp": ts}
    return client.post(WEBHOOK, content=raw, headers=signed if headers is None else headers)


def test_a_large_batch_is_mailed_in_parts(admin_client, letters):
    batch = import_batch(admin_client, rows=3)
    first = ok(mail(admin_client, batch, limit=2))
    assert (first["sent_count"], first["remaining_count"]) == (2, 1)
    second = ok(mail(admin_client, batch, limit=2))
    assert (second["sent_count"], second["skipped_count"], second["remaining_count"]) == (1, 2, 0)
    assert sorted(letters) == sorted(b["reference_number"] for b in batch["bills"])


@pytest.mark.parametrize(("status", "job"), [("sending", ""), ("mailed", ""), ("in_transit", ""), ("delivered", ""), ("returned", "ltr_9")])
def test_a_statement_someone_else_just_mailed_is_not_mailed_again(admin_client, letters, monkeypatch, status, job):
    from app.modules.utilities import mailing as utility_mailing

    batch = import_batch(admin_client)
    find_address = utility_mailing._resolve_bill_mailing_address

    def then_someone_else_mails_it(conn, bill):
        found = find_address(conn, bill)
        sql("UPDATE municipal_bills SET mail_status = %s, mail_job_id = %s WHERE id = %s", status, job, bill["id"])
        return found

    monkeypatch.setattr(utility_mailing, "_resolve_bill_mailing_address", then_someone_else_mails_it)
    res = ok(mail(admin_client, batch))
    assert (res["sent_count"], res["skipped_count"], letters) == (0, 1, [])


def test_a_statement_is_marked_before_it_is_handed_over(admin_client, mail_on, monkeypatch):
    from app.modules.utilities import mailing as utility_mailing

    batch = import_batch(admin_client)
    seen = []
    monkeypatch.setattr(utility_mailing, "_send_letter_to_print_mail_api", lambda *_a: seen.append(stored(batch["bills"][0])) or "ltr_1")
    ok(mail(admin_client, batch))
    assert seen == [("sending", "")]
    assert stored(batch["bills"][0]) == ("mailed", "ltr_1")


def test_only_the_letter_that_failed_is_marked_failed(admin_client, mail_on, monkeypatch):
    from app.modules.utilities import mailing as utility_mailing

    batch = import_batch(admin_client, rows=2)
    good, bad = batch["bills"]

    def send(*args):
        if args[-1] == bad["reference_number"]:
            raise OSError("no answer")
        return "ltr_1"

    monkeypatch.setattr(utility_mailing, "_send_letter_to_print_mail_api", send)
    done = ok(mail(admin_client, batch))
    assert (done["sent_count"], done["failed_count"]) == (1, 1)
    assert (stored(good)[0], stored(bad)[0]) == ("mailed", "failed")


def test_demo_sites_mail_nothing(admin_client, letters, monkeypatch):
    batch = import_batch(admin_client)
    monkeypatch.setenv("DEMO_MODE", "true")
    assert mail(admin_client, batch).status_code == 403
    assert letters == []


def test_statements_are_printed_in_parts(admin_client):
    url = f"/api/utilities/batches/{import_batch(admin_client, rows=2)['batch_id']}/statements.pdf"
    whole, part = admin_client.get(url), admin_client.get(url, params={"limit": 1, "offset": 1})
    assert len(part.content) < len(whole.content)
    assert admin_client.get(url, params={"offset": 2}).status_code == 404
    assert admin_client.get(url, params={"limit": 501}).status_code == 422


def test_a_signed_report_updates_the_statement(admin_client, anon_client, letters):
    batch = import_batch(admin_client)
    ok(mail(admin_client, batch))
    for status, expected in (("letter.in_transit", "in_transit"), ("letter.delivered", "delivered"), ("letter.in_transit", "delivered")):
        ok(report(anon_client, status))
        assert stored(batch["bills"][0])[0] == expected  # a late report never undoes a delivery


@pytest.mark.parametrize("status", ["letter.delivered", "letter.returned_to_sender"])
def test_the_final_report_stands(admin_client, anon_client, letters, status):
    batch = import_batch(admin_client)
    ok(mail(admin_client, batch))
    ok(report(anon_client, status))
    final = stored(batch["bills"][0])
    assert ok(report(anon_client, "letter.failed"))["updated"] is False
    assert stored(batch["bills"][0]) == final


@pytest.mark.parametrize(("event", "status"), [
    ("letter.deleted", "canceled"), ("letter.rejected", "failed"), ("letter.in_local_area", "in_transit"),
    ("letter.certified.delivered", "delivered"), ("letter.re-routed", "in_transit"),
])
def test_each_event_is_recorded_as_what_it_means(admin_client, anon_client, letters, event, status):
    batch = import_batch(admin_client)
    ok(mail(admin_client, batch))
    assert ok(report(anon_client, event))["mail_status"] == status
    assert stored(batch["bills"][0])[0] == status


@pytest.mark.parametrize("event", [
    "letter.rendered_pdf", "letter.viewed", "letter.return_envelope.delivered", "letter.return_envelope.returned_to_sender",
    "letter.informed_delivery.email_sent", "letter.something_new",
])
def test_an_event_that_says_nothing_about_the_letter_changes_nothing(admin_client, anon_client, letters, event):
    batch = import_batch(admin_client)
    ok(mail(admin_client, batch))
    ok(report(anon_client, "letter.in_transit"))
    assert ok(report(anon_client, event)) == {"ok": True, "ignored": True}
    assert stored(batch["bills"][0])[0] == "in_transit"


def test_untrusted_reports_get_one_answer(mail_on, anon_client, monkeypatch):
    monkeypatch.delenv("PRINT_MAIL_WEBHOOK_SECRET", raising=False)
    answers = [report(anon_client, secret="wrong"), report(anon_client, age=301), report(anon_client, headers={})]
    configure(webhook_secret="")
    answers.append(report(anon_client, secret=""))
    assert {(r.status_code, r.json().get("detail")) for r in answers} == {(401, "Invalid webhook signature")}


def test_a_plain_secret_works_only_for_a_custom_service_that_allows_it(mail_on, anon_client):
    plain = {"X-Webhook-Secret": SECRET}
    for vendor, allowed, status in (("lob", True, 401), ("postgrid", True, 401), ("custom_webhook", False, 401), ("custom_webhook", True, 200)):
        configure(vendor=vendor, allow_static_webhook_secret=allowed)
        assert report(anon_client, headers=plain).status_code == status, (vendor, allowed)


def test_reports_are_refused_while_mailing_is_off(mail_on, anon_client):
    ok(report(anon_client))
    sql("UPDATE core_integrations SET enabled = FALSE WHERE provider = 'print_mail'")
    assert report(anon_client).status_code == 403


def test_the_servers_own_secret_is_not_shared_between_cities(mail_on, anon_client, monkeypatch):
    from app.modules.utilities import mailing as utility_mailing

    configure(webhook_secret="")
    monkeypatch.setenv("PRINT_MAIL_WEBHOOK_SECRET", "server-secret")
    ok(report(anon_client, secret="server-secret"))
    monkeypatch.setattr(utility_mailing, "is_multi_tenant", lambda: True)
    assert report(anon_client, secret="server-secret").status_code == 401


@pytest.mark.parametrize("sized", [True, False])
def test_an_oversized_report_is_refused(mail_on, anon_client, sized):
    parts = [b"x" * 1024] * 1025
    res = anon_client.post(WEBHOOK, content=b"".join(parts) if sized else iter(parts))
    assert (res.status_code, res.json()["detail"]) == (413, "The request is too large")


@pytest.mark.parametrize(("vendor", "url", "words"), [
    ("lob", "http://api.lob.com/v1/letters", "must use https"),
    ("custom_webhook", "http://print.example.net/send", "must use https"),
    ("lob", "https://api.lob.com.evil.example/v1", "api.lob.com"),
    ("lob", "https://api.postgrid.com/v1", "api.lob.com"),
    ("postgrid", "https://print.example.net/send", "api.postgrid.com"),
])
def test_statements_go_only_to_the_chosen_service(admin_client, monkeypatch, vendor, url, words):
    from app import external_search

    monkeypatch.setattr(external_search, "validate_public_url", lambda checked, **_: checked)
    res = admin_client.put(SETTINGS, json={"vendor": vendor, "api_url": url, "api_key": "k"})
    assert res.status_code == 400 and words in res.json()["detail"]
    good = {"lob": "https://api.lob.com/v1/letters", "postgrid": "https://api.postgrid.com/v1", "custom_webhook": "https://print.example.net/send"}
    assert ok(admin_client.put(SETTINGS, json={"vendor": vendor, "api_url": good[vendor], "api_key": "k"}))["api_url"] == good[vendor]


def test_the_webhook_secret_is_shown_only_masked(admin_client, mail_on):
    seen = ok(admin_client.get(SETTINGS))
    assert seen["webhook_secret_masked"] and SECRET not in str(seen)


MAILMANAPI_KEY = base64.b64encode(b"a signing key of 24 bytes").decode()


@pytest.fixture()
def asked(monkeypatch):
    """Requests sent to the print service."""
    from app import http_client

    requests = []

    def answer(_service, request):
        requests.append(request)
        return io.BytesIO(b'{"id": "mp_1", "state": "paid"}')

    monkeypatch.setattr(http_client, "public_urlopen", answer)
    return requests


def test_a_citys_own_webhook_gets_the_statement_as_json(admin_client, mail_on, asked):
    configure(vendor="custom_webhook", api_url="https://print.example.net/send")
    batch = import_batch(admin_client)
    assert ok(mail(admin_client, batch))["sent_count"] == 1
    [request] = asked
    assert (request.method, request.full_url) == ("POST", "https://print.example.net/send")
    assert json.loads(request.data)["reference_number"] == batch["bills"][0]["reference_number"]


@pytest.fixture()
def mailmanapi_on(admin_client):
    settings = {"enabled": True, "vendor": "mailmanapi", "api_key": "k", "webhook_secret": f"whsec_{MAILMANAPI_KEY}", **SENDER}
    assert ok(admin_client.put(SETTINGS, json=settings))["api_url"] == "https://mailmanapi.com/v1/mail"


def test_mailmanapi_gets_the_statement_as_a_first_class_letter(admin_client, mailmanapi_on, asked):
    configure(color=True)
    batch = import_batch(admin_client)
    [bill] = batch["bills"]
    assert ok(mail(admin_client, batch))["sent_count"] == 1
    assert stored(bill) == ("mailed", "mp_1")
    [request] = asked
    assert (request.method, request.full_url) == ("POST", "https://mailmanapi.com/v1/mail")
    assert request.get_header("Authorization") == "Bearer k"
    assert request.get_header("Content-type") == "application/json"
    assert request.get_header("Idempotency-key") == f"statement-{bill['reference_number']}"
    letter = json.loads(request.data)
    assert base64.b64decode(letter.pop("document")["pdf_base64"]).startswith(b"%PDF-")
    assert set(letter.pop("to")) == {"name", "line1", "city", "state", "zip"}
    assert letter == {
        "product": "letter",
        "service": "first_class",
        "send": True,
        "reference": bill["reference_number"],
        "from": {"name": "Oakridge", "line1": "1 Hall St", "city": "Oakridge", "state": "MN", "zip": "55000"},
        "options": {"color": True},
    }


def mailmanapi_report(client, event="mail.delivered", job="mp_1", key=MAILMANAPI_KEY, age=0, **changed):
    raw = json.dumps({"id": "evt_1", "type": event, "data": {"id": job}}).encode()
    ts = str(int(time.time()) - age)
    signature = hmac.new(base64.b64decode(key), f"evt_1.{ts}.".encode() + raw, hashlib.sha256).digest()
    headers = {"webhook-id": "evt_1", "webhook-timestamp": ts, "webhook-signature": f"v1,{base64.b64encode(signature).decode()}"}
    return client.post(WEBHOOK, content=raw, headers={**headers, **changed})


@pytest.mark.parametrize(("event", "status"), [("mail.in_transit", "in_transit"), ("mail.delivered", "delivered"), ("mail.returned", "returned")])
def test_mailmanapi_reports_where_the_letter_is(admin_client, anon_client, mailmanapi_on, event, status):
    [bill] = import_batch(admin_client)["bills"]
    sql("UPDATE municipal_bills SET mail_status = 'mailed', mail_job_id = 'mp_1' WHERE id = %s", bill["id"])
    assert ok(mailmanapi_report(anon_client, event)) == {"ok": True, "updated": True, "mail_status": status}
    assert stored(bill)[0] == status


def test_mailmanapi_events_before_the_letter_is_mailed_change_nothing(anon_client, mailmanapi_on):
    assert ok(mailmanapi_report(anon_client, "mail.printed")) == {"ok": True, "ignored": True}


def test_mailmanapi_may_send_two_signatures_while_its_secret_changes(anon_client, mailmanapi_on):
    raw_ok = mailmanapi_report(anon_client)
    good = raw_ok.request.headers["webhook-signature"]
    assert mailmanapi_report(anon_client, **{"webhook-signature": f"v1,b2xk {good}"}).status_code == 200


@pytest.mark.parametrize("bad", [
    {"key": base64.b64encode(b"some other signing key 24").decode()},
    {"age": 400},
    {"age": -400},
    {"webhook-id": "evt_2"},
    {"webhook-timestamp": ""},
    {"webhook-timestamp": "soon"},
    {"webhook-signature": "v1,"},
])
def test_a_mailmanapi_report_that_is_not_signed_right_is_refused(anon_client, mailmanapi_on, bad):
    assert mailmanapi_report(anon_client, **bad).status_code == 401


def test_a_secret_that_is_not_mailmanapis_refuses_its_reports(anon_client, mail_on):
    assert mailmanapi_report(anon_client).status_code == 401
