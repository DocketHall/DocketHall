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

"""Publishing policy."""

from __future__ import annotations

import io
import contextlib
import re
import unittest
import uuid
from unittest.mock import MagicMock

import pymupdf
import pytest
from app.saving.ask_first import AskFirst
from app.db import pool
from app.pdf_accessibility.web_page import _clean_companion_body_html, _render_companion_html_page
from app.pdf_accessibility.companions import (
    _problems,
    check_pdf_publish_policy,
    enforce_document_upload_policy,
    enforce_pdf_upload_policy,
    mark_companion_stale_if_changed,
)
from app.pdf.ua import render_pdf_ua
from fastapi import HTTPException

from tests.support.questions import agree
from tests.support.rows import row

VIDEO = "https://www.youtube.com/watch?v=abcdef12345"

VTT = b"WEBVTT\n\n00:00.000 --> 00:02.000\nCall to order.\n"

def _agenda(client, **media):
    body = {"title": f"Meeting {uuid.uuid4().hex[:6]}", "body": "City Council", "meeting_date": "2027-03-01"}
    res = client.post("/api/agendas", json=body)
    assert res.status_code == 201, res.text
    agenda_id = res.json()["id"]
    if media:
        assert client.patch(f"/api/agendas/{agenda_id}", json=media).status_code == 200
    return agenda_id

def _patch(client, agenda_id, **fields):
    return agree(client, "PATCH", f"/api/agendas/{agenda_id}", reason="Emergency meeting", json=fields)

def _finalize(client, agenda_id):
    return _patch(client, agenda_id, status="Finalized Agendas")

class _FakeResult:
    def __init__(self, row):
        self._row = row

    def fetchone(self):
        return self._row


def test_video_needs_reviewed_captions_before_publishing(admin_client, anon_client):
    aid = _agenda(admin_client, media_url=VIDEO, media_type="video")
    res = _finalize(admin_client, aid)
    assert res.status_code == 400 and "captions" in res.json()["detail"]

    res = admin_client.post(f"/api/agendas/{aid}/captions", files={"file": ("m.txt", io.BytesIO(b"hello"), "text/plain")})
    assert res.status_code == 400
    res = admin_client.post(f"/api/agendas/{aid}/captions", files={"file": ("m.vtt", io.BytesIO(VTT), "text/vtt")})
    assert res.status_code == 200, res.text
    assert res.json()["media_captions_name"] == "m.vtt"
    assert _finalize(admin_client, aid).status_code == 400  # uploaded is not reviewed

    assert _patch(admin_client, aid, media_captions_confirmed=True).status_code == 200
    assert _finalize(admin_client, aid).status_code == 200
    assert anon_client.get(f"/api/agendas/public/{aid}").json()["has_captions"] is True
    captions = anon_client.get(f"/api/agendas/public/{aid}/captions.vtt")
    assert captions.status_code == 200 and captions.headers["content-type"].startswith("text/vtt")

    # A ready recording cannot be made unready, and a new one needs its own review.
    assert _patch(admin_client, aid, media_captions_confirmed=False).status_code == 400
    assert _patch(admin_client, aid, media_url=VIDEO + "x").status_code == 400
    assert _patch(admin_client, aid, media_url=VIDEO + "x", media_captions_confirmed=True).status_code == 200
    assert admin_client.get(f"/api/agendas/{aid}").json()["media_captions_name"] == ""


def test_audio_needs_a_transcript(admin_client, anon_client):
    aid = _agenda(admin_client, media_url="https://example.org/m.mp3", media_type="audio")
    assert _patch(admin_client, aid, media_captions_confirmed=True).status_code == 200
    res = _finalize(admin_client, aid)
    assert res.status_code == 400 and "transcript" in res.json()["detail"]
    assert _patch(admin_client, aid, media_transcript="Mayor: welcome.").status_code == 200
    assert _finalize(admin_client, aid).status_code == 200
    assert anon_client.get(f"/api/agendas/public/{aid}").json()["media_transcript"] == "Mayor: welcome."
    row = next(a for a in anon_client.get("/api/agendas/public").json()["items"] if a["id"] == aid)
    assert row["has_transcript"] is True and row["has_captions"] is False


def test_records_published_before_the_rule_stay_editable(admin_client):
    aid = _agenda(admin_client)
    assert _finalize(admin_client, aid).status_code == 200
    from app.db import pool
    from app.tenancy import tenant_context

    with tenant_context("default", "public"), pool.connection() as conn:
        conn.execute("UPDATE agendas SET media_url = %s, media_type = 'video' WHERE id = %s", (VIDEO, aid))
    assert _patch(admin_client, aid, title="Renamed").status_code == 200
    assert _patch(admin_client, aid, media_transcript="Partial").status_code == 200


def test_blog_cover_description(admin_client, anon_client):
    cat = admin_client.post("/api/blog/categories", json={"name": f"Covers {uuid.uuid4().hex[:6]}", "is_public": True}).json()
    res = agree(admin_client, "POST", "/api/blog/posts", json={
        "category_id": cat["id"], "title": "Fair", "body": "Text", "is_published": True, "image_alt": "Fair on 3 May",
    })
    assert res.status_code == 201, res.text
    post = res.json()
    assert post["image_alt"] == "Fair on 3 May" and post["image_decorative"] is False
    public = anon_client.get(f"/api/blog/public/posts/{post['slug']}").json()["post"]
    assert public["image_alt"] == "Fair on 3 May"
    changed = admin_client.patch(f"/api/blog/posts/{post['id']}", json={"image_decorative": True}).json()
    assert changed["image_alt"] == "" and changed["image_decorative"] is True


JARGON = re.compile(r"MarkInfo|StructTreeRoot|/Lang|WCAG|_reason|Strict", re.I)


@pytest.mark.parametrize("role, permission, next_step", [
    ("non_admin_staff", "notices.manage", "ask an administrator"),
    ("council_member", "agendas.submit", "send it to the clerk"),
])
def test_a_refused_pdf_says_what_is_wrong_and_what_to_do(admin_client, role, permission, next_step):
    raw = pymupdf.open()
    raw.new_page().insert_text((60, 80), "Water rates for the coming year.")
    picture = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 60, 80))
    picture.clear_with(200)
    page = raw.new_page()
    page.insert_image(page.rect, pixmap=picture)
    with pool.connection() as conn, pytest.raises(HTTPException) as refused:
        conn.execute("UPDATE pdf_accessibility_settings SET publish_policy = 'strict' WHERE id = 1")
        user = {"role": role, "username": role, "permissions": [permission]}
        enforce_pdf_upload_policy(conn, user, "notice", 0, raw.tobytes(), filename="rates.pdf")
    text = refused.value.detail
    assert refused.value.status_code == 422 and next_step in text
    assert "no tags" in text and "which language" in text and "See page 2." in text
    assert ("publish the content as a web page" in text) == (role != "council_member")
    assert "accessibility checks" in text and not JARGON.search(text)


PIXEL = (
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhWpIqAAAAABJRU5ErkJggg=="
)


@pytest.fixture
def policy(admin_client):
    def use(name):
        assert admin_client.put("/api/pdf/settings", json={"publish_policy": name, "remediation_sla_days": 5}).status_code == 200

    yield use
    use("strict")


def test_what_failed_and_what_strict_does_not_accept_are_named_and_nothing_else():
    checks = [{"id": f"made up {n}", "status": status, "detail": status} for n, status in enumerate(("fail", "warn", "pass"))]
    assert _problems({"checks": checks}) == ["fail"]
    assert _problems({"checks": checks, "strict_blockers": ["made up 1"]}) == ["fail", "warn"]


def test_an_administrator_is_asked_why_a_refused_pdf_must_go_out(admin_client):
    raw = pymupdf.open()
    raw.new_page().insert_text((60, 80), "Water rates for the coming year.")
    with pool.connection() as conn, pytest.raises(AskFirst) as asked:
        conn.execute("UPDATE pdf_accessibility_settings SET publish_policy = 'strict' WHERE id = 1")
        enforce_pdf_upload_policy(conn, {"role": "admin", "username": "admin"}, "notice", 0, raw.tobytes(), filename="rates.pdf")
    question = asked.value.question
    assert "rates.pdf" in question["title"] and question["reason"] and question["danger"]
    assert any("no tags" in line for line in question["because"]) and not JARGON.search(asked.value.detail)


@pytest.mark.parametrize(("reason", "accepted"), [("", False), ("1234567", False), ("12345678", True)])
def test_a_reason_given_beforehand_must_be_as_long_as_any_other(admin_client, reason, accepted):
    raw = pymupdf.open()
    raw.new_page().insert_text((60, 80), "Water rates for the coming year.")
    with pool.connection() as conn:
        conn.execute("UPDATE pdf_accessibility_settings SET publish_policy = 'strict' WHERE id = 1")
        admin = {"role": "admin", "username": "admin"}
        with contextlib.nullcontext() if accepted else pytest.raises(HTTPException):
            assert enforce_pdf_upload_policy(conn, admin, "codification", 0, raw.tobytes(), filename="rates.pdf", reason=reason)["reason"] == "admin_override"


def _enforce(raw, **more):
    with pool.connection() as conn:
        return enforce_pdf_upload_policy(conn, {"role": "clerk", "username": "clerk"}, "record", 0, raw, filename="a.pdf", **more)


@pytest.mark.parametrize("alt, title, words", [
    ("image", "", "no useful description"),
    ("Map of the plow routes", "Fence permit", "does not match the item"),
])
def test_strict_refuses_a_tagged_file_that_hides_content_and_advisory_accepts_it(policy, alt, title, words):
    raw = render_pdf_ua("Snow removal", f'<h1>Snow</h1><p>Enough words to count as text on this page.</p><p><img alt="{alt}" src="{PIXEL}" style="width:200px;height:200px"/></p>')
    policy("strict")
    with pytest.raises(HTTPException) as refused:
        _enforce(raw, expected_title=title)
    assert refused.value.status_code == 422 and words in refused.value.detail
    policy("advisory")
    assert _enforce(raw, expected_title=title)["compliant"]


def test_a_report_without_the_strict_result_never_passes(policy, monkeypatch):
    policy("strict")
    monkeypatch.setattr("app.pdf.check.check_pdf_compliance", lambda *_, **__: {"compliant": True, "checks": [], "score": 100})
    with pytest.raises(HTTPException):
        _enforce(b"%PDF")


def test_a_file_for_a_saved_notice_is_compared_with_its_title(admin_client, policy):
    policy("strict")
    notice = agree(admin_client, "POST", "/api/notices", json={"title": "Fence permit hearing", "body": "Text"}).json()["id"]
    raw = render_pdf_ua("Snow removal contract", "<h1>Snow</h1><p>Enough words to count as text on this page.</p>")
    refused = admin_client.post(f"/api/notices/{notice}/attachment", files={"file": ("a.pdf", raw, "application/pdf")})
    assert refused.status_code == 409 and "does not match the item" in refused.json()["detail"]


def test_an_old_file_type_is_refused_without_offering_an_override(admin_client):
    with pool.connection() as conn, pytest.raises(HTTPException) as refused:
        enforce_document_upload_policy(conn, {"role": "admin"}, "record", 0, b"x", filename="fees.xls")
    assert refused.value.status_code != 409 and ".xlsx" in refused.value.detail


class PublishingPolicyTests(unittest.TestCase):
    def test_mark_stale_also_revokes_archived_exempt(self):
        conn = MagicMock()
        conn.execute.side_effect = [_FakeResult(row(id=1)), _FakeResult(None)]
        changed = mark_companion_stale_if_changed(conn, "record", 42, "newsha256")
        self.assertTrue(changed)
        self.assertEqual(conn.execute.call_count, 2)
        second_sql = conn.execute.call_args_list[1][0][0]
        self.assertIn("UPDATE pdf_triage_status", second_sql)
        self.assertIn("archived_exempt", second_sql)

    def test_publish_policy_advisory_allows_untagged(self):
        conn = MagicMock()
        conn.execute.return_value = _FakeResult(row(publish_policy="advisory", remediation_sla_days=5, updated_by="", updated_at=None))
        res = check_pdf_publish_policy(conn, "record", 1, is_tagged=False)
        self.assertTrue(res["allowed"])

    def test_publish_policy_strict_blocks_non_admin_without_companion_or_exempt(self):
        conn = MagicMock()
        conn.execute.side_effect = [
            _FakeResult(row(publish_policy="strict", remediation_sla_days=5, updated_by="admin", updated_at=None)),
            _FakeResult(None),  # no companion
            _FakeResult(None),  # no triage exempt
        ]
        res = check_pdf_publish_policy(conn, "record", 1, is_tagged=False)
        self.assertFalse(res["allowed"])
        self.assertEqual(res["policy"], "strict")

    def test_publish_policy_strict_refuses_an_untagged_file(self):
        conn = MagicMock()
        conn.execute.side_effect = [
            _FakeResult(row(publish_policy="strict", remediation_sla_days=5, updated_by="admin", updated_at=None)),
            _FakeResult(None),  # no companion
            _FakeResult(None),  # no triage exempt
        ]
        res = check_pdf_publish_policy(conn, "record", 1, is_tagged=False)
        self.assertFalse(res["allowed"])
        self.assertEqual(res["policy"], "strict")

    def test_publish_policy_strict_allows_approved_companion(self):
        conn = MagicMock()
        conn.execute.side_effect = [
            _FakeResult(row(publish_policy="strict", remediation_sla_days=5, updated_by="admin", updated_at=None)),
            _FakeResult(row(status="approved", source_sha256="abc")),
        ]
        res = check_pdf_publish_policy(conn, "notice", 7, is_tagged=False, source_sha256="abc")
        self.assertTrue(res["allowed"])
        self.assertEqual(res["reason"], "companion_approved")

    def test_publish_policy_strict_allows_archived_exempt_with_reason(self):
        conn = MagicMock()
        conn.execute.side_effect = [
            _FakeResult(row(publish_policy="strict", remediation_sla_days=5, updated_by="admin", updated_at=None)),
            _FakeResult(None),
            _FakeResult(row(triage_status="archived_exempt", exempt_reason="Historical pre-deadline reference", source_sha256="abc")),
        ]
        res = check_pdf_publish_policy(conn, "record", 9, is_tagged=False, source_sha256="abc")
        self.assertTrue(res["allowed"])
        self.assertEqual(res["reason"], "archived_exempt")

    def test_clean_companion_body_html_dedupes_h1_and_builds_lists(self):
        raw = (
            '<article class="accessible-pdf-doc">'
            '<h1>Fall Meeting — Packet</h1>'
            '<section><h2>Page 1</h2>'
            '<p>Agenda:<br />▪<br />Call to Order<br />▪<br />Old Business<br />o<br />Minutes<br />Email<br />:<br />Done</p>'
            '</section></article>'
        )
        cleaned = _clean_companion_body_html(raw, "Fall Meeting — Packet")
        self.assertNotIn("<h1>", cleaned)
        self.assertNotIn("<article", cleaned)
        self.assertIn("<ul>", cleaned)
        self.assertIn("<li>Call to Order", cleaned)
        self.assertIn("<li>Minutes</li>", cleaned)
        self.assertNotIn("Email<br />:", cleaned)

    def test_wrapped_list_continuation_stays_inside_single_list(self):
        raw = (
            "<section><h2>Page 1</h2>"
            "<p>Items:<br />"
            "▪<br />New Business<br />"
            "o<br />2024 dock application review (Ash, Birch, Elm,<br />Dellwood)<br />"
            "o<br />Boat Slip Assignments<br />"
            "▪<br />Adjourn<br />"
            "Board of Directors:<br />Jane Doe - President</p></section>"
        )
        cleaned = _clean_companion_body_html(raw, "Packet")
        self.assertIn("<li>2024 dock application review (Ash, Birch, Elm, Dellwood)</li>", cleaned)
        self.assertNotIn("<p>Dellwood)</p>", cleaned)
        self.assertEqual(cleaned.count("<ul>"), 2)  # 1 outer + 1 nested
        self.assertNotIn("<li>\n<ul>", cleaned)
        self.assertIn("<p>Board of Directors:<br />Jane Doe - President</p>", cleaned)

    def test_orphan_sub_bullet_does_not_create_empty_outer_li(self):
        raw = "<p>o<br />First item<br />o<br />Second item</p>"
        cleaned = _clean_companion_body_html(raw, "Doc")
        self.assertEqual(cleaned.count("<ul>"), 1)
        self.assertIn("<li>First item</li>", cleaned)
        self.assertIn("<li>Second item</li>", cleaned)
        self.assertNotIn("<li>\n<ul>", cleaned)

    def test_render_companion_html_page_wcag_basics_and_sanitization(self):
        page = _render_companion_html_page({
            "language": "en-US",
            "title": "Test Packet",
            "html_content": '<article><h1>Test Packet</h1><section><h2>Page 1</h2><p>Hello<script>alert(1)</script></p></section></article>',
            "source_page_count": 1,
            "used_ocr": True,
            "reviewed_at": "2026-12-20T00:00:00Z",
            "is_archived_exempt": True,
            "archived_label": "Archived reference document",
        })
        self.assertIn('<html lang="en-US">', page)
        self.assertIn('<title>Test Packet</title>', page)
        self.assertIn('href="#companion-content"', page)
        self.assertIn('<main id="companion-content">', page)
        self.assertEqual(page.count("<h1>"), 1)
        self.assertEqual(page.count("<article"), 1)
        self.assertIn("Archived reference document", page)
        self.assertNotIn("<script", page)
