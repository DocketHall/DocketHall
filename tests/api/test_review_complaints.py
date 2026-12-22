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

"""Complaint privacy, billing, notification and attachment behaviour."""

import uuid
from datetime import date, timedelta

import pytest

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
    log = anon_client.get("/api/complaints/public-log", params={"q": number})
    lookup = anon_client.get("/api/complaints/public-lookup", params={"number": number})
    assert log.status_code == lookup.status_code == 200
    assert log.json()["items"], "case should be in the public log"
    return log.text + lookup.text


@pytest.fixture()
def staff_client(api_app, admin_client):
    """admin_staff preset: may manage complaints but not see confidential complainant data."""
    from app.db import pool
    from fastapi.testclient import TestClient

    name = f"clerk_{uuid.uuid4().hex[:8]}"
    client = TestClient(api_app, headers={"X-Requested-With": "test"})
    res = client.post("/api/register", json={"username": name, "email": f"{name}@example.com", "password": "TestPassword123!"})
    assert res.status_code == 201, res.text
    with pool.connection() as conn:
        conn.execute("UPDATE users SET role = 'admin_staff', permissions = '[]'::jsonb WHERE username = %s", (name,))
    client.username = name
    return client


@pytest.fixture()
def sent_emails(monkeypatch):
    sent = []
    monkeypatch.setattr(
        "app.integrations.send_direct_email",
        lambda to, subject, body, **kw: sent.append({"to": to, "subject": subject, "body": body, **kw}),
    )
    return sent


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
                "SELECT amount_due FROM municipal_bills WHERE account_number = %s", (c["complaint_number"],)
            ).fetchone()[0]

    with pool.connection() as conn:
        conn.execute("UPDATE municipal_bills SET amount_due = '60.00' WHERE account_number = %s", (c["complaint_number"],))
    assert admin_client.patch(url, json={"internal_notes": "called owner", "citation_amount": "$50"}).status_code == 200
    assert amount() == "60.00"
    assert admin_client.patch(url, json={"citation_amount": "75.00"}).status_code == 200
    assert amount().lstrip("$") == "75.00"


def test_complainant_is_emailed_only_when_the_status_changes(admin_client, anon_client, sent_emails):
    c = _file(anon_client, complainant_name="Pat", complainant_email="pat@example.com")
    url = f"/api/complaints/{c['id']}"
    admin_client.patch(url, json={"status": "submitted", "internal_notes": "note"})
    assert sent_emails == []
    admin_client.patch(url, json={"status": "investigating"})
    admin_client.patch(url, json={"status": "investigating"})
    assert len(sent_emails) == 1
    assert "investigating" in sent_emails[0]["subject"]
    notes = [a["note"] for a in _case(admin_client, c["id"])["activity"]]
    assert notes.count("Status set to investigating") == 1


def _upload(client, c, *, token="", confidential=None, name="photo.txt"):
    data = {"upload_token": token}
    if confidential is not None:
        data["is_confidential"] = str(confidential).lower()
    return client.post(
        f"/api/complaints/{c['id']}/documents", data=data, files={"file": (name, b"evidence", "text/plain")}
    )


def test_signed_in_resident_filing_anonymously_is_not_named_on_uploads(admin_client, applicant_client):
    from app.db import pool

    username = applicant_client.get("/api/me").json()["username"]
    c = _file(applicant_client, is_anonymous=True)
    assert _upload(applicant_client, c, token=c["upload_token"]).status_code == 200
    assert username not in admin_client.get(f"/api/complaints/{c['id']}").text
    with pool.connection() as conn:
        audited = conn.execute(
            "SELECT COUNT(*) FROM core_audit_log WHERE actor_username = %s AND target_id = %s AND target_type <> 'user'",
            (username, str(c["id"])),
        ).fetchone()[0]
    assert audited == 0


def _doc_urls(c, doc):
    return f"/api/complaints/{c['id']}/documents/{doc['id']}", f"/api/complaints/documents/{doc['id']}/download"


def test_resident_upload_awaits_review_and_is_hidden_from_the_public(admin_client, anon_client, staff_client):
    c = _file(anon_client)
    number = {"complaint_number": c["complaint_number"]}
    uploaded = _upload(anon_client, c, token=c["upload_token"])
    assert uploaded.status_code == 200
    assert uploaded.json()["documents"] == []
    assert "photo.txt" not in _public_json(anon_client, c["complaint_number"])

    # Case staff can work with it without access to confidential complainant data.
    doc = _case(staff_client, c["id"])["documents"][0]
    assert (doc["pending_review"], doc["is_confidential"], doc["uploaded_by"]) == (True, False, "")
    url, download = _doc_urls(c, doc)
    assert staff_client.get(download).content == b"evidence"
    assert anon_client.get(download).status_code == 403
    assert anon_client.get(download, params=number).status_code == 404

    released = staff_client.patch(url, json={"is_confidential": False})
    assert released.status_code == 200, released.text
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


def test_staff_can_mark_a_pending_file_confidential_or_delete_it(admin_client, anon_client, staff_client):
    c = _file(anon_client)
    for name in ("a.txt", "b.txt"):
        assert _upload(anon_client, c, token=c["upload_token"], name=name).status_code == 200
    first, second = _case(staff_client, c["id"])["documents"]
    marked = staff_client.patch(_doc_urls(c, first)[0], json={"is_confidential": True}).json()
    assert [d["filename"] for d in marked["documents"]] == ["b.txt"]
    assert marked["restricted_document_count"] == 1
    url, download = _doc_urls(c, second)
    assert staff_client.delete(url).status_code == 200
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
    assert admin_client.patch(url, json={"is_confidential": False}).status_code == 200
    assert "photo.txt" in _public_json(anon_client, c["complaint_number"])


def test_document_and_case_routes_require_complaint_managers(applicant_client, anon_client, admin_client):
    c = _file(anon_client)
    _upload(anon_client, c, token=c["upload_token"])
    doc = _case(admin_client, c["id"])["documents"][0]
    url = f"/api/complaints/{c['id']}/documents/{doc['id']}"
    for client, status in ((anon_client, 401), (applicant_client, 403)):
        assert client.get(f"/api/complaints/{c['id']}").status_code == status
        assert client.patch(url, json={"is_confidential": False}).status_code == status
        assert client.delete(url).status_code == status


def test_extending_a_deadline_moves_it(admin_client, anon_client):
    c = _file(anon_client)
    url = f"/api/complaints/{c['id']}"
    day = lambda n: (date.today() + timedelta(days=n)).isoformat()  # noqa: E731
    none_set = admin_client.post(f"{url}/reinspections", json={"outcome": "extended", "inspect_date": day(20)})
    assert none_set.status_code == 400
    nov = admin_client.post(
        f"{url}/nov", json={"issuing_official": "A", "required_action": "Mow", "compliance_deadline": day(10)}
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
