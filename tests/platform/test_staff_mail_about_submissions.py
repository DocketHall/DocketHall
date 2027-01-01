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

"""Staff get one email for each thing the public sends in, up to a share for each visitor."""

import json
from itertools import count

import pytest

from tests.support.agendas import COMING, finalize, make_agenda
from tests.support.mail import collect, to
from tests.support.payments import ok, sql, uid
from tests.support.permits import sign_up
from tests.support.questions import agree
from tests.support.website import from_address, limit_visitors


def _agenda(admin):
    return finalize(admin, make_agenda(admin, meeting_date=COMING)["id"])["id"]


def _post(admin):
    category = ok(admin.post("/api/blog/categories", json={"name": f"News {uid()}", "comment_policy": "moderated"}), 201)["id"]
    return ok(agree(admin, "POST", "/api/blog/posts", json={"category_id": category, "title": "Parks", "body": "Text", "is_published": True}), 201)["id"]


# For each kind: what staff set up first, where the public sends to, what they send, and the start of its key in Action Items.
SENT_IN = {
    "agendas_public_comment": (_agenda, "/api/agendas/public/{}/comments", {"body": "Well done"}, "agenda-comment-"),
    "agendas_speaker_signup": (_agenda, "/api/agendas/public/{}/speakers", {"speaker_name": "Pat", "phone": "555-010-0100"}, "agenda-speaker-"),
    "blog_comment_pending": (_post, "/api/blog/public/posts/{}/comments", {"author_name": "Pat", "body": "Good news"}, "blog-comment-"),
    "forms_submitted": (
        lambda admin: ok(agree(admin, "POST", "/api/forms", json={"title": "Survey", "fields": [{"key": "note", "label": "Note"}]}), 201)["id"],
        "/api/forms/public/{}/submit", {"responses": {"note": "Hi"}}, "form-sub-",
    ),
    "notices_responses": (
        lambda admin: ok(agree(admin, "POST", "/api/notices", json={"title": "Paving", "category": "bid"}), 201)["id"],
        "/api/notices/public/{}/respond", {"applicant_name": "Pat", "applicant_phone": "555-010-0100"}, "notice-resp-",
    ),
    "pdf_remediation_request": (
        lambda admin: ok(admin.put("/api/pdf/settings", json={"contact_email": "ada@city.example"})) and "",
        "/api/pdf/public/remediation-requests", {"document_title": "Budget", "requester_phone": "555-010-0100"}, "pdf-req-",
    ),
    "complaints_submitted": (lambda admin: "", "/api/complaints/public", {"conduct_description": "Tall grass"}, "complaint-"),
    "complaints_work_order": (
        lambda admin: "", "/api/complaints/work-orders/public", {"description": "Pothole", "location": "12 Elm St"}, "work-order-",
    ),
    "records_foia": (lambda admin: "", "/api/records/requests/public", {"subject": "Budget"}, "foia-"),
}


@pytest.fixture(params=SENT_IN)
def public(request, api_app, admin_client, monkeypatch):
    """Sends one submission. ``emails()`` is how many staff got, and ``waiting()`` the keys staff see in Action Items."""
    prepare, url, body, key = SENT_IN[request.param]
    clerk, resident = sign_up(api_app, "admin"), sign_up(api_app)
    sql("INSERT INTO core_integrations (provider, enabled, config) VALUES ('email_routing', TRUE, %s::jsonb) "
        "ON CONFLICT (provider) DO UPDATE SET config = EXCLUDED.config",
        json.dumps({request.param: {"user_ids": [clerk.user["id"]]}}))
    url = url.format(prepare(admin_client))
    sent = collect(monkeypatch)
    staff = "ada@city.example" if request.param == "pdf_remediation_request" else clerk.user["email"]

    numbers = count(100)

    def send():
        # Another number each time: the same person may sign up to speak only once, and the same application counts once.
        phone = {"agendas_speaker_signup": "phone", "notices_responses": "applicant_phone"}.get(request.param)
        named = {**body, phone: f"555-010-{next(numbers):04d}"} if phone else body
        assert resident.post(url, json=named).status_code in (200, 201)

    send.emails = lambda: len(to(sent, staff))
    send.waiting = lambda: {i["key"] for i in ok(clerk.get("/api/notifications/pending"))["items"] if i["key"].startswith(key)}
    yield send
    if request.param == "pdf_remediation_request":
        ok(admin_client.put("/api/pdf/settings", json={"contact_email": ""}))


def test_two_submissions_send_two_emails(public):
    public()
    assert public.emails() == 1
    public()
    assert public.emails() == 2


@pytest.mark.parametrize("shared", ["true", "false"])
def test_a_flood_from_one_visitor_does_not_hide_the_next_visitor(public, monkeypatch, shared):
    from app.limits.rate_limit import rate_limiter

    monkeypatch.setenv("SHARED_RATE_LIMIT", shared)
    limit_visitors(monkeypatch)
    rate_limiter.reset()
    monkeypatch.setattr("app.limits.public_limits._STAFF_MAILS_PER_KIND", 7)
    waiting, counts = public.waiting(), []
    for address, times in (("198.51.100.7", 6), ("198.51.100.8", 1), ("198.51.100.9", 1), ("198.51.100.10", 1)):
        from_address(monkeypatch, address)
        if shared == "true":
            rate_limiter._hits.clear()  # the next request reaches another process, which counted nothing itself
        for _ in range(times):
            public()
        counts.append(public.emails())
    assert counts == [5, 6, 7, 7]
    assert len(public.waiting() - waiting) == 9  # what was not emailed about still waits for staff
