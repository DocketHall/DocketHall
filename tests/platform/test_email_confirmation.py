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

"""Email confirmation."""

from __future__ import annotations

import re
import uuid
from datetime import date, timedelta

import pytest

from tests.support.outbox import deliver, deliver_after_requests
from tests.support.questions import agree
SMTP = ("smtp.example.com", 587, "city@example.com", "app-password", "")

@pytest.fixture()
def outbox(monkeypatch):
    """Turn outgoing mail on and collect what would be sent."""
    from app import subscriptions
    from app.messages import mail, mail_server
    from app.modules.reservations import reservation_mail, reservation_requests

    sent = []

    def _capture(host, port, sender, password, to, subject, body, **kwargs):
        sent.append({"to": to, "subject": subject, "body": body, "headers": kwargs.get("extra_headers") or {}})

    monkeypatch.setattr(subscriptions, "get_smtp_config", lambda conn: SMTP)
    monkeypatch.setattr(mail_server, "get_smtp_config", lambda conn: SMTP)
    monkeypatch.setattr(reservation_requests, "get_smtp_config", lambda conn: SMTP)
    monkeypatch.setattr(mail_server, "send_smtp_mail", _capture)
    deliver_after_requests(monkeypatch)

    def _direct(to, subject, body, **kwargs):
        sent.append({"to": to, "subject": subject, "body": body, "headers": {}})
        return len(to)

    monkeypatch.setattr(reservation_mail, "send_direct_email", _direct)
    monkeypatch.setattr(mail, "send_direct_email", _direct)
    return sent

@pytest.fixture()
def browser(api_app):
    """A visitor following a link: no custom request headers."""
    from fastapi.testclient import TestClient

    return TestClient(api_app)

def _sql(query, params=()):
    from app.db import pool
    from app.tenancy import tenant_context

    with tenant_context("default", "public"), pool.connection() as conn:
        cur = conn.execute(query, params)
        return cur.fetchall() if cur.description else None

def _link(mail, part):
    return re.search(rf"https?://[^/\s]+({re.escape(part)}\?token=[\w-]+)", mail["body"]).group(1)

def _active(email):
    return dict(_sql("SELECT topic, is_active FROM public_subscriptions WHERE email = %s", (email,)))

def _subscribe(client, topics=("notices",)):
    email = f"sub_{uuid.uuid4().hex[:8]}@example.com"
    res = client.post("/api/subscriptions/subscribe", json={"email": email, "topics": list(topics)})
    assert res.status_code == 200, res.text
    return email

@pytest.fixture()
def facility(admin_client):
    res = admin_client.post("/api/calendar/facilities", json={"name": f"Hall {uuid.uuid4().hex[:8]}", "daily_fee": "$10.00"})
    assert res.status_code == 201, res.text
    return res.json()["id"]

def _book(client, facility_id, days=30, **extra):
    body = {
        "facility_id": facility_id,
        "event_date": (date.today() + timedelta(days=days)).isoformat(),
        "requester_name": "Sam Park",
        "requester_email": "sam@example.com",
        **extra,
    }
    return client.post("/api/calendar/reservations/public", json=body)

def _poll(admin_client, **extra):
    fields = [{"key": "pick", "label": "Pick", "type": "radio", "required": True, "options": ["A", "B"]}]
    res = agree(admin_client, "POST",
        "/api/forms", json={"title": f"Poll {uuid.uuid4().hex[:6]}", "form_kind": "poll", "fields": fields, **extra}
    )
    assert res.status_code == 201, res.text
    return f"/api/forms/public/{res.json()['id']}/submit"

VOTE = {"responses": {"pick": "A"}}


def test_confirm_link_asks_first_and_works_once(anon_client, browser, outbox):
    email = _subscribe(anon_client, ("notices", "blog"))
    link = _link(outbox[-1], "/api/subscriptions/confirm")

    page = browser.get(link)
    assert page.status_code == 200
    assert "<form method='post'" in page.text
    assert page.headers["referrer-policy"] == "same-origin"
    assert "form-action 'self'" in page.headers["content-security-policy"]
    assert _active(email) == {"notices": False, "blog": False}

    done = browser.post(link, headers={"Origin": "http://testserver"})
    assert done.status_code == 200, done.text
    assert _active(email) == {"notices": True, "blog": True}
    assert browser.post(link).status_code == 404
    assert browser.get(link).status_code == 404


def test_confirm_link_expires(anon_client, browser, outbox):
    email = _subscribe(anon_client)
    link = _link(outbox[-1], "/api/subscriptions/confirm")
    _sql("UPDATE subscription_confirm_tokens SET expires_at = now() - interval '1 minute'")
    assert browser.get(link).status_code == 404
    assert browser.post(link).status_code == 404
    assert _active(email) == {"notices": False}


def test_unsubscribe_link_cannot_confirm_and_asks_first(anon_client, browser, outbox):
    email = _subscribe(anon_client)
    token = _sql("SELECT token FROM public_subscriptions WHERE email = %s", (email,))[0][0]
    assert browser.post(f"/api/subscriptions/confirm?token={token}").status_code == 404
    assert _active(email) == {"notices": False}

    browser.post(_link(outbox[-1], "/api/subscriptions/confirm"))
    link = f"/api/subscriptions/unsubscribe?token={token}"
    assert "<form method='post'" in browser.get(link).text
    assert _active(email) == {"notices": True}
    one_click = browser.post(
        link, content="List-Unsubscribe=One-Click", headers={"Content-Type": "application/x-www-form-urlencoded"}
    )
    assert one_click.status_code == 200, one_click.text
    assert _active(email) == {"notices": False}


def test_unsubscribing_cancels_an_unused_confirm_link(anon_client, browser, outbox):
    email = _subscribe(anon_client)
    link = _link(outbox[-1], "/api/subscriptions/confirm")
    token = _sql("SELECT token FROM public_subscriptions WHERE email = %s", (email,))[0][0]
    browser.post(f"/api/subscriptions/unsubscribe?token={token}")
    assert browser.post(link).status_code == 404
    assert _active(email) == {"notices": False}


def test_alert_mail_offers_one_click_unsubscribe(anon_client, browser, outbox, monkeypatch):
    from app import subscriptions
    from app.tenancy import tenant_context

    monkeypatch.setenv("APP_BASE_URL", "https://city.example")
    email = _subscribe(anon_client)
    browser.post(_link(outbox[-1], "/api/subscriptions/confirm"))
    with tenant_context("default", "public"):
        subscriptions.notify_topic_subscribers("notices", "Subject", "Body")
    deliver()
    mail = next(m for m in outbox if m["to"] == [email] and m["subject"] == "[DocketHall] Subject")
    token = _sql("SELECT token FROM public_subscriptions WHERE email = %s", (email,))[0][0]
    assert mail["headers"] == {
        "List-Unsubscribe": f"<https://city.example/api/subscriptions/unsubscribe?token={token}>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }


def test_reservation_waits_for_email_confirmation(admin_client, anon_client, browser, outbox, facility):
    first = _book(anon_client, facility)
    assert first.status_code == 201, first.text
    assert first.json()["status"] == "unconfirmed"
    assert first.json()["needs_email_confirmation"] is True
    link = _link(outbox[-1], "/api/calendar/reservations/public/confirm")
    waiting = {r["id"]: r["status"] for r in admin_client.get("/api/calendar/reservations").json()}
    assert waiting[first.json()["id"]] == "unconfirmed"

    # Neither the request nor opening its link holds the date.
    assert "<form method='post'" in browser.get(link).text
    second = _book(anon_client, facility, requester_email="pat@example.com")
    assert second.status_code == 201, second.text
    second_link = _link(outbox[-1], "/api/calendar/reservations/public/confirm")

    assert browser.post(link).status_code == 200
    listed = {r["id"]: r for r in admin_client.get("/api/calendar/reservations").json()}
    assert listed[first.json()["id"]]["status"] == "pending"
    assert listed[first.json()["id"]]["contact_verified"] is True
    assert browser.post(link).status_code == 404
    assert browser.post(second_link).status_code == 409
    assert _book(anon_client, facility, requester_email="kim@example.com").status_code == 409


def test_reservation_confirm_link_expires(anon_client, browser, outbox, facility):
    made = _book(anon_client, facility).json()
    link = _link(outbox[-1], "/api/calendar/reservations/public/confirm")
    _sql("UPDATE facility_reservations SET confirm_expires_at = now() - interval '1 minute' WHERE id = %s", (made["id"],))
    assert browser.post(link).status_code == 404
    _book(anon_client, facility, days=31)
    assert _sql("SELECT 1 FROM facility_reservations WHERE id = %s", (made["id"],)) == []


def test_unverified_requests_never_hold_the_slot_without_mail(admin_client, anon_client, facility):
    for _ in range(26):
        res = _book(anon_client, facility, requester_email=f"{uuid.uuid4().hex[:8]}@example.com")
        assert res.status_code == 201, res.text
        assert (res.json()["status"], res.json()["contact_verified"]) == ("pending", False)
        assert res.json()["needs_email_confirmation"] is False
    assert _book(admin_client, facility).status_code == 201
    assert _book(anon_client, facility).status_code == 409

    approved = agree(
        admin_client, "PATCH", f"/api/calendar/reservations/{res.json()['id']}", reason="The others withdrew", json={"status": "approved"},
    )
    assert approved.status_code == 200
    assert approved.json()["contact_verified"] is True


def test_verified_resident_needs_no_extra_step(applicant_client, anon_client, outbox, facility):
    me = applicant_client.get("/api/me").json()
    email = _sql("SELECT email FROM users WHERE username = %s", (me["username"],))[0][0]
    assert _book(applicant_client, facility, requester_email=email).json()["status"] == "unconfirmed"
    _sql("UPDATE users SET email_verified = TRUE WHERE username = %s", (me["username"],))
    made = _book(applicant_client, facility, requester_email=email)
    assert (made.json()["status"], made.json()["needs_email_confirmation"]) == ("pending", False)
    assert _book(applicant_client, facility, days=40, requester_email="else@example.com").json()["status"] == "unconfirmed"


def test_public_calendar_hides_the_requesters_event_title(admin_client, anon_client, facility):
    made = _book(admin_client, facility, event_title="Private wording").json()
    admin_client.patch(f"/api/calendar/reservations/{made['id']}", json={"status": "approved"})
    text = anon_client.get("/api/calendar/public", params={"month": made["event_date"][:7]}).text
    assert f"res-{made['id']}" in text
    assert "Private wording" not in text


def test_signed_in_voter_counts_once(admin_client, applicant_client, anon_client):
    url = _poll(admin_client)
    assert applicant_client.post(url, json=VOTE).status_code == 201
    again = applicant_client.post(url, json=VOTE)
    assert (again.status_code, again.json()["detail"]) == (409, "You have already voted in this poll")
    assert anon_client.post(url, json=VOTE).status_code == 201


def test_one_vote_per_verified_email(admin_client, applicant_client):
    from app.modules.communications.forms.polls import voter_key

    url = _poll(admin_client)
    form_id = int(url.split("/")[-2])
    username = applicant_client.get("/api/me").json()["username"]
    _sql("UPDATE users SET email_verified = TRUE WHERE username = %s", (username,))
    _sql(
        "INSERT INTO city_form_submissions (form_id, voter_user_key, voter_email_key) VALUES (%s, 'other-account', %s)",
        (form_id, voter_key(form_id, "email", f"{username}@example.com")),
    )
    assert applicant_client.post(url, json=VOTE).status_code == 409


def test_poll_without_anonymous_votes_needs_an_account(admin_client, anon_client, applicant_client, outbox):
    url = _poll(admin_client, allow_anonymous=False)
    named = {**VOTE, "submitter_name": "Sam", "submitter_email": "sam@example.com"}
    assert anon_client.post(url, json=named).status_code == 401
    assert applicant_client.post(url, json=VOTE).status_code == 403
    username = applicant_client.get("/api/me").json()["username"]
    _sql("UPDATE users SET email_verified = TRUE WHERE username = %s", (username,))
    assert applicant_client.post(url, json=VOTE).status_code == 201


def test_repeat_like_is_not_counted(admin_client, anon_client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    album = _sql("INSERT INTO photo_albums (slug, title) VALUES (%s, 'A') RETURNING id", (uuid.uuid4().hex,))[0][0]
    photo = _sql(
        "INSERT INTO photo_items (album_id, title, alt_text, object_key, uploaded_by) VALUES (%s, 'P', 'P', '', 'staffer') RETURNING id",
        (album,),
    )[0][0]
    url = f"/api/gallery/public/photos/{photo}/like"
    assert [anon_client.post(url).json()["likes_count"] for _ in range(3)] == [1, 1, 1]
    assert admin_client.post(url).json()["likes_count"] == 2


def test_public_lists_do_not_name_staff(admin_client, anon_client):
    album = _sql(
        "INSERT INTO photo_albums (slug, title, created_by) VALUES (%s, 'A', 'staffer') RETURNING id", (uuid.uuid4().hex,)
    )[0][0]
    _sql(
        "INSERT INTO photo_items (album_id, title, alt_text, object_key, uploaded_by) VALUES (%s, 'P', 'P', '', 'staffer')",
        (album,),
    )
    assert agree(admin_client, "POST", "/api/notices", json={"title": "Hydrant flushing", "is_published": True}).status_code == 201
    _poll(admin_client)
    for path in (
        "/api/notices/public", "/api/forms/public", "/api/docs/public", "/api/gallery/public/albums",
        f"/api/gallery/public/albums/{album}",
    ):
        res = anon_client.get(path)
        assert res.status_code == 200 and res.json(), path
        for key in ("created_by", "uploaded_by", "updated_by"):
            assert f'"{key}"' not in res.text, (path, key)
    assert "created_by" in admin_client.get("/api/notices").json()[0]
    assert "created_by" in admin_client.get("/api/forms").json()[0]


def test_smtp_password_must_be_retyped_for_a_new_server(admin_client, monkeypatch):
    from app.messages import mail_server

    monkeypatch.setattr(mail_server, "validate_smtp_host", lambda host, **_: host)
    base = {"sender_email": "city@example.com", "smtp_host": "smtp.example.com", "smtp_port": 587, "smtp_username": "city"}
    url = "/api/integrations/email"
    try:
        assert admin_client.put(url, json={**base, "app_password": "first-secret"}).status_code == 200
        assert admin_client.put(url, json={**base, "sender_email": "clerk@example.com"}).status_code == 200
        assert admin_client.put(url, json={"enabled": True}).status_code == 200
        assert _sql("SELECT project_id FROM core_integrations WHERE provider = 'gmail_smtp' AND project_id = 'clerk@example.com'")
        for change in ({"smtp_host": "mail.example.net"}, {"smtp_port": 2525}, {"smtp_username": "other"}):
            res = admin_client.put(url, json={**base, **change})
            assert res.status_code == 400 and "password again" in res.json()["detail"], change
        moved = agree(admin_client, "PUT", url, json={**base, "smtp_host": "mail.example.net", "app_password": "second-secret"})
        assert moved.status_code == 200, moved.text
    finally:
        _sql("DELETE FROM core_integrations WHERE provider = 'gmail_smtp'")


def test_print_mail_key_must_be_retyped_for_a_new_vendor(admin_client, monkeypatch):
    from app.other_sites import external_search

    monkeypatch.setattr(external_search, "validate_public_url", lambda url, **_: url)
    url = "/api/integrations/print-mail"
    try:
        assert admin_client.put(url, json={"vendor": "lob", "api_key": "first-key"}).status_code == 200
        assert admin_client.put(url, json={"vendor": "lob", "from_name": "City"}).status_code == 200
        assert admin_client.put(url, json={"vendor": "postgrid"}).status_code == 400
        custom = {"vendor": "custom_webhook", "api_url": "https://print.example.net/send"}
        assert admin_client.put(url, json=custom).status_code == 400
        assert agree(admin_client, "PUT", url, json={**custom, "api_key": "second-key"}).status_code == 200
        assert admin_client.put(url, json={**custom, "api_url": "https://other.example.net/send"}).status_code == 400
        assert admin_client.put(url, json={**custom, "api_url": "https://print.example.net/v2"}).status_code == 200
    finally:
        _sql("DELETE FROM core_integrations WHERE provider = 'print_mail'")


@pytest.mark.parametrize(("ext", "fmt"), [("jpg", "JPEG"), ("gif", "GIF"), ("png", "PNG"), ("webp", "WEBP")])
def test_image_comments_are_removed(ext, fmt):
    import io

    from app.storage.images import strip_image_metadata
    from PIL import Image

    raw = io.BytesIO()
    extra = {"comment": b"taken at 12 Elm St"} if fmt in ("JPEG", "GIF") else {}
    Image.new("RGB", (8, 8), "red").save(raw, format=fmt, xmp=b"<x>12 Elm St</x>", **extra)
    if extra:
        assert b"12 Elm St" in raw.getvalue()
    assert b"12 Elm St" not in strip_image_metadata(raw.getvalue(), ext, strict=True)


@pytest.mark.parametrize("path", [
    "/api/subscriptions/confirm", "/api/subscriptions/unsubscribe", "/api/calendar/reservations/public/confirm",
    "/api/agendas/public/speaker-signups/cancel", "/api/calendar/spots/public/confirm",
])
@pytest.mark.parametrize("rest", ["", "?token=", "?token=abc"])
def test_a_link_that_lost_its_end_opens_a_page_in_plain_words(browser, path, rest):
    for answer in (browser.get(path + rest), browser.post(path + rest)):
        assert answer.status_code == 404
        assert answer.headers["content-type"].startswith("text/html") and "<h1" in answer.text


@pytest.mark.parametrize("token", ["", "abc", "x" * 40])
def test_a_bad_verification_link_is_explained_without_a_word_about_tokens(applicant_client, token):
    refused = applicant_client.post("/api/email-verification/confirm", json={"token": token})
    assert refused.status_code == 400
    assert refused.json()["detail"] == "This link is incomplete, was used already or has expired. Ask for a new verification email."
