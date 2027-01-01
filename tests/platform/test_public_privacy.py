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

"""Public privacy."""

from __future__ import annotations

import string
import uuid

import pytest
from app.payments import stripe_api
from app.db import pool

from tests.support.accounts import choose_own_password
from tests.support.agendas import COMING, HELD, finalize, make_agenda, patch_agenda
from tests.support.rows import row


def _sql(query, *params):
    with pool.connection() as conn:
        cur = conn.execute(query, params)
        return cur.fetchall() if cur.description else []

# ------------------------------------------------------------------ comment authors
def _comment(client, agenda_id, **fields):
    return client.post(f"/api/agendas/public/{agenda_id}/comments", json={"body": "Please fix the road.", **fields})

@pytest.fixture()
def clerk_client(admin_client, api_app):
    """A staff member who manages agendas but is not an administrator."""
    from fastapi.testclient import TestClient

    name = f"clerk_{uuid.uuid4().hex[:8]}"
    made = admin_client.post(
        "/api/users",
        json={"username": name, "role": "admin_staff", "email": f"{name}@city.example", "permissions": ["agendas.manage"]},
    )
    assert made.status_code == 201, made.text
    client = TestClient(api_app, headers={"X-Requested-With": "test"})
    choose_own_password(client, name, made.json()["generated_password"])
    return client


@pytest.mark.parametrize("cache_control,initial_vary,expected_vary", [
    ("public, max-age=60", None, "Host"),
    ("public, max-age=60", "Accept-Encoding", "Accept-Encoding, Host"),
    ("public, max-age=60", "Host", "Host"),
    ("private, no-store", None, None),
])
def test_public_cache_headers_always_vary_by_host(cache_control, initial_vary, expected_vary):
    from starlette.requests import Request
    from starlette.responses import Response

    from app.middleware.request_log import _add_cache_headers

    req = Request({"type": "http", "method": "GET", "path": "/api/example", "headers": []})
    resp = Response(content=b"ok", headers={"Cache-Control": cache_control})
    if initial_vary is not None:
        resp.headers["Vary"] = initial_vary
    _add_cache_headers(req, resp)
    assert resp.headers.get("vary") == expected_vary


def test_commenter_chooses_the_public_name_and_staff_see_the_account(admin_client, applicant_client):
    agenda = make_agenda(admin_client, "Item", meeting_date=COMING)
    finalize(admin_client, agenda["id"])
    username = applicant_client.get("/api/me").json()["username"]
    res = _comment(applicant_client, agenda["id"], author_name="Pat Q. Resident-Smith")
    assert res.status_code == 201, res.text
    assert res.json()["author_name"] == "Pat Q. Resident-Smith"
    stored = _sql(
        "SELECT u.username FROM agenda_public_comments c JOIN users u ON u.id = c.author_user_id WHERE c.agenda_id = %s", agenda["id"]
    )
    assert stored == [(username,)]
    staff = admin_client.get(f"/api/agendas/{agenda['id']}/comments").json()
    assert staff[0]["author_username"] == username


def test_comment_name_cannot_claim_office_or_be_an_email(admin_client, applicant_client):
    agenda = make_agenda(admin_client, "Item", meeting_date=COMING)
    finalize(admin_client, agenda["id"])
    staff_name = f"Robin Q{uuid.uuid4().hex[:6].translate(str.maketrans('0123456789', 'ghijklmnop'))}"
    member_name = f"{staff_name}son"
    _sql(
        "INSERT INTO city_directory_entries (name, department) VALUES (%s, 'Parks')", staff_name
    )
    _sql("INSERT INTO city_board_members (board_name, member_name, is_public) VALUES ('Planning', %s, FALSE)", member_name)
    for name in ("Mayor Smith", "City Council", "Admin", "pat@example.com", staff_name, staff_name.upper(), member_name, "P\u0430t Smith"):
        res = _comment(applicant_client, agenda["id"], author_name=name)
        assert res.status_code == 400, f"{name}: {res.text}"


def test_earlier_comments_never_show_an_email_address(admin_client, anon_client, applicant_client):
    agenda = make_agenda(admin_client, "Item", meeting_date=COMING)
    finalize(admin_client, agenda["id"])
    assert _comment(applicant_client, agenda["id"], author_name="Pat Doe").status_code == 201
    _sql(
        "UPDATE agenda_public_comments SET author_name = 'old.row@example.com', status = 'approved' WHERE agenda_id = %s",
        agenda["id"],
    )
    res = anon_client.get(f"/api/agendas/public/{agenda['id']}")
    assert res.status_code == 200, res.text
    assert "Please fix the road." in res.text
    assert "old.row@example.com" not in res.text


# ------------------------------------------------------------------ speakers
def test_cancelled_speakers_free_their_place_and_one_connection_is_limited(admin_client, anon_client, monkeypatch):
    from app.modules.agendas import live_meeting as board

    agenda = make_agenda(admin_client, "Item", meeting_date=COMING)
    finalize(admin_client, agenda["id"])
    url = f"/api/agendas/public/{agenda['id']}/speakers"
    monkeypatch.setattr(board, "MAX_PUBLIC_SPEAKERS_PER_AGENDA", 3)
    monkeypatch.setattr(board, "MAX_PUBLIC_SPEAKERS_PER_CLIENT", 2)
    monkeypatch.setattr(board, "MAX_PUBLIC_SPEAKERS_PER_CLIENT_WHEN_FULL", 1)
    monkeypatch.setattr(board, "get_client_ip", lambda request: "198.51.100.7")

    people = iter(string.ascii_uppercase)  # one person signs up only once

    def sign_up():
        return anon_client.post(url, json={"speaker_name": f"Pat {next(people)} Doe", "phone": "555-0100", "stance": "neutral"})

    ids = [sign_up().json()["id"] for _ in range(2)]
    assert sign_up().status_code == 429
    for speaker_id in ids:
        assert admin_client.patch(f"/api/agendas/{agenda['id']}/speakers/{speaker_id}", json={"status": "cancelled"}).status_code == 200
    assert [sign_up().status_code for _ in range(3)] == [201, 201, 429]
    monkeypatch.setattr(board, "get_client_ip", lambda request: "198.51.100.8")
    assert [sign_up().status_code for _ in range(2)] == [201, 429]
    assert not _sql("SELECT 1 FROM agenda_speakers WHERE client_key LIKE '%%198.51%%' OR client_key = '' AND agenda_id = %s", agenda["id"])


# ------------------------------------------------------------------ approved minutes
def test_only_administrators_change_items_behind_approved_minutes(admin_client, clerk_client):
    agenda = make_agenda(admin_client, "First", "Second", meeting_date=COMING)
    aid, (first, second) = agenda["id"], [i["id"] for i in agenda["items"]]
    assert clerk_client.patch(f"/api/agendas/{aid}/items/{first}", json={"title": "Renamed"}).status_code == 200
    patch_agenda(admin_client, aid, meeting_date=HELD, minutes_status="approved")

    base = f"/api/agendas/{aid}"
    refused = {
        "edit": clerk_client.patch(f"{base}/items/{first}", json={"title": "Changed"}),
        "result": clerk_client.patch(f"{base}/items/{first}", json={"minutes_vote": "0-5"}),
        "add": clerk_client.post(f"{base}/items", json={"title": "Late", "section": "New Business"}),
        "delete": clerk_client.delete(f"{base}/items/{second}"),
        "heading": clerk_client.patch(base, json={"title": "Another meeting"}),
    }
    assert {k: r.status_code for k, r in refused.items()} == dict.fromkeys(refused, 403)
    after = admin_client.get(base).json()
    assert [i["title"] for i in after["items"]] == ["Renamed", "Second"]
    assert clerk_client.patch(f"{base}/items/{first}", json={"video_timestamp": "00:05:00"}).status_code == 200
    assert admin_client.patch(f"{base}/items/{first}", json={"title": "Corrected"}).status_code == 200


# ------------------------------------------------------------------ public performance page
def test_performance_page_groups_typed_text_under_known_names(admin_client, anon_client):
    from app.search import _build_performance_metrics

    typed = f"Pat Doe 555-0100 {uuid.uuid4().hex[:6]}"
    dept = f"Parks {uuid.uuid4().hex[:6]}"
    _sql("INSERT INTO city_directory_entries (name, department, is_public) VALUES ('Lee', %s, TRUE)", dept)
    for value in (typed, dept.upper()):
        res = anon_client.post(
            "/api/records/requests/public",
            json={"requester_name": "A", "requester_email": "a@example.com", "subject": "Copies", "description": "Copies please", "department": value},
        )
        assert res.status_code == 201, res.text
    res = anon_client.post(
        "/api/complaints/public", json={"conduct_description": "Tall grass", "ordinance_section": typed}
    )
    assert res.status_code == 200, res.text
    text = str(_build_performance_metrics())
    assert typed not in text
    assert dept in text and dept.upper() not in text
    assert "Other" in text


def test_blog_comments_never_show_an_email_address():
    from app.modules.communications.blog.helpers import row_to_public_comment

    def comment(author_name):
        return row(id=1, post_id=2, author_name=author_name, body="Hi", created_at=None)

    assert row_to_public_comment(comment("old.row@example.com"))["author_name"] == "Resident"
    assert row_to_public_comment(comment("Pat Doe"))["author_name"] == "Pat Doe"


def test_forged_origins_addresses_files_and_payments_are_refused(admin_client, anon_client, monkeypatch):
    """Verify Origin:null CSRF, nested tenant prefix stripping, AI tool RBAC, complaint upload token, and IP spoofing."""
    from types import SimpleNamespace

    from app import ai_assistant, tenancy
    from app.limits import rate_limit

    # 1. Origin: null must be rejected on state-changing requests
    null_origin = admin_client.post("/api/agendas", json={"title": "Blocked"}, headers={"Origin": "null"})
    assert null_origin.status_code == 403

    # 2. Nested tenants/<slug>/ prefixes must all be stripped
    assert tenancy.strip_tenant_prefix("tenants/x/tenants/victim/doc.pdf") == "doc.pdf"

    # 3. agendas.submit role must not be allowed to directly call add_agenda_item
    submitter = {"username": "council", "role": "council_member", "permissions": ["agendas.submit"]}
    assert ai_assistant.check_tool_access("add_agenda_item", submitter) is not None

    # 4. get_client_ip ignores X-Forwarded-For from untrusted peer
    fake_req = SimpleNamespace(
        client=SimpleNamespace(host="203.0.113.9"),
        headers={"x-forwarded-for": "1.2.3.4"},
    )
    assert rate_limit.get_client_ip(fake_req) == "203.0.113.9"

    # 5. Stripe verify-session rejects path-traversal session_id & cross-tenant metadata
    monkeypatch.setattr(stripe_api, "get_active_stripe_secrets", lambda: ("sk_test_123", "whsec_123", "usd"))
    bad_sid = anon_client.post("/api/payments/verify-session", json={"session_id": "cs_test_1/../../other"})
    assert bad_sid.status_code == 400
    monkeypatch.setattr(
        stripe_api,
        "stripe_request",
        lambda *_a, **_kw: {"payment_status": "paid", "metadata": {"tenant_slug": "othercity", "item_type": "permit", "item_id": "1"}},
    )
    cross_tenant = anon_client.post("/api/payments/verify-session", json={"session_id": "cs_test_valid123"})
    assert cross_tenant.status_code == 403

    # 6. Public complaint upload requires the signed upload_token
    created = anon_client.post(
        "/api/complaints/public",
        json={"conduct_description": "Broken streetlight on Oak St", "is_anonymous": True},
    )
    assert created.status_code == 200, created.text
    cid = created.json()["id"]
    tok = created.json().get("upload_token", "")
    assert tok

    no_tok = anon_client.post(
        f"/api/complaints/{cid}/documents",
        files={"file": ("evidence.txt", b"hello", "text/plain")},
    )
    assert no_tok.status_code == 403

    with_tok = anon_client.post(
        f"/api/complaints/{cid}/documents",
        data={"upload_token": tok},
        files={"file": ("evidence.txt", b"hello", "text/plain")},
    )
    assert with_tok.status_code == 200, with_tok.text
