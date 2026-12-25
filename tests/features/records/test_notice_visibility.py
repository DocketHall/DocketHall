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

"""Notices, bids and job postings: when the public can see one, and how responses to it are handled."""

import time
from types import SimpleNamespace

import pytest

from tests.support.payments import ok, sql
from tests.support.website import at_the_same_moment, audits


@pytest.fixture()
def notice(admin_client):
    made = ok(admin_client.post("/api/notices", json={"title": "Paving bid", "category": "bid"}), 201)
    ok(admin_client.post(f"/api/notices/{made['id']}/attachment", files={"file": ("specs.txt", b"specs", "text/plain")}))
    return made["id"]


def respond(client, notice):
    return client.post(f"/api/notices/public/{notice}/respond", json={"applicant_name": "Vendor", "applicant_phone": "555-010-0100"})


@pytest.mark.parametrize("hide", [
    "is_published = FALSE", "publish_at = now() + interval '1 day'", "expires_at = '2020-01-01'",
])
def test_a_hidden_notice_cannot_be_listed_opened_or_answered(anon_client, notice, hide):
    def seen():
        listed = notice in [n["id"] for n in ok(anon_client.get("/api/notices/public"))]
        return listed, anon_client.get(f"/api/notices/public/{notice}/attachment").status_code, respond(anon_client, notice).status_code

    assert seen() == (True, 200, 201)
    sql(f"UPDATE city_notices SET {hide} WHERE id = %s", notice)
    assert seen() == (False, 404, 404)


def test_no_response_after_the_deadline(anon_client, notice):
    sql("UPDATE city_notices SET deadline_at = '2020-01-01' WHERE id = %s", notice)
    late = respond(anon_client, notice)
    assert late.status_code == 400
    assert "deadline" in late.json()["detail"]


def test_a_posting_takes_a_limited_number_of_responses(anon_client, notice, monkeypatch):
    from app.modules.communications.notices import responses

    monkeypatch.setattr(responses, "_MAX_RESPONSES_PER_NOTICE", 2)
    monkeypatch.setattr(responses, "_MAX_RESPONSES_PER_CLIENT_WHEN_FULL", 1)
    respond(anon_client, notice)
    hold = ("SELECT 1 FROM city_notices WHERE id = %s FOR UPDATE", (notice,))
    answers = at_the_same_moment(hold, *[lambda: respond(anon_client, notice)] * 2)
    assert sorted(r.status_code for r in answers) == [201, 409]


def test_staff_get_one_email_for_a_burst_of_responses(anon_client, notice, monkeypatch):
    from app.modules.communications.notices import responses

    sent = []
    monkeypatch.setattr(responses, "send_notification_email", lambda *a, **kw: sent.append(a[0]))
    monkeypatch.setattr(responses, "_NOTIFY_LAST", {})  # an earlier test may have used the same number
    just_started = SimpleNamespace(**{**vars(time), "monotonic": lambda: 5.0})
    monkeypatch.setattr(responses, "time", just_started)  # the first email must not wait then either
    assert [respond(anon_client, notice).status_code for _ in range(2)] == [201, 201]
    assert sent == ["notices_responses"]


def test_notice_changes_are_recorded(admin_client):
    from app.modules.communications import notices

    made = ok(admin_client.post("/api/notices", json={
        "title": "Bid", "category": "bid", "is_published": False, "publish_at": "2020-01-01T00:00:00Z"}), 201)
    number, url = str(made["id"]), f"/api/notices/{made['id']}"
    ok(admin_client.patch(url, json={"summary": "New"}))
    ok(admin_client.post(f"{url}/attachment", files={"file": ("specs.txt", b"specs", "text/plain")}))
    assert notices.run_scheduled_publishing() == 1
    ok(admin_client.delete(url))
    assert audits("notice.") == [
        (who, f"notice.{what}", "city_notices", number)
        for who, what in [("admin", "create"), ("admin", "update"), ("admin", "attachment"),
                          ("system", "scheduled_publish"), ("admin", "delete")]
    ]


@pytest.mark.parametrize("url", ["https://example.com/\\evil", "https://example.com/%5Cevil", "https://example.com/a\x07b",
                                 "javascript:alert(1)", "//evil.example", "/\\evil.example", "/%5cevil.example",
                                 "/ok\r\nX-Test: 1"])
def test_unsafe_attachment_links_are_refused(admin_client, notice, url):
    body = {"title": "Bid", "category": "bid", "attachment_url": url}
    assert admin_client.post("/api/notices", json=body).status_code == 400
    assert admin_client.patch(f"/api/notices/{notice}", json={"attachment_url": url}).status_code == 400
    ok(admin_client.patch(f"/api/notices/{notice}", json={"attachment_url": "https://example.com/bid.pdf"}))
