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

"""Stored files that anyone may download are sent in pieces, so that many slow readers do not fill the memory."""

import asyncio
import io

import pytest

from app import storage
from tests.support.agendas import make_agenda
from tests.support.payments import make_permit, sql
from tests.support.website import overwrite_stored

TEXT = b"Minutes of the city council. " * 20_000
PDF = b"%PDF-1.7\n" + TEXT
PNG = b"\x89PNG\r\n\x1a\n" + TEXT


def _record():
    sql("INSERT INTO repository_documents (title, is_public) VALUES ('Lease', TRUE)")
    file = sql("INSERT INTO repository_files (document_id, filename, content_type, object_key) "
               "SELECT id, 'lease.pdf', 'application/pdf', 'big' FROM repository_documents RETURNING id")[0]
    return f"/api/records/public/files/{file}/download", PDF, "application/pdf", 'inline; filename="lease.pdf"'


def _answer_to_a_request():
    sql("INSERT INTO public_records_requests (request_number, requester_name, subject, status, fulfillment_object_key, "
        "fulfillment_filename) VALUES ('PRR-2026-0001-ABCDEF123456', 'Pat', 'Leases', 'ready', 'big', 'leases.pdf')")
    return "/api/records/requests/public-download/PRR-2026-0001-ABCDEF123456", PDF, "application/octet-stream", 'attachment; filename="leases.pdf"'


def _notice():
    notice = sql("INSERT INTO city_notices (title, attachment_key, attachment_filename) VALUES ('Bid', 'big', 'bid.pdf') RETURNING id")[0]
    return f"/api/notices/public/{notice}/attachment", PDF, "application/pdf", 'inline; filename="bid.pdf"'


def _agenda(**columns):
    return sql("INSERT INTO agendas (title, status, minutes_status, uploaded_packet_key, uploaded_minutes_key) "
               "VALUES ('June', 'Finalized Agendas', 'approved', %s, %s) RETURNING id",
               columns.get("packet", ""), columns.get("minutes", ""))[0]


def _named_for_meeting(kind):
    return f"""inline; filename="June - {kind}.pdf"; filename*=UTF-8''June%20%E2%80%94%20{kind}.pdf"""


def _packet():
    return f"/api/agendas/public/{_agenda(packet='big')}/packet.pdf", PDF, "application/pdf", _named_for_meeting("Packet")


def _minutes():
    return f"/api/agendas/public/{_agenda(minutes='big')}/minutes.pdf", PDF, "application/pdf", _named_for_meeting("Minutes")


def _code_section():
    sql("INSERT INTO code_chapters (code_prefix, title) VALUES ('1', 'General')")
    section = sql("INSERT INTO code_sections (chapter_id, section_number, title, object_key) "
                  "SELECT id, '1.01', 'Scope', 'big' FROM code_chapters RETURNING id")[0]
    return f"/api/codification/sections/{section}/pdf", PDF, "application/pdf", 'inline; filename="Section-1.01.pdf"'


def _logo():
    sql("UPDATE site_settings SET city_logo_key = 'logo.png'")
    overwrite_stored("logo.png", PNG)
    return "/api/branding/logo", PNG, "image/png", None


@pytest.fixture()
def reads(monkeypatch):
    """How much each read of a stored file returned, and the files that were closed."""
    seen = {"sizes": [], "closed": 0}

    class Watched(storage.local.LocalObjectResponse):
        def read(self, amt=-1):
            data = super().read(amt)
            seen["sizes"].append(len(data))
            return data

        def stream(self, amt=32 * 1024):
            while chunk := self.read(amt):
                yield chunk

        def close(self):
            seen["closed"] += 1
            super().close()

    monkeypatch.setattr(storage.local, "LocalObjectResponse", Watched)
    return seen


@pytest.mark.parametrize("made", [_record, _answer_to_a_request, _notice, _packet, _minutes, _code_section, _logo])
def test_a_large_file_is_sent_in_pieces(anon_client, reads, made):
    url, data, media_type, disposition = made()
    overwrite_stored("big", data)
    res = anon_client.get(url)
    assert res.status_code == 200, res.text
    assert res.content == data
    assert max(reads["sizes"]) <= 65536
    assert reads["closed"] == 1
    assert res.headers["content-length"] == str(len(data))
    assert res.headers["content-type"] == media_type
    assert res.headers.get("content-disposition") == disposition
    assert res.headers["x-content-type-options"] == "nosniff"


def test_a_file_that_is_not_what_it_says_is_only_downloaded(anon_client):
    url, *_ = _record()
    overwrite_stored("big", b"<html><script>" + TEXT)
    res = anon_client.get(url)
    assert res.headers["content-type"] == "application/octet-stream"
    assert res.headers["content-disposition"].startswith("attachment")


def test_a_missing_or_oversized_file_is_refused(anon_client, monkeypatch):
    from app.modules.records import files

    url, *_ = _record()
    assert anon_client.get(url).status_code == 404
    overwrite_stored("big", PDF)
    monkeypatch.setattr(files, "MAX_REPO_FILE_BYTES", len(PDF) - 1)
    assert anon_client.get(url).status_code == 413
    monkeypatch.setattr(files, "MAX_REPO_FILE_BYTES", len(PDF))
    assert anon_client.get(url).status_code == 200


def test_staff_open_a_file_that_is_not_kept_by_the_browser(admin_client):
    _record()
    overwrite_stored("big", PDF)
    file = sql("SELECT id FROM repository_files")[0]
    res = admin_client.get(f"/api/records/files/{file}/download")
    assert (res.status_code, res.content, res.headers["cache-control"]) == (200, PDF, "private, no-store")


class _Stored:
    """A file in storage that never ends."""

    def __init__(self, size=None):
        self.closed = False
        self.size = size

    def read(self, amt):
        return b"x" * amt

    def stream(self, amt):
        while True:
            yield b"x" * amt

    def close(self):
        self.closed = True

    def release_conn(self):
        pass


@pytest.mark.parametrize("version", ["2.3", "2.4"])
def test_the_file_is_closed_when_the_reader_leaves(version):
    """Servers say so in two ways: a message, or an error from the next write."""
    file = _Stored(size=10**9)
    response = storage.StoredFileResponse(storage.StoredFile(file, None, ""), media_type="text/plain", headers={})
    sent = []

    async def receive():
        while len(sent) < 3:
            await asyncio.sleep(0)
        return {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)
        await asyncio.sleep(0)
        if version == "2.4" and len(sent) > 3:
            raise OSError("The reader left")

    async def download():
        try:
            await response({"type": "http", "asgi": {"spec_version": version}}, receive, send)
        except Exception as exc:
            assert version == "2.4", exc

    asyncio.run(asyncio.wait_for(download(), 30))
    assert file.closed


def test_a_file_of_unknown_size_still_has_a_limit():
    stored = storage.StoredFile(_Stored(), 100_000, "Too big")
    with pytest.raises(RuntimeError):
        for _ in stored.chunks():
            pass


def test_a_refused_file_is_closed():
    file = _Stored(size=11)
    with pytest.raises(storage.HTTPException) as refused:
        storage.StoredFile(file, 10, "Too big")
    assert (refused.value.status_code, refused.value.detail, file.closed) == (413, "Too big", True)


def test_a_local_file_says_its_size(tmp_path):
    client = storage.LocalStorageClient(str(tmp_path))
    client.put_object("records", "a.txt", io.BytesIO(b"hello"), length=5)
    obj = client.get_object("records", "a.txt")
    assert (obj.size, obj.read()) == (5, b"hello")
    obj.close()


@pytest.mark.parametrize(("name", "render"), [("packet.pdf", "build_agenda_packet_pdf"), ("minutes.pdf", "build_minutes_pdf")])
def test_an_agenda_pdf_made_for_this_request_is_sent_in_pieces_too(anon_client, reads, monkeypatch, name, render):
    from app.modules.agendas import packets

    monkeypatch.setattr(packets, render, lambda *_, **__: PDF)
    res = anon_client.get(f"/api/agendas/public/{_agenda()}/{name}")
    assert (res.status_code, res.content) == (200, PDF)
    assert max(reads["sizes"]) <= 65536
    assert reads["closed"] == 1


def test_staff_get_attachments_and_stored_pdfs_in_pieces(admin_client, reads):
    agenda = make_agenda(admin_client, "Contract")
    attached = sql("INSERT INTO agenda_documents (agenda_item_id, position, title, filename, content_type, size_bytes, sha256, object_key) "
                   "VALUES (%s, 1, 'Plan', 'plan.pdf', 'application/pdf', 1, '', 'big') RETURNING id", agenda["items"][0]["id"])[0]
    _record()
    file = sql("SELECT id FROM repository_files")[0]
    urls = {f"/api/agendas/{agenda['id']}/documents/{attached}/pdf": "plan", f"/api/pdf/audit/record/{file}/file": "big"}
    assert [admin_client.get(url).status_code for url in urls] == [404] * 2
    overwrite_stored("big", PDF)
    for url, name in urls.items():
        res = admin_client.get(url)
        assert (res.status_code, res.content, res.headers["cache-control"]) == (200, PDF, "private, no-store"), url
        assert res.headers["content-type"] == "application/pdf"
        assert res.headers["content-disposition"].startswith(f'inline; filename="{name}')
    assert max(reads["sizes"]) <= 65536
    assert reads["closed"] == 2


def _permit_files(admin, applicant):
    """The addresses of a permit's, a property's and a contractor's file, all stored as "big"."""
    permit = make_permit(admin, applicant)["id"]
    plan = sql("INSERT INTO permit_documents (permit_id, filename, content_type, object_key) "
               "VALUES (%s, 'plan.pdf', 'application/pdf', 'big') RETURNING id", permit)[0]
    parcel = sql("INSERT INTO permit_parcels (parcel_id, address) VALUES ('BIG-1', '1 Oak St') RETURNING id")[0]
    survey = sql("INSERT INTO property_surveys (property_id, filename, content_type, object_key) "
                 "VALUES (%s, 'plan.pdf', 'application/pdf', 'big') RETURNING id", parcel)[0]
    builder = sql("INSERT INTO contractor_licenses (business_name, license_number, coi_filename, coi_content_type, coi_object_key) "
                  "VALUES ('Acme', 'L-1', 'plan.pdf', 'application/pdf', 'big') RETURNING id")[0]
    paper = sql("INSERT INTO contractor_documents (contractor_id, filename, content_type, object_key) "
                "VALUES (%s, 'plan.pdf', 'application/pdf', 'big') RETURNING id", builder)[0]
    return [f"/api/permits/{permit}/documents/{plan}/download", f"/api/permits/surveys/{survey}/download",
            f"/api/permits/contractors/{builder}/documents/{paper}/download", f"/api/permits/contractors/{builder}/coi/download"]


def test_private_permit_files_are_sent_in_pieces_too(admin_client, applicant_client, reads):
    urls = _permit_files(admin_client, applicant_client)
    assert [admin_client.get(url).status_code for url in urls] == [404] * 4
    overwrite_stored("big", PDF)
    for url in urls:
        res = admin_client.get(url)
        assert (res.status_code, res.content, res.headers["cache-control"]) == (200, PDF, "private, no-store"), url
        assert res.headers["content-disposition"] == 'inline; filename="plan.pdf"'
    assert max(reads["sizes"]) <= 65536
    assert reads["closed"] == 4
