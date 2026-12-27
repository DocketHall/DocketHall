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


"""Files added to a complaint: what is accepted, what is kept and who can open it."""

import hashlib

import pytest

from tests.support.complaints import attach, audits, during, file_complaint, picture, stored
from tests.support.payments import ok, sql
from tests.support.questions import agree


@pytest.fixture()
def complaint(applicant_client):
    return file_complaint(applicant_client)


@pytest.mark.parametrize("ext", ["jpg", "png", "webp"])
def test_private_details_are_removed_from_a_picture(applicant_client, complaint, ext):
    raw = picture({"jpg": "JPEG"}.get(ext, ext.upper()), camera="SecretCamera")
    assert b"SecretCamera" in raw
    before = stored()
    ok(attach(applicant_client, complaint, raw, f"yard.{ext}"))
    (kept,) = (data for name, data in stored().items() if name not in before)
    assert b"SecretCamera" not in kept
    assert sql("SELECT sha256, size_bytes FROM complaint_documents") == (hashlib.sha256(kept).hexdigest(), len(kept))


@pytest.mark.parametrize(("name", "fmt", "frames"), [("yard.gif", "GIF", 3), ("report.pdf", "PNG", 1), ("run.exe", "PNG", 1)],
                         ids=["cannot be cleaned", "not what it says", "unknown kind"])
def test_an_unsafe_file_is_not_kept(applicant_client, complaint, name, fmt, frames):
    before = stored()
    assert attach(applicant_client, complaint, picture(fmt, frames=frames), name).status_code == 400
    assert stored() == before
    assert sql("SELECT count(*) FROM complaint_documents") == (0,)


def test_a_complaint_takes_ten_files_from_residents(admin_client, applicant_client, complaint):
    sql("INSERT INTO complaint_documents (complaint_id, title, filename, object_key) "
        "SELECT %s, 'Photo', 'a.txt', 'k' || n FROM generate_series(1, 9) n", complaint["id"])
    ok(attach(applicant_client, complaint))
    assert attach(applicant_client, complaint).status_code == 429
    ok(attach(admin_client, complaint))


def test_files_sent_at_the_same_moment_count_too(applicant_client, complaint):
    before = stored()
    fill = ("WITH held AS (SELECT id FROM complaints WHERE id = %s FOR UPDATE) INSERT INTO complaint_documents "
            "(complaint_id, title, filename, object_key) SELECT held.id, 'Photo', 'a.txt', 'k' || n FROM held, generate_series(1, 10) n")
    assert during(fill, (complaint["id"],), lambda: attach(applicant_client, complaint))[0].status_code == 429
    assert stored() == before


def test_adding_a_file_is_recorded(admin_client, complaint):
    ok(attach(admin_client, complaint))
    assert audits("complaints.document") == [("admin", "complaints.document_uploaded", "complaints", str(complaint["id"]))]
    assert sql("SELECT actor_username, note FROM complaint_activity_log WHERE action = 'document_uploaded'") == (
        "admin", "Uploaded evidence / photo: note.txt")


@pytest.fixture()
def public_file(admin_client, complaint):
    doc = ok(attach(admin_client, complaint, is_confidential="false"))["documents"][0]
    return f"/api/complaints/documents/{doc['id']}/download"


def test_the_public_needs_the_complaint_number_to_open_a_file(anon_client, complaint, public_file):
    number = complaint["complaint_number"]
    for wrong in ("", number[:-1], "CMP-2026-0001"):
        assert anon_client.get(public_file, params={"complaint_number": wrong}).status_code == 403
    assert anon_client.get(public_file, params={"complaint_number": f" {number.lower()} "}).content == b"evidence"


def test_a_stored_file_over_the_size_limit_is_not_sent(admin_client, public_file, monkeypatch):
    from app.modules.complaints import documents

    monkeypatch.setattr(documents, "MAX_COMPLAINT_DOC_BYTES", len(b"evidence"))
    assert admin_client.get(public_file).status_code == 200
    monkeypatch.setattr(documents, "MAX_COMPLAINT_DOC_BYTES", len(b"evidence") - 1)
    assert admin_client.get(public_file).status_code == 413


def test_a_complainant_cannot_open_what_staff_marked_confidential(admin_client, applicant_client, complaint):
    ok(attach(admin_client, complaint, b"witness", "witness.txt", is_confidential="true"))
    ok(attach(applicant_client, complaint, b"mine", "mine.txt", is_confidential="true"))
    (theirs,) = sql("SELECT id FROM complaint_documents WHERE filename = 'witness.txt'")

    (case,) = ok(applicant_client.get("/api/complaints/mine"))["items"]
    assert [d["filename"] for d in case["documents"]] == ["mine.txt"]
    assert case["assigned_to"] == ""
    assert applicant_client.get(f"/api/complaints/documents/{theirs}/download").status_code == 403
    for res in (
        attach(applicant_client, complaint),
        applicant_client.post(f"/api/complaints/{complaint['id']}/messages", json={"body": "Hello"}),
    ):
        assert "witness.txt" not in ok(res, res.status_code)["documents"].__repr__()


def test_one_internet_address_adds_only_so_many_files_in_a_day(admin_client, applicant_client, monkeypatch):
    from tests.support.website import limit_visitors

    monkeypatch.setattr("app.modules.complaints.enforcement._MAX_FILES_PER_VISITOR", 2)
    limit_visitors(monkeypatch)
    first, second = file_complaint(applicant_client), file_complaint(applicant_client)
    assert [attach(applicant_client, case).status_code for case in (first, second, first)] == [200, 200, 429]
    ok(attach(admin_client, first))


NAMES = "Anyone will be able to download it. Check first that it does not identify the complainant."


def test_a_file_staff_add_is_confidential_unless_they_agree_to_publish_it(admin_client, complaint):
    assert ok(attach(admin_client, complaint))["documents"][0]["is_confidential"] is True
    url, before = f"/api/complaints/{complaint['id']}/documents", stored()
    sent = {"data": {"is_confidential": "false"}, "files": {"file": ("owner photo.txt", b"seen", "text/plain")}}
    refused = admin_client.post(url, **sent)
    assert refused.status_code == 409 and refused.json()["question"]["because"] == [NAMES]
    assert refused.json()["question"]["title"] == "Show owner_photo.txt in the public Complaint Log Book?"
    assert stored() == before and sql("SELECT count(*) FROM complaint_documents") == (1,)
    assert ok(agree(admin_client, "POST", url, **sent))["documents"][-1]["is_confidential"] is False


def test_making_a_stored_file_public_asks_the_same_question(admin_client, applicant_client, complaint):
    ours = ok(attach(admin_client, complaint, name="ours.txt"))["documents"][0]["id"]
    ok(attach(applicant_client, complaint, name="theirs.txt"))
    theirs = sql("SELECT id FROM complaint_documents WHERE filename = 'theirs.txt'")[0]
    for doc in (ours, theirs):
        url = f"/api/complaints/{complaint['id']}/documents/{doc}"
        refused = admin_client.patch(url, json={"is_confidential": False})
        assert refused.status_code == 409 and refused.json()["question"]["because"] == [NAMES]
        ok(agree(admin_client, "PATCH", url, json={"is_confidential": False}))
        ok(admin_client.patch(url, json={"is_confidential": False}))  # public already
        ok(admin_client.patch(url, json={"is_confidential": True}))


def test_the_question_says_who_could_not_read_the_file(admin_client, complaint, monkeypatch):
    from fastapi import HTTPException

    from app.modules.complaints import documents

    def busy(*_args):
        raise HTTPException(status_code=503, detail="Busy")

    url = f"/api/complaints/{complaint['id']}/documents"
    doc = ok(attach(admin_client, complaint))["documents"][0]["id"]
    for checked, said in ((lambda *_: ["It has no tags."], "It has no tags."), (busy, "It could not be checked.")):
        monkeypatch.setattr(documents, "file_problems", checked)
        monkeypatch.setattr(documents, "stored_file_problems", lambda *a, check=checked: {"problems": check(*a)})
        sent = [admin_client.post(url, data={"is_confidential": "false"}, files={"file": ("a.txt", b"x")}),
                admin_client.patch(f"{url}/{doc}", json={"is_confidential": False})]
        assert [res.json()["question"]["because"][1:] for res in sent] == [[f"Accessibility warning: {said}"]] * 2


def test_what_a_resident_adds_waits_for_review_and_asks_nothing(applicant_client, admin_client, complaint):
    res = applicant_client.post(f"/api/complaints/{complaint['id']}/documents", files={"file": ("a.txt", b"x")})
    ok(res)
    assert sql("SELECT is_confidential, pending_review FROM complaint_documents") == (False, True)
