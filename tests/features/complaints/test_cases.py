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

"""Cases."""

from __future__ import annotations

import asyncio
import io
import math
import unittest
import uuid
from contextlib import contextmanager
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError
from tests.support.complaints import start_work
from tests.support.modules import leave_out, switch_off
from tests.support.payments import sql
from tests.support.questions import agree
from tests.support.rows import row

SECRET = "Private sentence from the complainant"

def _file(client, path="/api/complaints/public", **extra):
    body = {"conduct_description": f"Tall grass {uuid.uuid4().hex[:6]}", **extra}
    res = client.post(path, json=body)
    assert res.status_code == 200, res.text
    return res.json()

def _case(admin_client, cid):
    res = admin_client.get(f"/api/complaints/{cid}")
    assert res.status_code == 200, res.text
    return res.json()

def _public_json(anon_client, number):
    start_work()
    log = anon_client.get("/api/complaints/public-log", params={"q": number})
    lookup = anon_client.get("/api/complaints/public-lookup", params={"number": number})
    assert log.status_code == lookup.status_code == 200
    assert log.json()["items"], "case should be in the public log"
    return log.text + lookup.text

@pytest.fixture()
def sent_emails(monkeypatch):
    sent = []
    monkeypatch.setattr(
        "app.messages.mail.send_direct_email",
        lambda to, subject, body, **kw: sent.append({"to": to, "subject": subject, "body": body, **kw}),
    )
    return sent

def _upload(client, c, *, token="", confidential=None, name="photo.txt"):
    data = {"upload_token": token}
    if confidential is not None:
        data["is_confidential"] = str(confidential).lower()
    return agree(
        client, "POST", f"/api/complaints/{c['id']}/documents", data=data, files={"file": (name, b"evidence", "text/plain")}
    )

@pytest.fixture()
def staff_client(api_app, admin_client):
    """admin_staff preset: may manage complaints but not see confidential complainant data."""
    from app.db import pool
    from fastapi.testclient import TestClient

    name = f"clerk_{uuid.uuid4().hex[:8]}"
    client = TestClient(api_app, headers={"X-Requested-With": "test"})
    res = client.post("/api/register", json={"first_name": "Pat", "username": name, "email": f"{name}@example.com", "password": "TestPassword123!"})
    assert res.status_code == 201, res.text
    with pool.connection() as conn:
        conn.execute("UPDATE users SET role = 'admin_staff', permissions = '[]'::jsonb WHERE username = %s", (name,))
    client.username = name
    return client

def _doc_urls(c, doc):
    return f"/api/complaints/{c['id']}/documents/{doc['id']}", f"/api/complaints/documents/{doc['id']}/download"

class _FakeUpload:
    def __init__(self, filename: str, data: bytes):
        self.filename = filename
        self._buf = io.BytesIO(data)

    async def read(self, n: int = -1) -> bytes:
        return self._buf.read(n)


def test_public_log_and_lookup_never_show_message_or_inspector_text(admin_client, anon_client):
    c = _file(anon_client)
    assert admin_client.post(f"/api/complaints/{c['id']}/messages", json={"body": SECRET}).status_code == 201
    res = admin_client.post(
        f"/api/complaints/{c['id']}/reinspections", json={"outcome": "non_compliant", "notes": "Inspector private remark"}
    )
    assert res.status_code == 201, res.text
    public = _public_json(anon_client, c["complaint_number"])
    assert SECRET not in public
    assert "Inspector private remark" not in public
    # Staff still see both, in the message thread and the inspection list.
    case = _case(admin_client, c["id"])
    assert case["messages"][0]["body"] == SECRET
    assert case["reinspections"][0]["notes"] == "Inspector private remark"
    assert SECRET not in str(case["activity"]), "message text must not be copied into the activity log"


def test_activity_rows_from_earlier_versions_are_redacted_on_read(admin_client, anon_client):
    from app.db import pool

    c = _file(anon_client)
    with pool.connection() as conn:
        for action in ("message", "reinspection", "document_uploaded", "something_new"):
            conn.execute(
                "INSERT INTO complaint_activity_log (complaint_id, action, actor_username, is_internal, note) "
                "VALUES (%s, %s, 'x', FALSE, %s)",
                (c["id"], action, SECRET),
            )
    assert SECRET not in _public_json(anon_client, c["complaint_number"])


def test_resaving_the_same_fine_keeps_the_late_fee_on_the_bill(admin_client, anon_client):
    from app.db import pool

    c = _file(anon_client)
    url = f"/api/complaints/{c['id']}"
    assert admin_client.patch(url, json={"citation_amount": "50.00"}).status_code == 200

    def amount():
        with pool.connection() as conn:
            return conn.execute(
                "SELECT amount_due_cents FROM municipal_bills WHERE account_number = %s", (c["complaint_number"],)
            ).fetchone()[0]

    with pool.connection() as conn:
        conn.execute("UPDATE municipal_bills SET amount_due_cents = 6000 WHERE account_number = %s", (c["complaint_number"],))
    assert admin_client.patch(url, json={"internal_notes": "called owner", "citation_amount": "$50"}).status_code == 200
    assert amount() == 6000
    assert admin_client.patch(url, json={"citation_amount": "75.00"}).status_code == 200
    assert amount() == 7500


@pytest.mark.parametrize(("take_away", "bills"), [(switch_off, 1), (leave_out, 0)])
def test_a_fine_is_saved_while_citations_are_off_or_gone(admin_client, anon_client, monkeypatch, take_away, bills):
    c = _file(anon_client)
    take_away(monkeypatch, "citations")
    saved = admin_client.patch(f"/api/complaints/{c['id']}", json={"citation_amount": "50.00"})
    assert (saved.status_code, saved.json()["citation_amount"]) == (200, "$50.00")
    assert sql("SELECT count(*) FROM municipal_bills WHERE account_number = %s", c["complaint_number"]) == (bills,)


def test_a_fine_is_kept_to_the_cent_and_can_be_cleared(admin_client, anon_client):
    url = f"/api/complaints/{_file(anon_client)['id']}"
    for typed, shown in (("1250.5", "$1,250.50"), ("$1,000,000", "$1,000,000.00"), ("0", "$0.00"), (" ", "")):
        saved = agree(admin_client, "PATCH", url, json={"citation_amount": typed})
        assert (saved.status_code, saved.json()["citation_amount"]) == (200, shown), typed
    admin_client.patch(url, json={"citation_amount": "20"})
    for refused in ("-5", "50.005", "1e3", "nan", "fifty", "1,00", "1000000.01"):
        assert admin_client.patch(url, json={"citation_amount": refused}).status_code == 400, refused
    assert admin_client.get(url).json()["citation_amount"] == "$20.00"


def test_complainant_is_emailed_only_when_the_status_changes(admin_client, anon_client, sent_emails):
    c = _file(anon_client, complainant_name="Pat", complainant_email="pat@example.com")
    url = f"/api/complaints/{c['id']}"
    sent_emails.clear()  # the receipt
    admin_client.patch(url, json={"status": "submitted", "internal_notes": "note"})
    assert sent_emails == []
    admin_client.patch(url, json={"status": "investigating"})
    admin_client.patch(url, json={"status": "investigating"})
    assert len(sent_emails) == 1
    assert sent_emails[0]["subject"].endswith(": Under Investigation")
    notes = [a["note"] for a in _case(admin_client, c["id"])["activity"]]
    assert notes.count("Status set to investigating") == 1


def test_signed_in_resident_filing_anonymously_is_not_named_on_uploads(admin_client, applicant_client):
    from app.db import pool

    username = applicant_client.get("/api/me").json()["username"]
    c = _file(applicant_client, is_anonymous=True)
    assert _upload(applicant_client, c, token=c["upload_token"]).status_code == 200
    assert username not in admin_client.get(f"/api/complaints/{c['id']}").text
    with pool.connection() as conn:
        # Their own account is all that the log may name them for.
        named = conn.execute(
            "SELECT action FROM core_audit_log WHERE (actor_username = %s OR position(%s IN summary) > 0) AND target_type <> 'users'",
            (username, username),
        ).fetchall()
    assert named == []


def test_resident_upload_awaits_review_and_is_hidden_from_the_public(admin_client, anon_client, staff_client):
    c = _file(anon_client)
    number = {"complaint_number": c["complaint_number"]}
    uploaded = _upload(anon_client, c, token=c["upload_token"])
    assert uploaded.status_code == 200
    assert uploaded.json()["documents"] == []
    assert "photo.txt" not in _public_json(anon_client, c["complaint_number"])

    doc = _case(admin_client, c["id"])["documents"][0]
    assert (doc["pending_review"], doc["is_confidential"], doc["uploaded_by"]) == (True, False, "public")
    url, download = _doc_urls(c, doc)
    assert admin_client.get(download).content == b"evidence"
    assert anon_client.get(download).status_code == 403
    assert anon_client.get(download, params=number).status_code == 404

    # It may tell who complained, so staff who may not know that only learn that there is one.
    case = _case(staff_client, c["id"])
    assert (case["documents"], case["restricted_document_count"]) == ([], 1)
    assert "photo.txt" not in staff_client.get("/api/complaints").text
    assert "photo.txt" in admin_client.get("/api/complaints").text
    assert staff_client.get(download).status_code == 403
    assert staff_client.patch(url, json={"is_confidential": False}).status_code == 403
    assert staff_client.delete(url).status_code == 403
    assert staff_client.delete(f"/api/complaints/{c['id']}").status_code == 403

    released = agree(admin_client, "PATCH", url, json={"is_confidential": False})
    assert released.status_code == 200, released.text
    assert staff_client.get(download).content == b"evidence"
    assert _case(staff_client, c["id"])["restricted_document_count"] == 0
    assert released.json()["documents"][0]["pending_review"] is False
    assert "photo.txt" in _public_json(anon_client, c["complaint_number"])
    assert anon_client.get(download, params=number).status_code == 200

    # Withdrawing it makes it confidential, which this role may no longer open.
    assert staff_client.patch(url, json={"is_confidential": True}).status_code == 200
    assert "photo.txt" not in _public_json(anon_client, c["complaint_number"])
    assert anon_client.get(download, params=number).status_code == 403
    assert staff_client.get(download).status_code == 403
    doc = _case(admin_client, c["id"])["documents"][0]
    assert (doc["pending_review"], doc["is_confidential"]) == (False, True)


def test_hidden_files_are_counted_for_the_asked_cases_only(anon_client):
    from app.db import pool
    from app.modules.complaints.queries import count_restricted_documents

    asked, other = _file(anon_client), _file(anon_client)
    for c in (asked, asked, other):
        assert _upload(anon_client, c, token=c["upload_token"]).status_code == 200
    with pool.connection() as conn:
        assert count_restricted_documents(conn, [asked["id"]], "clerk") == {asked["id"]: 2}


def test_staff_can_mark_a_pending_file_confidential_or_delete_it(admin_client, anon_client, staff_client):
    c = _file(anon_client)
    for name in ("a.txt", "b.txt"):
        assert _upload(anon_client, c, token=c["upload_token"], name=name).status_code == 200
    first, second = _case(admin_client, c["id"])["documents"]
    marked = admin_client.patch(_doc_urls(c, first)[0], json={"is_confidential": True}).json()
    assert [(d["filename"], d["pending_review"]) for d in marked["documents"]] == [("a.txt", False), ("b.txt", True)]
    case = _case(staff_client, c["id"])
    assert (case["documents"], case["restricted_document_count"]) == ([], 2)
    url, download = _doc_urls(c, second)
    assert agree(admin_client, "DELETE", url).status_code == 200
    assert admin_client.get(download).status_code == 404
    left = _case(admin_client, c["id"])["documents"]
    assert [(d["filename"], d["pending_review"], d["is_confidential"]) for d in left] == [("a.txt", False, True)]


def test_signed_in_filer_still_sees_their_own_pending_upload(admin_client, applicant_client):
    c = _file(applicant_client)
    uploaded = _upload(applicant_client, c)
    assert uploaded.status_code == 200, uploaded.text
    doc = uploaded.json()["documents"][0]
    assert applicant_client.get(_doc_urls(c, doc)[1]).status_code == 200
    mine = applicant_client.get("/api/complaints/mine").json()["items"]
    assert [d["id"] for d in next(x for x in mine if x["id"] == c["id"])["documents"]] == [doc["id"]]
    reply = applicant_client.post(f"/api/complaints/{c['id']}/messages", json={"body": "See photo"})
    assert [d["id"] for d in reply.json()["documents"]] == [doc["id"]]


def test_staff_uploads_keep_the_visibility_staff_chose(admin_client, anon_client):
    c = _file(anon_client)
    assert _upload(admin_client, c, confidential=False, name="report.txt").status_code == 200
    assert "report.txt" in _public_json(anon_client, c["complaint_number"])


def test_staff_without_private_access_are_told_but_cannot_release(staff_client, anon_client, admin_client):
    """A filer's own request for confidentiality needs the private-data permission to override."""
    c = _file(anon_client)
    _upload(anon_client, c, token=c["upload_token"], confidential=True)
    doc = _case(admin_client, c["id"])["documents"][0]
    assert (doc["pending_review"], doc["is_confidential"]) == (True, True)
    case = _case(staff_client, c["id"])
    assert case["documents"] == []
    assert case["restricted_document_count"] == 1
    url, download = _doc_urls(c, doc)
    assert staff_client.get(download).status_code == 403
    assert staff_client.patch(url, json={"is_confidential": False}).status_code == 403
    assert staff_client.delete(url).status_code == 403
    assert anon_client.get(download, params={"complaint_number": c["complaint_number"]}).status_code in (403, 404)
    assert agree(admin_client, "PATCH", url, json={"is_confidential": False}).status_code == 200
    assert "photo.txt" in _public_json(anon_client, c["complaint_number"])


def test_document_and_case_routes_require_complaint_managers(applicant_client, anon_client, admin_client):
    c = _file(anon_client)
    _upload(anon_client, c, token=c["upload_token"])
    doc = _case(admin_client, c["id"])["documents"][0]
    url = f"/api/complaints/{c['id']}/documents/{doc['id']}"
    for client, status in ((anon_client, 401), (applicant_client, 403)):
        assert client.get(f"/api/complaints/{c['id']}").status_code == status
        assert client.patch(url, json={"is_confidential": False}).status_code == status
        assert agree(client, "DELETE", url).status_code == status


def test_extending_a_deadline_moves_it(admin_client, anon_client):
    c = _file(anon_client, subject_property_address="12 Elm St", ordinance_section="Sec. 4-2")
    url = f"/api/complaints/{c['id']}"
    day = lambda n: (date.today() + timedelta(days=n)).isoformat()  # noqa: E731
    none_set = admin_client.post(f"{url}/reinspections", json={"outcome": "extended", "inspect_date": day(20)})
    assert none_set.status_code == 400
    nov = agree(admin_client, "POST",
        f"{url}/nov", json={"issuing_official": "A", "required_action": "Mow", "observed_violation": "Grass over 12 inches", "compliance_deadline": day(10), "violation_datetime": "2026-01-05"}
    )
    assert nov.status_code == 200, nov.text
    for bad in ("", "soon", day(9)):
        res = admin_client.post(f"{url}/reinspections", json={"outcome": "extended", "inspect_date": bad})
        assert res.status_code == 400, bad
    ok = admin_client.post(f"{url}/reinspections", json={"outcome": "extended", "inspect_date": day(20)})
    assert ok.status_code == 201, ok.text
    assert ok.json()["nov_compliance_deadline"] == day(20)


def test_unsigned_paper_complaint_is_not_filed_under_the_clerk(staff_client):
    unsigned = _file(staff_client, "/api/complaints", intake_channel="written")
    assert unsigned["complainant_user_id"] is None
    assert unsigned["complainant_username"] == ""
    own = _file(staff_client, "/api/complaints", complainant_email=f"{staff_client.username}@example.com")
    assert own["complainant_username"] == staff_client.username


def test_staff_actions_return_the_whole_case(admin_client, anon_client):
    c = _file(anon_client)
    url = f"/api/complaints/{c['id']}"
    admin_client.post(f"{url}/messages", json={"body": "hello"})
    admin_client.post(f"{url}/reinspections", json={"outcome": "scheduled"})
    for res in (
        admin_client.patch(url, json={"internal_notes": "x"}),
        admin_client.post(f"{url}/messages", json={"body": "again"}),
        _upload(admin_client, c),
    ):
        assert res.status_code in (200, 201), res.text
        assert res.json()["messages"], res.request.url
        assert res.json()["reinspections"], res.request.url


def test_queue_can_be_paged(admin_client, anon_client):
    ids = [_file(anon_client)["id"] for _ in range(3)]
    first = admin_client.get("/api/complaints", params={"limit": 2}).json()["items"]
    rest = admin_client.get("/api/complaints", params={"limit": 2, "offset": 2}).json()["items"]
    assert [r["id"] for r in first] == ids[:0:-1]
    assert rest[0]["id"] == ids[0]


def test_settings_left_out_of_a_save_are_kept(admin_client):
    url = "/api/complaints/settings"
    before = admin_client.get(url).json()
    try:
        admin_client.put(url, json={"code_citation": "Chapter 9", "ordinance_presets": ["Signs"], "max_compliance_days": 30})
        saved = admin_client.put(url, json={"privacy_statute": "State law"}).json()
        assert saved == {
            "code_citation": "Chapter 9",
            "ordinance_presets": ["Signs"],
            "max_compliance_days": 30,
            "privacy_statute": "State law",
            "hearing_body": "City Council",
            "hearing_request_days": 10,
            "hearing_instructions": "",
        }
    finally:
        admin_client.put(url, json=before)


def test_file_added_to_an_anonymous_case_does_not_name_the_account(staff_client, anon_client, applicant_client):
    from app.db import pool

    username = applicant_client.get("/api/me").json()["username"]
    c = _file(anon_client)
    res = applicant_client.post(
        f"/api/complaints/{c['id']}/documents",
        headers={"X-Upload-Token": c["upload_token"]},
        data={"upload_token": c["upload_token"], "complaint_number": c["complaint_number"]},
        files={"file": ("note.txt", b"photo notes", "text/plain")},
    )
    assert res.status_code in (200, 201), res.text
    with pool.connection() as conn:
        actors = [r[0] for r in conn.execute(
            "SELECT actor_username FROM complaint_activity_log WHERE complaint_id = %s", (c["id"],)
        ).fetchall()]
        assert username not in actors
        # A row written before this rule is masked for staff who may not see who complained
        conn.execute(
            "INSERT INTO complaint_activity_log (complaint_id, action, actor_username, is_internal, note) "
            "VALUES (%s, 'document_uploaded', %s, FALSE, 'note.txt')",
            (c["id"], username),
        )
    assert username not in str(_case(staff_client, c["id"])["activity"])


def test_public_311_strips_staff_fields(admin_client, anon_client):
    wo_res = anon_client.post(
        "/api/complaints/work-orders/public",
        json={
            "category": "Pothole / Street",
            "location": "100 Main St",
            "description": "Large pothole near intersection",
            "priority": "emergency",
            "assigned_crew": "Water Crew",
            "estimated_cost": "$9999",
            "asset_id": "HYD-99",
            "asset_record_id": 1,
            "source_complaint_id": 1,
        },
    )
    assert wo_res.status_code == 201, wo_res.text
    created = wo_res.json()
    assert not {"assigned_crew", "estimated_cost", "asset_id", "asset_record_id", "source_complaint_id"} & set(created)
    listed = admin_client.get("/api/complaints/work-orders").json()
    wo = next(row for row in listed if row["id"] == created["id"])
    try:
        assert wo["priority"] == "normal"
        assert wo["assigned_crew"] == ""
        assert wo["estimated_cost"] == ""
        assert wo["asset_id"] == ""
        assert wo["asset_record_id"] is None
        assert wo["source_complaint_id"] is None
    finally:
        agree(admin_client, "DELETE", f"/api/complaints/work-orders/{wo['id']}")


class CasesTests(unittest.TestCase):
    def test_complaint_create_bounds_email_and_coordinates(self):
        from app.modules.complaints.models import ComplaintCreateIn

        ok = ComplaintCreateIn(
            complainant_name="Jane Resident",
            complainant_email="jane@example.org",
            conduct_description="Tall grass in front yard",
            latitude=45.083,
            longitude=-92.971,
        )
        self.assertEqual(ok.complainant_email, "jane@example.org")

        # Oversized conduct_description
        with self.assertRaises(ValidationError):
            ComplaintCreateIn(conduct_description="x" * 5001)

        # Oversized complainant_name
        with self.assertRaises(ValidationError):
            ComplaintCreateIn(complainant_name="n" * 201, conduct_description="desc")

        # Malformed or multi-recipient email
        for bad_email in ("not-an-email", "a@b.com, c@d.com", "a@b.com\r\nBcc: x@y.com"):
            with self.assertRaises(ValidationError):
                ComplaintCreateIn(complainant_email=bad_email, conduct_description="desc")

        # Out-of-range or non-finite coordinates
        for lat, lon in ((91.0, 0.0), (-91.0, 0.0), (0.0, 181.0), (math.nan, 0.0), (0.0, math.inf)):
            with self.assertRaises(ValidationError):
                ComplaintCreateIn(conduct_description="desc", latitude=lat, longitude=lon)

    def test_complaint_public_quota_recheck_cleans_up_orphan_on_race(self):
        from app.modules.complaints import documents, enforcement
        from app.modules.complaints.filing import hash_upload_token
        from fastapi import HTTPException

        tok = "secret-upload-token"
        tok_hash = hash_upload_token(tok)
        call_idx = {"n": 0}

        class _RaceConn:
            @contextmanager
            def transaction(self):
                yield self

            def execute(self, q, params=None):
                s = str(q)
                res = MagicMock()
                if "upload_token_hash" in s:
                    res.fetchone.return_value = row(
                        id=1, complainant_user_id=None, is_recent=True, complaint_number="CMP-1", upload_token_hash=tok_hash
                    )
                elif "COUNT(*) FROM complaint_documents" in s:
                    call_idx["n"] += 1
                    # First (pre-upload) check sees 9; locked re-check sees 10 (quota full)
                    res.fetchone.return_value = (9 if call_idx["n"] == 1 else 10,)
                elif "FOR UPDATE" in s:
                    res.fetchone.return_value = row(complaint_number="CMP-1")
                else:
                    res.fetchone.return_value = None
                return res

        @contextmanager
        def _fake_pool():
            yield _RaceConn()

        removed = []
        fake_storage = MagicMock()
        fake_storage.remove_object.side_effect = lambda bkt, key: removed.append(key)
        with patch.object(enforcement, "require_not_demo_mode"), patch.object(
            enforcement, "current_user", return_value=None
        ), patch.object(documents.pool, "connection", side_effect=_fake_pool), patch.object(
            documents, "document_storage", return_value=fake_storage
        ), patch.object(
            documents, "document_bucket", return_value="test-bucket"
        ):
            with self.assertRaises(HTTPException) as ctx:
                asyncio.run(
                    enforcement.upload_complaint_document(
                        complaint_id=1,
                        request=MagicMock(),
                        file=_FakeUpload("note.txt", b"hello world"),
                        doc_category="evidence",
                        title="Note",
                        is_confidential=False,
                        upload_token=tok,
                    )
                )
        self.assertEqual(ctx.exception.status_code, 429)
        self.assertEqual(len(removed), 1)
        self.assertIn("complaints/1/", removed[0])

    def test_activity_and_messages_mask_complainant_identity_when_not_view_private(self):
        from app.modules.complaints.case_view import fetch_activity, fetch_messages

        mock_conn = MagicMock()
        mock_conn.execute.return_value.fetchall.return_value = [
            row(
                id=1, complaint_id=10, action="submitted", actor_username="resident_alice", is_internal=False, note="Filed",
                created_at=None, actor_is_public=False,
            ),
            row(
                id=2, complaint_id=10, action="updated", actor_username="clerk_bob", is_internal=False, note="Assigned",
                created_at=None, actor_is_public=False,
            ),
        ]
        act = fetch_activity(
            mock_conn,
            10,
            include_internal=True,
            include_complainant_private=False,
            complainant_username="resident_alice",
        )
        self.assertEqual(act[0]["actor_username"], "Resident")
        self.assertEqual(act[1]["actor_username"], "clerk_bob")

        mock_conn.execute.return_value.fetchall.return_value = [
            row(
                id=1, complaint_id=10, sender_username="resident_alice", sender_role="applicant", is_internal=False, body="Hello",
                created_at=None,
            ),
            row(
                id=2, complaint_id=10, sender_username="clerk_bob", sender_role="admin_staff", is_internal=False, body="Hi",
                created_at=None,
            ),
        ]
        msgs = fetch_messages(
            mock_conn,
            10,
            include_internal=True,
            include_sender=True,
            include_complainant_private=False,
            complainant_username="resident_alice",
        )
        self.assertEqual(msgs[0]["sender_username"], "Resident")
        self.assertEqual(msgs[1]["sender_username"], "clerk_bob")


def test_issuing_a_notice_of_violation_advances_the_enforcement_stage(admin_client):
    filed = admin_client.post("/api/complaints", json={
        "subject_property_address": "12 Stage St", "ordinance_section": "Sec. 4-2", "conduct_description": "Debris in the front yard",
    })
    assert filed.status_code == 200, filed.text
    deadline = (date.today() + timedelta(days=14)).isoformat()

    res = agree(admin_client, "POST", f"/api/complaints/{filed.json()['id']}/nov", json={
        "issuing_official": "Code Officer", "required_action": "Remove debris", "observed_violation": "Debris by the curb", "compliance_deadline": deadline,
        "violation_datetime": "2026-01-05",
    })

    assert res.status_code == 200, res.text
    assert res.json()["enforcement_stage"] == "formal_nov"
