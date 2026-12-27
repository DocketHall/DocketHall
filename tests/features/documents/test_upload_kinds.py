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

"""Uploads are checked by the kind of file they are for. Each of these used to be taken, or refused without saying what to send."""

import pytest

from app.storage.file_types import AGENDA_PDF
from tests.support.agendas import make_agenda
from tests.support.assistant import sql
from tests.support.payments import ok
from tests.support.permits import make_contractor
from tests.support.website import picture

INSURANCE = "Send a PDF, PNG or JPG file"


@pytest.mark.parametrize("name", ["policy.txt", "policy.csv", "policy.docx", "policy", "policy.pdf.txt"])
def test_proof_of_insurance_is_a_document_or_a_picture(admin_client, name):
    contractor = make_contractor(admin_client)["id"]
    for path in ("coi", "documents"):
        res = admin_client.post(f"/api/permits/contractors/{contractor}/{path}", files={"file": (name, b"Insured", "text/plain")})
        assert (res.status_code, res.json()["detail"]) == (400, INSURANCE)
    assert sql("SELECT count(*) FROM contractor_documents") == [(0,)]


def test_one_kind_of_file_is_named_alone():
    assert AGENDA_PDF.refusal == "Send a PDF file"


def test_a_photo_of_the_policy_is_taken(admin_client):
    contractor = make_contractor(admin_client)["id"]
    ok(admin_client.post(f"/api/permits/contractors/{contractor}/coi", files={"file": ("Policy.JPG", picture("JPEG"))}), 201)


@pytest.mark.parametrize(("name", "raw", "message"), [
    ("cut.png", picture("PNG")[:45], "This picture is damaged"),
    ("page.txt", b"<script>alert(1)</script>", "File is not valid plain text"),
    ("page.md", b"<script>alert(1)</script>", "File is not valid plain text"),
    ("slides.pptx", b"not slides", "File is not a valid PPTX"),
    ("slides.pptx", b"PK\x03\x04", "This file is damaged"),
    ("plan.dwg", b"AC1032", "Send a PDF, DOCX, XLSX, PPTX, CSV, PNG, JPG, TXT or MD file"),
])
def test_an_agenda_attachment_is_opened_like_any_other_upload(admin_client, name, raw, message):
    agenda = make_agenda(admin_client, "Budget")
    url = f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}/documents"
    res = admin_client.post(url, files={"file": (name, raw)}, data={"title": "Attachment"})
    assert res.status_code == 400 and res.json()["detail"].startswith(message), res.text


def test_notes_written_in_markdown_are_attached(admin_client):
    agenda = make_agenda(admin_client, "Budget")
    url = f"/api/agendas/{agenda['id']}/items/{agenda['items'][0]['id']}/documents"
    ok(admin_client.post(url, files={"file": ("notes.md", b"# Notes")}), 201)
    assert sql("SELECT filename, content_type FROM agenda_documents") == [("notes.md", "text/markdown")]


def test_pictures_are_refused_in_the_same_words_everywhere(admin_client):
    album = ok(admin_client.post("/api/gallery/albums", json={"title": "Parade"}), 201)["id"]
    photo = admin_client.post(f"/api/gallery/albums/{album}/photos", files={"file": ("a.png", b"not a picture at all")}, data={"alt_text": "Band"})
    assert (photo.status_code, photo.json()["detail"]) == (400, "Send a PNG, JPG, WEBP or GIF file")
