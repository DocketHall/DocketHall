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

"""Who is emailed when a notice or a blog post is published."""

import pytest

from tests.support.mail import SITE, collect, to
from tests.support.payments import ok, sql, uid
from tests.support.website import subscribe

NOTICES = "/api/notices"


@pytest.fixture()
def sent(api_client, monkeypatch):
    return collect(monkeypatch)


def notice(admin, **over):
    return ok(admin.post(NOTICES, json={"title": f"Water off {uid()}", "category": "public_notice", **over}), 201)


AGREED = {"notify_subscribers": True, "confirmed_recipients": 1}


def refused(res, people="1 subscriber"):
    assert res.status_code == 409 and res.json()["detail"].startswith(f"Publishing this emails {people}."), res.text


@pytest.mark.parametrize("choice", [{}, AGREED, {"notify_subscribers": False, "confirmed_recipients": 1}])
def test_publishing_a_notice_emails_subscribers_only_when_chosen(admin_client, anon_client, sent, choice):
    reader = subscribe("notices")
    made = notice(admin_client, **choice)
    wanted = choice is AGREED
    assert made["notify_subscribers"] is wanted
    mail = to(sent, reader)
    assert len(mail) == int(wanted)
    if wanted:
        assert f"{SITE}/#notices/{made['id']}" in mail[0]["body"]
    public = next(n for n in ok(anon_client.get(f"{NOTICES}/public")) if n["id"] == made["id"])
    assert "notify_subscribers" not in public


def test_nothing_is_published_until_the_number_of_people_is_confirmed(admin_client, sent):
    readers = [subscribe("notices"), subscribe("notices")]
    subscribe("blog")
    sql("UPDATE public_subscriptions SET is_active = FALSE WHERE email = %s", subscribe("notices"))
    assert ok(admin_client.get(f"{NOTICES}/recipients")) == {"recipients": 2}
    asked = {"title": "Water off", "notify_subscribers": True}
    for confirmed in ({}, {"confirmed_recipients": 1}):
        refused(admin_client.post(NOTICES, json={**asked, **confirmed}), "2 subscribers")
    assert ok(admin_client.get(NOTICES)) == [] == sent
    ok(admin_client.post(NOTICES, json={**asked, "confirmed_recipients": 2}), 201)
    assert [len(to(sent, r)) for r in readers] == [1, 1]


def test_the_choice_is_kept_until_a_draft_is_published(admin_client, sent):
    reader = subscribe("notices")
    url = f"{NOTICES}/{notice(admin_client, is_published=False)['id']}"
    ok(admin_client.patch(url, json={"notify_subscribers": True}))
    refused(admin_client.patch(url, json={"is_published": True}))
    assert ok(admin_client.get(url))["is_published"] is False and to(sent, reader) == []
    ok(admin_client.patch(url, json={"is_published": True, "confirmed_recipients": 1}))
    ok(admin_client.patch(url, json={"summary": "Now with hours"}))
    assert len(to(sent, reader)) == 1


def test_scheduling_an_email_is_confirmed_once(admin_client, sent):
    from app.modules.communications.notices import run_scheduled_publishing

    reader = subscribe("notices")
    later = {"is_published": False, "publish_at": "2090-01-01T00:00:00Z"}
    refused(admin_client.post(NOTICES, json={"title": "Later", **later, "notify_subscribers": True}))
    quiet = f"{NOTICES}/{notice(admin_client, **later)['id']}"
    refused(admin_client.patch(quiet, json={"notify_subscribers": True}))
    draft = f"{NOTICES}/{notice(admin_client, is_published=False, notify_subscribers=True)['id']}"
    refused(admin_client.patch(draft, json={"publish_at": later["publish_at"]}))
    ok(admin_client.patch(draft, json={"publish_at": later["publish_at"], "confirmed_recipients": 1}))
    ok(admin_client.patch(draft, json={"summary": "Bring a chair"}))
    assert to(sent, reader) == []
    sql("UPDATE city_notices SET scheduled_publish_at = now() WHERE scheduled_publish_at IS NOT NULL")
    assert run_scheduled_publishing() == 2
    ok(admin_client.get(NOTICES))  # the test mail server delivers after a request
    assert len(to(sent, reader)) == 1


def test_the_assistant_never_emails_subscribers(admin_client, sent):
    from tests.support.assistant import done
    from tests.support.assistant import refused as tool_refused

    reader = subscribe("notices")
    done("create_notice", title="Water off", body="Tuesday", is_public=True)
    chosen = notice(admin_client, is_published=False, notify_subscribers=True)["id"]
    assert "emails 1 subscriber." in tool_refused("update_notice", notice_id=chosen, is_public=True)
    ok(admin_client.get(NOTICES))
    assert to(sent, reader) == []


def test_only_people_who_can_be_reached_are_counted(admin_client, api_client, monkeypatch):
    from app import subscriptions
    from app.env import settings

    for number, texts in (("651-555-0142", True), (" ", True), ("651-555-0143", False)):
        sql("UPDATE public_subscriptions SET phone = %s, sms_enabled = %s WHERE email = %s", number, texts, subscribe("notices"))

    def count():
        return ok(admin_client.get(f"{NOTICES}/recipients"))["recipients"]

    monkeypatch.setattr(subscriptions, "get_smtp_config", lambda conn: None)
    assert count() == 0
    monkeypatch.setattr(settings, "sms_webhook_url", "https://sms.example.com")
    assert count() == 1
    monkeypatch.setattr(subscriptions, "get_smtp_config", lambda conn: ("smtp.example.com", 587, "a", "b", ""))
    assert count() == 3
    monkeypatch.setenv("DEMO_MODE", "true")
    assert count() == 0


def test_drafts_from_before_the_choice_was_asked_email_nobody(api_client):
    from app.db import pool
    from app.modules.communications.migrations import MIGRATIONS

    for title, published in (("Draft", False), ("Posted", True)):
        sql("INSERT INTO city_notices (title, is_published, notify_subscribers) VALUES (%s, %s, TRUE)", title, published)
    with pool.connection() as conn:
        next(m for m in MIGRATIONS if m.name == "emailing_a_notice_is_chosen").apply(conn)
    sql("INSERT INTO city_notices (title) VALUES ('New')")
    assert [sql("SELECT notify_subscribers FROM city_notices WHERE title = %s", t)[0] for t in ("Draft", "Posted", "New")] == [False, True, False]


def post(admin, **over):
    category = ok(admin.post("/api/blog/categories", json={"name": f"News {uid()}"}), 201)
    return ok(admin.post("/api/blog/posts", json={"category_id": category["id"], "title": f"Parade {uid()}", "body": "Saturday", **over}), 201)


@pytest.mark.parametrize("choice", [{}, {"notify_subscribers": False}])
def test_a_new_blog_post_emails_subscribers_unless_told_not_to(admin_client, sent, choice):
    reader = subscribe("blog")
    post(admin_client, is_published=True, **choice)
    assert len(to(sent, reader)) == int(not choice)


@pytest.mark.parametrize("choice", [{}, {"notify_subscribers": False}])
def test_publishing_a_draft_post(admin_client, sent, choice):
    reader = subscribe("blog")
    made = post(admin_client, is_published=False, **choice)
    ok(admin_client.patch(f"/api/blog/posts/{made['id']}", json={"is_published": True}))
    assert len(to(sent, reader)) == 1  # a draft keeps no choice: publishing it without saying tells subscribers


def test_editing_a_published_post_emails_nobody(admin_client, sent):
    reader = subscribe("blog")
    made = post(admin_client, is_published=True, notify_subscribers=False)
    ok(admin_client.patch(f"/api/blog/posts/{made['id']}", json={"lead_in": "Bring a chair"}))
    assert to(sent, reader) == []


def test_the_email_about_a_notice_has_its_details(admin_client, sent):
    reader = subscribe("notices")
    made = notice(admin_client, title="Paving bids", category="bid", summary="Two streets", body="Bring a sealed offer.",
                  deadline_at="2099-03-05", contact_info="Public Works", **AGREED)
    [mail] = to(sent, reader)
    assert mail["body"].startswith(
        "Paving bids\n\nTwo streets\n\nBring a sealed offer.\n\nDeadline: 5 Mar 2099\n\nContact: Public Works\n\n"
        f"View on the Public Portal: {SITE}/#notices/{made['id']}\n\n---\nUnsubscribe from "
    )


def test_the_email_about_a_notice_leaves_out_what_is_blank(admin_client, sent):
    reader = subscribe("notices")
    notice(admin_client, title="Water off", **AGREED)
    assert to(sent, reader)[0]["body"].startswith("Water off\n\nView on")


def test_the_email_about_a_post_has_its_text_without_formatting_marks(admin_client, sent):
    reader = subscribe("blog")
    body = (
        "## Route\r\nStarts at **City Hall** at *noon*.\n\n---\n\n> Bring `water`\n\n- {color:#900}Free{/color}\n"
        "![A map](/x.png)\n[Sign up](https://city.example/go) or [ask](/contact)"
    )
    post(admin_client, title="Parade", lead_in="Saturday", body=body, is_published=True)
    assert to(sent, reader)[0]["body"].startswith(
        "Parade\n\nSaturday\n\nRoute\nStarts at City Hall at noon.\n\nBring water\n\n- Free\n"
        "A map\nSign up (https://city.example/go) or ask\n\nView on"
    )


def test_staff_see_how_many_people_a_post_emails(admin_client, sent):
    subscribe("blog")
    subscribe("notices")
    assert ok(admin_client.get("/api/blog/recipients")) == {"recipients": 1}
