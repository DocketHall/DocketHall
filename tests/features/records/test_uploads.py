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

"""Files attached to notices and records: what is refused, what is removed, and what is cleaned up."""

import pytest

from tests.support.payments import ok, sql
from tests.support.questions import agree
from tests.support.website import SECRET, audits, picture, read_stored, stored

OLE2 = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 512


@pytest.fixture(params=["notices", "records"])
def attach(request, admin_client):
    kind = request.param
    body = {"title": "Bid", "category": "bid"} if kind == "notices" else {"title": "Lease"}
    number = ok(agree(admin_client, "POST", f"/api/{kind}", json=body), 201)["id"]
    url = f"/api/{kind}/{number}/" + ("attachment" if kind == "notices" else "files")
    return lambda name, raw: admin_client.post(
        url, files={"file": (name, raw, "application/octet-stream")}, data={"override_reason": "Stand-in file for this test"})


@pytest.mark.parametrize("ext", ["xls", "doc"])  # known, then sent back for conversion
def test_an_office_file_must_really_be_one(attach, ext):
    before = stored()
    fake = attach(f"plan.{ext}", b"<html><script>alert(1)</script></html>")
    assert fake.status_code == 400
    assert "not a valid" in fake.json()["detail"]
    assert stored() == before
    assert attach(f"plan.{ext}", OLE2).status_code == 422


@pytest.fixture()
def attach_picture(admin_client):
    """Adds a picture to a notice. Returns the answer and what was stored."""
    number = ok(agree(admin_client, "POST", "/api/notices", json={"title": "Bid", "category": "bid"}), 201)["id"]

    def send(name, raw):
        before = stored()
        res = admin_client.post(f"/api/notices/{number}/attachment", data={"alt_text": "Map of the work area"},
                                files={"file": (name, raw, "application/octet-stream")})
        return res, [read_stored(k) for k in stored() - before]

    return send


@pytest.mark.parametrize(("name", "fmt"), [("map.jpg", "JPEG"), ("map.png", "PNG"), ("map.webp", "WEBP")])
def test_private_details_are_removed_from_a_notice_picture(attach_picture, name, fmt):
    raw = picture(fmt, private=True)
    assert SECRET in raw
    res, files = attach_picture(name, raw)
    ok(res)
    assert len(files) == 1
    assert SECRET not in files[0]


def test_a_notice_picture_that_cannot_be_cleaned_is_not_stored(attach_picture):
    res, files = attach_picture("map.webp", picture("WEBP", frames=3))
    assert (res.status_code, files) == (400, [])


@pytest.fixture()
def record_file(admin_client):
    record = ok(agree(admin_client, "POST", "/api/records", json={"title": "Lease"}), 201)["id"]
    before = stored()
    file_id = ok(admin_client.post(f"/api/records/{record}/files", files={"file": ("p.txt", b"text", "text/plain")}), 201)["files"][0]["id"]
    return record, file_id, (stored() - before).pop()


def test_a_deleted_file_leaves_storage_once_the_deletion_is_saved(admin_client, record_file, monkeypatch):
    from app.modules.records import files

    record, file_id, key = record_file
    remove, rows_left = files.remove_unused_files, []

    def watch(keys):
        rows_left.append(sql("SELECT count(*) FROM repository_files WHERE id = %s", file_id)[0])
        remove(keys)

    monkeypatch.setattr(files, "remove_unused_files", watch)
    assert ok(agree(admin_client, "DELETE", f"/api/records/{record}/files/{file_id}"))["files"] == []
    assert set(rows_left) == {0}
    assert key not in stored()
    assert audits("records.file_deleted") == [("admin", "records.file_deleted", "repository_documents", str(record))]


def test_a_file_survives_a_deletion_that_fails(admin_client, record_file, monkeypatch):
    from app.modules.records import files

    record, file_id, key = record_file

    def fail(*_args, **_kwargs):
        raise RuntimeError("database went away")

    monkeypatch.setattr(files, "record_audit", fail)
    with pytest.raises(RuntimeError):
        agree(admin_client, "DELETE", f"/api/records/{record}/files/{file_id}")
    assert key in stored()
    assert admin_client.get(f"/api/records/files/{file_id}/download").content == b"text"


def test_a_file_for_a_record_deleted_during_the_upload_is_not_kept(admin_client, monkeypatch):
    from app.modules.records import files

    gone, _other = (ok(agree(admin_client, "POST", "/api/records", json={"title": title}), 201)["id"] for title in ("Lease", "Deed"))
    check = files.validate_document_upload

    def delete_first(*args, **kwargs):
        sql("DELETE FROM repository_documents WHERE id = %s", gone)
        return check(*args, **kwargs)

    monkeypatch.setattr(files, "validate_document_upload", delete_first)
    before = stored()
    res = admin_client.post(f"/api/records/{gone}/files", files={"file": ("p.txt", b"text", "text/plain")})
    assert (res.status_code, res.json()["detail"]) == (404, "Repository record not found")
    assert stored() == before
    assert sql("SELECT count(*) FROM repository_files")[0] == 0
