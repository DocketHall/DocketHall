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

"""What a file says about the person who made it does not reach the complaint it is added to."""

import io
import zipfile

import pytest

from tests.support.complaints import attach, file_complaint, picture, staff, stored
from tests.support.payments import ok, sql

SECRET = "SecretPerson"


@pytest.fixture()
def complaint(anon_client):
    return file_complaint(anon_client)


def pdf(*, password="") -> bytes:
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, TextStringObject

    def names(**given):
        return {NameObject(f"/{key}"): NameObject(f"/{value}") for key, value in given.items()}

    writer = PdfWriter()
    for _ in range(2):
        writer.add_blank_page(200, 200)
    writer.add_metadata({"/Author": SECRET})
    xmp = DecodedStreamObject()
    xmp.set_data(f"<x>{SECRET}</x>".encode())
    xmp.update(names(Type="Metadata", Subtype="XML"))
    writer.root_object[NameObject("/Metadata")] = writer._add_object(xmp)
    note = DictionaryObject({**names(Type="Annot", Subtype="Text"), NameObject("/T"): TextStringObject(SECRET),
                             NameObject("/Contents"): TextStringObject("Kept note")})
    writer.add_annotation(0, {**note, NameObject("/Rect"): writer.pages[0].mediabox})
    if password:
        writer.encrypt(password)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def word() -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as parts:
        parts.writestr("[Content_Types].xml", "<Types/>")
        parts.writestr("docProps/core.xml", f"<creator>{SECRET}</creator>")
        parts.writestr("docProps/app.xml", f"<Company>{SECRET}</Company>")
        parts.writestr("word/document.xml", f'<w:document><w:ins w:author="{SECRET}"><w:t>Kept text</w:t></w:ins></w:document>')
        parts.writestr("word/_rels/settings.xml.rels", (
            '<Relationships><Relationship Id="r1" Type="http://example.com/relationships/attachedTemplate" '
            f'Target="file:///C:/Users/{SECRET}/Normal.dotm" TargetMode="External"/></Relationships>'))
        parts.writestr("word/media/image1.jpeg", picture(camera=SECRET))
    return out.getvalue()


def excel() -> bytes:
    from openpyxl import Workbook
    from openpyxl.comments import Comment

    book = Workbook()
    book.active["A1"] = "Kept cell"
    book.active["A1"].comment = Comment("Kept note", SECRET)
    book.properties.creator = SECRET
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def everything_in(raw: bytes) -> bytes:
    if not raw.startswith(b"PK"):
        return raw
    with zipfile.ZipFile(io.BytesIO(raw)) as parts:
        return b"".join(parts.read(name) for name in parts.namelist())


def sent(client, complaint, raw, name, **data) -> bytes:
    """What is stored once this file is added."""
    before = stored()
    ok(attach(client, complaint, raw, name, upload_token=complaint.get("upload_token", ""), **data))
    (kept,) = (data for key, data in stored().items() if key not in before)
    return kept


@pytest.mark.parametrize(("make", "name"), [(word, "note.docx"), (excel, "list.xlsx")])
def test_an_office_file_loses_its_author_and_keeps_its_contents(anon_client, complaint, make, name):
    assert SECRET.encode() in everything_in(make())
    kept = everything_in(sent(anon_client, complaint, make(), name))
    assert SECRET.encode() not in kept
    assert b"Kept" in kept


def test_a_cleaned_spreadsheet_still_opens(anon_client, complaint):
    from openpyxl import load_workbook

    cell = load_workbook(io.BytesIO(sent(anon_client, complaint, excel(), "list.xlsx"))).active["A1"]
    assert (cell.value, cell.comment.text) == ("Kept cell", "Kept note")


def test_a_pdf_loses_its_author_and_keeps_its_pages(anon_client, complaint):
    from pypdf import PdfReader

    assert pdf().count(SECRET.encode()) == 3
    kept = sent(anon_client, complaint, pdf(), "letter.pdf")
    assert SECRET.encode() not in kept
    pages = PdfReader(io.BytesIO(kept)).pages
    assert len(pages) == 2
    assert pages[0]["/Annots"][0].get_object()["/Contents"] == "Kept note"


def test_a_cleaned_pdf_is_titled_from_its_name_and_still_says_it_is_pdf_ua(anon_client, complaint):
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import DecodedStreamObject, NameObject

    writer = PdfWriter(clone_from=io.BytesIO(pdf()))
    writer.add_metadata({"/Title": f"Letter from {SECRET}"})
    xmp = DecodedStreamObject()
    xmp.set_data(f"<x><dc:creator>{SECRET}</dc:creator><pdfuaid:part>1</pdfuaid:part></x>".encode())
    writer.root_object[NameObject("/Metadata")] = writer._add_object(xmp)
    raw = io.BytesIO()
    writer.write(raw)

    kept = sent(anon_client, complaint, raw.getvalue(), "Fence & gate_photos.pdf")
    assert SECRET.encode() not in kept
    cleaned = PdfReader(io.BytesIO(kept))
    title = cleaned.metadata.title
    assert title and "photos" in title and "_" not in title and ".pdf" not in title
    assert cleaned.root_object["/ViewerPreferences"]["/DisplayDocTitle"]
    described = cleaned.root_object["/Metadata"].get_object().get_data()
    assert b"<pdfuaid:part>1</pdfuaid:part>" in described
    assert cleaned.xmp_metadata.dc_title["x-default"] == title


def test_a_photo_inside_a_document_stays_the_right_way_up(anon_client, complaint):
    from PIL import Image

    exif = Image.Exif()
    exif[271], exif[274] = SECRET, 6
    photo, raw = io.BytesIO(), io.BytesIO()
    Image.new("RGB", (8, 4)).save(photo, format="JPEG", exif=exif.tobytes())
    with zipfile.ZipFile(raw, "w") as parts:
        parts.writestr("[Content_Types].xml", "<Types/>")
        parts.writestr("word/media/image1.jpg", photo.getvalue())
    with zipfile.ZipFile(io.BytesIO(sent(anon_client, complaint, raw.getvalue(), "a.docx"))) as parts:
        kept = Image.open(io.BytesIO(parts.read("word/media/image1.jpg")))
    assert dict(kept.getexif()) == {274: 6}


@pytest.mark.parametrize(("raw", "name", "advice"), [
    (b"\x00\x00\x00\x18ftypheic" + b"\x00" * 16, "IMG_1.HEIC", "as a JPEG"),
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 16, "note.doc", "as a PDF, .docx or .xlsx"),
    (b"%PDF-1.7 broken", "letter.pdf", "photo or screenshot"),
    (b"PK\x03\x04 broken", "note.docx", "photo or screenshot"),
    (pdf(password="open sesame"), "letter.pdf", "without the password"),
], ids=["iphone photo", "old word file", "damaged pdf", "damaged word file", "locked pdf"])
def test_a_file_that_cannot_be_cleaned_is_refused_with_advice(anon_client, complaint, raw, name, advice):
    before = stored()
    res = attach(anon_client, complaint, raw, name, upload_token=complaint["upload_token"])
    assert res.status_code == 400
    assert advice in res.json()["detail"]
    assert stored() == before


def test_evidence_staff_add_is_cleaned_and_their_own_notice_is_left_alone(api_app, complaint):
    clerk, case = staff(api_app, "complaints.manage"), {"id": complaint["id"]}
    assert SECRET.encode() not in sent(clerk, case, pdf(), "letter.pdf", doc_category="evidence")
    raw = pdf()
    assert sent(clerk, case, raw, "notice.pdf", doc_category="notice_of_violation") == raw


def test_the_recorded_size_is_that_of_the_cleaned_file(anon_client, complaint):
    kept = sent(anon_client, complaint, pdf(), "letter.pdf")
    assert sql("SELECT size_bytes FROM complaint_documents") == (len(kept),)
