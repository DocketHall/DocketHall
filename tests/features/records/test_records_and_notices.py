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

"""Records and notices."""

from __future__ import annotations

import asyncio
import io
import unittest
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, UTC
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

import pytest
from app.modules.records import document_routes, files, request_routes
from app.modules.records import documents, models, requests
from fastapi import HTTPException
from pydantic import ValidationError

from tests.support.payments import sql
from tests.support.pdf_files import small_pdf
from tests.support.questions import agree
from tests.support.rows import row


def _viewer(api_app):
    """A user who may view internal records but not manage them."""
    from app.db import pool
    from fastapi.testclient import TestClient

    name = f"viewer_{uuid.uuid4().hex[:8]}"
    client = TestClient(api_app, headers={"X-Requested-With": "test"})
    client.post("/api/register", json={"first_name": "Pat", "username": name, "email": f"{name}@example.com", "password": "TestPassword123!"})
    with pool.connection() as conn:
        conn.execute(
            "UPDATE users SET role = 'non_admin_staff', permissions = '[\"records.view\"]'::jsonb WHERE username = %s", (name,)
        )
    return client

@pytest.fixture()
def sent_emails(monkeypatch):
    sent = []
    monkeypatch.setattr(
        "app.mail.send_direct_email",
        lambda to, subject, body, **kw: sent.append({"to": to, "subject": subject, "body": body, **kw}),
    )
    return sent

def _foia(anon_client):
    res = anon_client.post(
        "/api/records/requests/public",
        json={"requester_name": "Sam", "requester_email": "sam@example.com", "subject": "Paving bids"},
    )
    assert res.status_code == 201, res.text
    return res.json()["request_number"]

def _notice(admin_client, **extra):
    res = agree(admin_client, "POST", "/api/notices", json={"title": f"Bid {uuid.uuid4().hex[:6]}", "category": "bid", **extra})
    assert res.status_code == 201, res.text
    return res.json()

class _FakeUpload:
    def __init__(self, filename: str, data: bytes):
        self.filename = filename
        self._buf = io.BytesIO(data)

    async def read(self, n: int = -1) -> bytes:
        return self._buf.read(n)

class _FakeResult:
    def __init__(self, rows=None):
        self._rows = list(rows or [])

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

class _FakeConn:
    def __init__(self, responses=None):
        self._responses = list(responses or [])
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((str(query), params))
        if self._responses:
            return _FakeResult(self._responses.pop(0))
        return _FakeResult([])

    @contextmanager
    def transaction(self):
        yield


def test_foia_created_at_and_whitespace_fulfilled(admin_client):
    res = admin_client.post(
        "/api/records/requests/public",
        json={
            "requester_name": "Alex Tester",
            "requester_email": "alex@example.com",
            "subject": "Checklist FOIA Test",
            "description": "Testing created_at and fulfilled_at",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["created_at"] is not None

    reqs = admin_client.get("/api/records/requests", params={"q": data["request_number"]}).json()
    req_id = reqs[0]["id"]
    try:
        upd = admin_client.patch(f"/api/records/requests/{req_id}", json={"status": "  FULFILLED  ", "response_notes": "No matching records."})
        assert upd.status_code == 200
        assert upd.json()["status"] == "fulfilled"
        assert upd.json()["fulfilled_at"] is not None
    finally:
        agree(admin_client, "DELETE", f"/api/records/requests/{req_id}")


def test_scheduled_notice_and_agenda_auto_publishing(admin_client):
    """Scheduled notices and agendas with past publish timestamps auto-publish when runner runs."""
    from app.modules.communications import notices
    from app.modules.agendas import publishing

    past_iso = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()

    # 1. Draft notice with past publish_at
    n = agree(admin_client, "POST",
        "/api/notices",
        json={
            "title": "Scheduled Water Main Notice",
            "category": "public_notice",
            "summary": "Scheduled maintenance.",
            "publish_at": past_iso,
            "is_published": False,
        },
    )
    assert n.status_code == 201, n.text
    nid = n.json()["id"]
    assert n.json()["is_published"] is False

    pub_n = notices.run_scheduled_publishing()
    assert pub_n >= 1
    n_list = admin_client.get("/api/notices/public").json()
    assert any(item["id"] == nid for item in n_list)

    # 2. Draft agenda with past scheduled_publish_at
    ag = admin_client.post(
        "/api/agendas",
        json={"title": "Scheduled Auto-Publish Agenda", "body": "City Council", "meeting_date": "2026-12-20"},
    )
    assert ag.status_code == 201
    aid = ag.json()["id"]
    upd = agree(admin_client, "PATCH", f"/api/agendas/{aid}", json={"scheduled_publish_at": past_iso})
    assert upd.status_code == 200

    pub_a = publishing.run_scheduled_publishing()
    assert pub_a >= 1
    loaded = admin_client.get(f"/api/agendas/{aid}").json()
    assert loaded["finalized_at"] is not None


def test_record_notes_reach_the_editor_and_survive_other_edits(admin_client, anon_client, api_app):
    title = f"Lease {uuid.uuid4().hex[:8]}"
    rec = agree(admin_client, "POST", "/api/records", json={"title": title, "notes": "Internal only", "is_public": True}).json()
    listed = admin_client.get("/api/records", params={"q": title}).json()["items"][0]
    assert listed["notes"] == "Internal only"
    assert admin_client.get(f"/api/records/{rec['id']}").json()["notes"] == "Internal only"
    patched = admin_client.patch(f"/api/records/{rec['id']}", json={"tags": "lease"})
    assert patched.json()["notes"] == "Internal only"

    viewer = _viewer(api_app)
    for body in (
        viewer.get("/api/records", params={"q": title}),
        viewer.get(f"/api/records/{rec['id']}"),
        anon_client.get("/api/records/public", params={"q": title}),
    ):
        assert body.status_code == 200, body.text
        assert title in body.text
        assert "Internal only" not in body.text


def test_requester_is_emailed_once_when_the_packet_is_ready(admin_client, anon_client, sent_emails):
    number = _foia(anon_client)
    rid = admin_client.get("/api/records/requests", params={"q": number}).json()[0]["id"]
    sent_emails.clear()  # the note that the request arrived is not what is counted here
    for _ in range(2):
        res = agree(admin_client, "POST",
            f"/api/records/requests/{rid}/fulfillment-file", files={"file": ("packet.txt", b"records", "text/plain")}
        )
        assert res.status_code == 200, res.text
        assert res.json()["status"] == "ready"
    assert len(sent_emails) == 1
    assert sent_emails[0]["to"] == ["sam@example.com"]
    assert number in sent_emails[0]["subject"]


def test_staff_open_the_packet_whatever_its_status(admin_client, anon_client, applicant_client, api_app):
    number = _foia(anon_client)
    rid = admin_client.get("/api/records/requests", params={"q": number}).json()[0]["id"]
    url = f"/api/records/requests/{rid}/fulfillment-file"
    assert admin_client.get(url).status_code == 404
    admin_client.post(url, files={"file": ("packet.txt", b"records", "text/plain")})
    admin_client.patch(f"/api/records/requests/{rid}", json={"status": "in_review"})
    assert anon_client.get(f"/api/records/requests/public-download/{number}").status_code == 404
    res = admin_client.get(url)
    assert res.status_code == 200
    assert res.content == b"records"
    assert anon_client.get(url).status_code == 401
    assert applicant_client.get(url).status_code == 403
    # Someone who may only read contracts does not see who asked for what.
    viewer = _viewer(api_app)
    assert viewer.get(url).status_code == 403
    assert viewer.get("/api/records/requests").status_code == 403


def test_new_foia_request_email_opens_that_request(anon_client, monkeypatch):
    from app.db import pool

    links = []
    monkeypatch.setattr(
        "app.mail.send_notification_email", lambda *a, link_path="", **kw: links.append(link_path)
    )
    _foia(anon_client)
    with pool.connection() as conn:
        newest = conn.execute("SELECT max(id) FROM public_records_requests").fetchone()[0]
    assert links == [f"/app#records-repo/foia?edit=request-{newest}"]


@pytest.mark.parametrize("new_url", ["", "https://example.com/other.pdf"])
def test_removing_an_attachment_stops_serving_the_file(admin_client, anon_client, new_url):
    from app.db import pool

    n = _notice(admin_client)
    up = admin_client.post(f"/api/notices/{n['id']}/attachment", files={"file": ("specs.txt", b"specs", "text/plain")})
    assert up.status_code == 200, up.text
    public = f"/api/notices/public/{n['id']}/attachment"
    admin_client.patch(f"/api/notices/{n['id']}", json={"title": "Renamed"})
    admin_client.patch(f"/api/notices/{n['id']}", json={"attachment_url": up.json()["attachment_url"]})
    assert anon_client.get(public).status_code == 200
    assert agree(admin_client, "PATCH", f"/api/notices/{n['id']}", json={"attachment_url": new_url}).status_code == 200
    assert anon_client.get(public).status_code == 404
    with pool.connection() as conn:
        assert conn.execute("SELECT attachment_key FROM city_notices WHERE id = %s", (n["id"],)).fetchone()[0] == ""


# At any moment it is a later day in the second than in the first.
WEST, EAST = "Etc/GMT+12", "Pacific/Kiritimati"


def _city_in(zone):
    sql("UPDATE site_settings SET city_timezone = %s WHERE id = 1", zone)


@pytest.fixture()
def today_in_the_west():
    before = sql("SELECT city_timezone FROM site_settings WHERE id = 1")[0]
    _city_in(WEST)
    yield datetime.now(ZoneInfo(WEST)).date()
    _city_in(before)


def test_deadline_day_follows_the_city_clock(admin_client, anon_client, today_in_the_west):
    """At 7 PM Central the UTC date is already tomorrow; a bid due today is still open."""
    due = today_in_the_west.isoformat()
    n = _notice(admin_client, deadline_at=due, expires_at=due)
    respond = f"/api/notices/public/{n['id']}/respond"
    vendor = {"applicant_name": "Vendor", "applicant_phone": "555-010-0100"}

    def listed():
        return n["id"] in [x["id"] for x in anon_client.get("/api/notices/public").json()]

    assert anon_client.post(respond, json=vendor).status_code == 201
    assert listed()
    _city_in(EAST)
    assert anon_client.post(respond, json=vendor).status_code == 404
    assert not listed()
    admin_client.patch(f"/api/notices/{n['id']}", json={"expires_at": ""})
    late = anon_client.post(respond, json=vendor)
    assert late.status_code == 400
    assert "deadline" in late.json()["detail"]


def test_one_notice_can_be_opened_by_staff_only(admin_client, anon_client):
    n = _notice(admin_client, is_published=False)
    assert admin_client.get(f"/api/notices/{n['id']}").json()["title"] == n["title"]
    assert anon_client.get(f"/api/notices/{n['id']}").status_code == 401
    assert admin_client.get("/api/notices/99999999").status_code == 404
    page = admin_client.get("/api/notices", params={"limit": 1, "offset": 1}).json()
    assert len(page) <= 1


@pytest.mark.parametrize("name", ["new.txt", "new.docx"])
def test_replacing_a_notice_pdf_retires_its_accessible_copy(admin_client, anon_client, name):
    import io
    import zipfile

    from app.db import pool

    n = _notice(admin_client)
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO accessible_html_companions (source_type, source_id, title, html_content, status, source_sha256) "
            "VALUES ('notice', %s, 'Old copy', '<p>Old text</p>', 'approved', 'old')",
            (n["id"],),
        )
    public = f"/api/pdf/public/companions/notice/{n['id']}"
    assert anon_client.get(public).status_code == 200
    data = b"replacement"
    if name.endswith(".docx"):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("[Content_Types].xml", "<Types/>")
            z.writestr("word/document.xml", "<w:document/>")
        data = buf.getvalue()
    up = agree(
        admin_client, "POST",
        f"/api/notices/{n['id']}/attachment",
        files={"file": (name, data, "application/octet-stream")},
        reason="Stand-in file for this test",
    )
    assert up.status_code == 200, up.text
    assert anon_client.get(public).status_code == 404


def test_record_expiry_follows_the_city_clock(admin_client, anon_client, today_in_the_west):
    day = today_in_the_west
    title = f"Permit {uuid.uuid4().hex[:8]}"
    rec = agree(
        admin_client, "POST", "/api/records",
        json={
            "title": title, "is_public": True, "auto_unpublish_on_expire": True,
            "expiration_date": day.isoformat(), "renewal_notice_days": 0,
        },
    ).json()
    up = admin_client.post(f"/api/records/{rec['id']}/files", files={"file": ("p.txt", b"text", "text/plain")})
    download = f"/api/records/public/files/{up.json()['files'][0]['id']}/download"

    def view():
        expiring = admin_client.get("/api/records", params={"q": title, "expiring_only": True}).json()["items"]
        return (
            title in anon_client.get("/api/records/public", params={"q": title}).text,
            anon_client.get(download).status_code,
            admin_client.get(f"/api/records/{rec['id']}").json()["expiry_flag"],
            len(expiring),
        )

    assert view() == (True, 200, "expiring_soon", 1)
    _city_in(EAST)
    assert view() == (False, 404, "expired", 1)
    _city_in(WEST)
    sql("UPDATE repository_documents SET expiration_date = %s WHERE id = %s", (day + timedelta(days=1)).isoformat(), rec["id"])
    assert view() == (True, 200, "", 0)


def test_notice_pdf_upload_rejects_invalid_magic_bytes(admin_client):
    created = agree(admin_client, "POST",
        "/api/notices",
        json={"title": f"Notice {uuid.uuid4().hex[:6]}", "category": "news", "is_published": True},
    )
    assert created.status_code == 201, created.text
    notice_id = created.json()["id"]

    # Spoofed .pdf extension with non-PDF bytes must be rejected
    bad = admin_client.post(
        f"/api/notices/{notice_id}/attachment",
        files={"file": ("spoofed.pdf", b"<html><script>alert(1)</script></html>", "application/pdf")},
    )
    assert bad.status_code == 400, bad.text

    # Valid PDF succeeds with an administrator's reason (strict policy is default)
    import io

    from pypdf import PdfWriter

    buf = io.BytesIO()
    w = PdfWriter()
    w.add_blank_page(width=612, height=792)
    w.write(buf)
    good = agree(
        admin_client, "POST",
        f"/api/notices/{notice_id}/attachment",
        files={"file": ("real.pdf", buf.getvalue(), "application/pdf")},
        reason="Magic-bytes test fixture upload",
    )
    assert good.status_code == 200, good.text


class RecordsAndNoticesTests(unittest.TestCase):
    def test_records_document_validation_allows_valid_zip_and_rejects_spoofs(self) -> None:
        from app.storage import (
            COMPLAINT_FILE,
            RECORD_FILE,
            validate_document_upload,
        )

        self.assertEqual(
            validate_document_upload(
                "foia_bundle.zip", b"PK\x03\x04\x14\x00\x00\x00", kind=RECORD_FILE
            ),
            "application/zip",
        )
        self.assertEqual(
            validate_document_upload(
                "empty.zip", b"PK\x05\x06" + b"\x00" * 18, kind=RECORD_FILE
            ),
            "application/zip",
        )

        # ZIP is rejected for default document set (e.g. contractor COI uploads)
        with self.assertRaises(HTTPException) as ctx_zip_default:
            validate_document_upload(
                "coi.zip", b"PK\x03\x04\x14\x00\x00\x00", kind=COMPLAINT_FILE
            )
        self.assertEqual(ctx_zip_default.exception.status_code, 400)

        # Spoofed ZIP and dangerous file types rejected even for records allowlist
        for bad_name, payload in (
            ("fake.zip", b"<html><script>alert(1)</script></html>"),
            ("evil.html", b"<html><body>xss</body></html>"),
            ("vector.svg", b"<svg xmlns='http://www.w3.org/2000/svg'></svg>"),
            ("installer.exe", b"MZ\x90\x00\x03\x00"),
            ("script.js", b"alert(1)"),
        ):
            with self.assertRaises(HTTPException) as ctx:
                validate_document_upload(
                    bad_name, payload, kind=RECORD_FILE
                )
            self.assertEqual(ctx.exception.status_code, 400, f"Expected 400 for {bad_name}")

    def test_an_expiration_date_in_another_form_is_refused(self):
        from fastapi import HTTPException

        with self.assertRaises(HTTPException) as ctx:
            documents.optional_iso_date("2025-13-01", "expiration_date")
        self.assertEqual(ctx.exception.status_code, 400)

    def test_upload_record_file_cleans_up_storage_when_db_insert_fails(self):
        import asyncio

        fake_storage = MagicMock()
        fake_conn = MagicMock()
        fake_conn.execute.side_effect = RuntimeError("db failure")

        @contextmanager
        def _fake_pool():
            yield fake_conn

        fake_file = MagicMock()
        fake_file.filename = "doc.pdf"

        async def _fake_read(n=-1):
            return b"%PDF-1.4\n%%EOF"

        fake_file.read = _fake_read

        with (
            patch.object(document_routes, "require_not_demo_mode"),
            patch.object(files, "get_record_or_404", return_value={"id": 1}),
            patch.object(files, "validate_document_upload", return_value="application/pdf"),
            patch.object(files, "document_storage", return_value=fake_storage),
            patch.object(files, "document_bucket", return_value="bucket"),
            patch.object(files.pool, "connection", side_effect=_fake_pool),
            patch("app.pdf_accessibility.companions.enforce_pdf_upload_policy"),
        ):
            with self.assertRaises(RuntimeError):
                asyncio.run(document_routes.upload_record_file(1, fake_file, title="", user={"username": "staff"}))
            self.assertEqual(fake_storage.remove_object.call_count, 1)

    def test_upload_record_file_cleans_up_when_parent_deleted_before_for_share(self):
        from fastapi import HTTPException

        class _VanishedParentConn:
            @contextmanager
            def transaction(self):
                yield self

            def execute(self, q, params=None):
                res = MagicMock()
                if "FOR SHARE" in str(q):
                    res.fetchone.return_value = None
                return res

        @contextmanager
        def _fake_pool():
            yield _VanishedParentConn()

        removed = []
        rec_storage = MagicMock()
        rec_storage.remove_object.side_effect = lambda bkt, key: removed.append(key)
        with patch.object(document_routes, "require_not_demo_mode"), patch.object(
            files, "get_record_or_404", return_value={"id": 11}
        ), patch.object(files.pool, "connection", side_effect=_fake_pool), patch.object(
            files, "document_storage", return_value=rec_storage
        ), patch.object(files, "document_bucket", return_value="bkt"), patch(
            "app.pdf_accessibility.companions.enforce_pdf_upload_policy"
        ):
            with self.assertRaises(HTTPException) as ctx:
                asyncio.run(
                    document_routes.upload_record_file(
                        doc_id=11,
                        file=_FakeUpload("doc.pdf", small_pdf()),
                        title="Doc",
                        user={"username": "admin"},
                    )
                )
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(len(removed), 1)
        self.assertIn("records/11/", removed[0])

    def test_renewal_notice_days_bounded_and_hydrate_handles_overflow(self):
        with self.assertRaises(ValidationError):
            models.RecordCreateIn(title="Contract", renewal_notice_days=5000000)
        with self.assertRaises(ValidationError):
            models.RecordPatchIn(renewal_notice_days=5000000)

        now = datetime.now(UTC)
        conn = _FakeConn([[]])  # repository_files query
        rows = [row(id=1, doc_number="REC-1", category="Resolution", title="Overflow Row", counterparty="", effective_date="", expiration_date="2026-12-31", renewal_notice_days=999999999, status="active", tags="", notes="", is_public=False, created_by="admin", created_at=now, updated_at=now, auto_unpublish_on_expire=False)]
        out = documents.record_answers(conn, rows)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["expiry_flag"], "")

    def test_records_write_endpoints_enforce_demo_mode(self):
        user = {"username": "demo"}
        refuse = HTTPException(status_code=403, detail="demo")
        with (
            patch.object(documents, "require_not_demo_mode", side_effect=refuse),
            patch.object(requests, "require_not_demo_mode", side_effect=refuse),
        ):
            with self.assertRaises(HTTPException) as c1:
                document_routes.create_record(models.RecordCreateIn(title="T"), user)
            self.assertEqual(c1.exception.status_code, 403)
            with self.assertRaises(HTTPException) as c2:
                document_routes.update_record(1, models.RecordPatchIn(title="T"), user)
            self.assertEqual(c2.exception.status_code, 403)
            with self.assertRaises(HTTPException) as c3:
                request_routes.update_foia_request(1, models.FoiaRequestPatch(status="in_review"), user)
            self.assertEqual(c3.exception.status_code, 403)


def test_a_phone_number_on_a_response_must_be_one(admin_client, anon_client):
    respond = f"/api/notices/public/{_notice(admin_client)['id']}/respond"
    refused = anon_client.post(respond, json={"applicant_name": "Vendor", "applicant_phone": "call me"})
    assert (refused.status_code, refused.json()["detail"][0]["loc"]) == (422, ["body", "applicant_phone"])
    assert anon_client.post(respond, json={"applicant_name": "Vendor", "applicant_phone": "555-010-0100"}).status_code == 201
    assert anon_client.post(respond, json={"applicant_name": "Vendor", "applicant_email": "vendor@example.org"}).status_code == 201
    unreachable = anon_client.post(respond, json={"applicant_name": "Vendor", "applicant_email": " "})
    assert unreachable.status_code == 400
    assert [part["loc"][-1] for part in unreachable.json()["detail"]] == ["applicant_email", "applicant_phone"]
