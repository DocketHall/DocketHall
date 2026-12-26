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
"""An email about one thing leads to that thing, not to the page that lists all of them."""

import json

import pytest

from tests.support.backup import make_chapter, make_section
from tests.support.mailbox import working_mail
from tests.support.permits import PDF
from tests.support.payments import days_ago, make_bill, ok, sql, uid

DESK = "desk@example.com"


@pytest.fixture()
def body(api_client, monkeypatch):
    """Working mail, with staff notices sent to DESK. Gives the text of the newest email to an address."""
    waiting = working_mail(monkeypatch)
    events = ("permits_submitted", "blog_comment_pending", "records_foia", "complaints_work_order")
    sql("INSERT INTO core_integrations (provider, enabled, config) VALUES ('email_routing', TRUE, %s::jsonb) "
        "ON CONFLICT (provider) DO UPDATE SET config = EXCLUDED.config", json.dumps(dict.fromkeys(events, {"extra_emails": DESK})))

    def newest(address=DESK):
        return [text for to, _, text in waiting() if to == address][-1]

    return newest


def leads_to(text, path):
    return text.endswith(f": https://city.example{path}")


def test_each_notice_about_a_contractor(applicant_client, body):
    mine = "/api/permits/contractors/mine"
    made = ok(applicant_client.post(mine, json={"license_number": f"LIC-{uid()}", "business_name": "Oakridge Builders"}), 201)
    page = f"/app#contractors?edit=contractor-{made['contractor']['id']}"
    assert "was submitted" in body() and leads_to(body(), page)
    ok(applicant_client.patch(mine, json={"insurance_expires_at": "2099-01-01"}))
    assert "updated license" in body() and leads_to(body(), page)
    assert applicant_client.post(f"{mine}/coi", files={"file": ("coi.pdf", PDF, "application/pdf")}).status_code < 300
    assert "uploaded a new Certificate" in body() and leads_to(body(), page)


def test_a_records_request(anon_client, body):
    number = ok(anon_client.post("/api/records/requests/public", json={"subject": "Budget"}), 201)["request_number"]
    request_id = sql("SELECT id FROM public_records_requests WHERE request_number = %s", number)[0]
    assert leads_to(body(), f"/app#records-repo/foia?edit=request-{request_id}")


def test_a_comment_that_waits_for_approval(admin_client, anon_client, body, monkeypatch):
    from app.modules.communications.blog import public

    monkeypatch.setattr(public, "_BLOG_COMMENT_NOTIFY_LAST", {})
    category = ok(admin_client.post("/api/blog/categories", json={"name": f"News {uid()}", "comment_policy": "moderated"}), 201)["id"]
    post = ok(admin_client.post("/api/blog/posts", json={
        "category_id": category, "title": "Parks", "body": "Text", "is_published": True}), 201)["id"]
    ok(anon_client.post(f"/api/blog/public/posts/{post}/comments", json={"author_name": "Sam", "body": "Good news"}), 201)
    assert leads_to(body(), "/app#blog-manage/comments")


def test_a_past_due_bill(admin_client, body):
    ref = make_bill(admin_client, due_date=days_ago(60), payer_email="pat@example.com")["reference_number"]
    ok(admin_client.post("/api/payments/bills/apply-late-fees", json={"bill_type": "citation", "send_emails": True, "flat_fee": "$5.00"}))
    assert "is past due" in body("pat@example.com") and leads_to(body("pat@example.com"), f"/pay?ref={ref}")


def test_published_city_code_sections(admin_client, monkeypatch):
    from app.modules.codification import services

    links = []
    monkeypatch.setattr(services, "notify_topic_subscribers", lambda *a, link_path, **k: links.append(link_path))

    def publish(*sections):
        ok(admin_client.post("/api/codification/sections/bulk-action", json={"section_ids": sections, "action": "publish"}))
        return links.pop()

    prefix = f"T {uid()}"
    chapter, other = make_chapter(admin_client, code_prefix=prefix), make_chapter(admin_client, code_prefix=f"U{uid()}")
    tag = uid()
    one, two, three, four, five = (make_section(admin_client, c, f"{tag}/{n}", is_published=False, body="Text")
                                   for n, c in enumerate((chapter, chapter, chapter, chapter, other)))
    assert publish(one) == f"/#codification/{tag}%2F0"
    assert publish(two, three) == f"/#codification/{prefix.replace(' ', '%20')}"
    assert publish(four, five) == "/#codification"
