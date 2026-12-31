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
import subprocess
import threading
import zipfile

from fastapi import HTTPException
import pytest

from app.storage import document_privacy
from app.tenancy import tenant_context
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
    (b"%PDF-1.7 broken", "letter.pdf", "damaged and cannot be opened"),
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


# ------------------------------------------------------------------ limits on the work


def _clean(raw=None, name="note.docx"):
    from app.storage.document_privacy import without_private_details

    return without_private_details(name, raw or word())


def test_one_city_cannot_take_every_turn(monkeypatch):
    monkeypatch.setattr(document_privacy, "_TIMEOUT_SECONDS", 0)
    monkeypatch.setattr(document_privacy, "_CITY_SLOTS", {})
    monkeypatch.setattr(document_privacy, "run_limited", lambda *_, **__: subprocess.CompletedProcess([], 0, b"clean", b""))

    def fill(turns):
        with document_privacy._slot():
            if turns > 1:
                return fill(turns - 1)
            with pytest.raises(HTTPException) as busy:
                _clean()
            with tenant_context("oak", "tenant_oak"):
                return busy.value.status_code, _clean()

    with tenant_context("elm", "tenant_elm"):
        assert fill(2) == (503, b"clean")
        assert _clean() == b"clean"  # every turn was given back


def test_all_cities_together_wait_for_their_turn(monkeypatch):
    monkeypatch.setattr(document_privacy, "_TIMEOUT_SECONDS", 0)
    monkeypatch.setattr(document_privacy, "_CITY_SLOTS", {})
    monkeypatch.setattr(document_privacy, "_WORKER_SLOTS", threading.BoundedSemaphore(1))
    with document_privacy._slot(), tenant_context("oak", "tenant_oak"):
        with pytest.raises(HTTPException) as busy:
            _clean()
    assert busy.value.status_code == 503


def test_a_file_that_grows_too_much_is_refused(monkeypatch):
    monkeypatch.setattr(document_privacy, "_MAX_OUTPUT_BYTES", 100)
    with pytest.raises(HTTPException) as refused:
        _clean()
    assert (refused.value.status_code, "could not be removed" in refused.value.detail) == (400, True)


def test_the_worker_is_told_where_libraries_are_and_no_passwords(monkeypatch):
    given = []
    monkeypatch.setattr(document_privacy, "run_limited", lambda args, *_, env, **__: given.append(env) or subprocess.CompletedProcess(args, 0, b"clean", b""))
    monkeypatch.setattr(document_privacy.os, "environ", {"PATH": "/bin", "LANG": "C", "DB_PASSWORD": "secret"})
    assert document_privacy._in_worker("pdf", b"file") == b"clean"
    assert given == [{"PATH": "/bin", "LANG": "C"}]


@pytest.mark.parametrize("filters", [["/FlateDecode"], ["/ASCII85Decode", "/FlateDecode"]])
def test_a_photo_packed_again_inside_a_pdf_is_cleaned_and_still_opens(anon_client, complaint, filters):
    import base64
    import zlib

    from PIL import Image
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import ArrayObject, NameObject, NumberObject, StreamObject

    data = zlib.compress(picture(camera=SECRET))
    if len(filters) == 2:
        data = base64.a85encode(data) + b"~>"
    photo = StreamObject()
    photo._data = data
    photo.update({
        NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Image"),
        NameObject("/Width"): NumberObject(8), NameObject("/Height"): NumberObject(8), NameObject("/BitsPerComponent"): NumberObject(8),
        NameObject("/ColorSpace"): NameObject("/DeviceRGB"),
        NameObject("/Filter"): ArrayObject([NameObject(name) for name in [*filters, "/DCTDecode"]]),
    })
    writer = PdfWriter()
    writer.add_blank_page(200, 200)
    writer.root_object[NameObject("/Photo")] = writer._add_object(photo)
    raw = io.BytesIO()
    writer.write(raw)
    kept = PdfReader(io.BytesIO(sent(anon_client, complaint, raw.getvalue(), "photo.pdf"))).root_object["/Photo"].get_object()
    assert kept["/Filter"] == "/DCTDecode"
    assert SECRET.encode() not in kept._data
    Image.open(io.BytesIO(kept._data)).load()


def test_text_packed_twice_in_a_pdf_can_still_be_read(anon_client, complaint):
    import base64
    import zlib

    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import ArrayObject, DictionaryObject, NameObject, StreamObject

    text = StreamObject()
    text._data = base64.a85encode(zlib.compress(b"BT /F1 12 Tf 10 100 Td (Kept text) Tj ET")) + b"~>"
    text[NameObject("/Filter")] = ArrayObject([NameObject("/ASCII85Decode"), NameObject("/FlateDecode")])
    font = DictionaryObject({NameObject(f"/{key}"): NameObject(f"/{value}") for key, value in (("Type", "Font"), ("Subtype", "Type1"), ("BaseFont", "Helvetica"))})
    writer = PdfWriter()
    page = writer.add_blank_page(200, 200)
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})})
    page[NameObject("/Contents")] = writer._add_object(text)
    raw = io.BytesIO()
    writer.write(raw)
    kept = sent(anon_client, complaint, raw.getvalue(), "text.pdf")
    assert PdfReader(io.BytesIO(kept)).pages[0].extract_text().strip() == "Kept text"


def test_a_png_photo_with_nothing_after_it_is_kept_whole(anon_client, complaint):
    from PIL import Image

    png, raw = io.BytesIO(), io.BytesIO()
    Image.new("RGB", (8, 4), (1, 2, 3)).save(png, format="PNG")
    with zipfile.ZipFile(raw, "w") as parts:
        parts.writestr("[Content_Types].xml", "<Types/>")
        parts.writestr("word/media/image1.png", png.getvalue())
    with zipfile.ZipFile(io.BytesIO(sent(anon_client, complaint, raw.getvalue(), "a.docx"))) as parts:
        assert parts.read("word/media/image1.png") == png.getvalue()


def test_word_files_lose_what_png_photos_and_the_cover_page_say(anon_client, complaint):
    from PIL import Image, PngImagePlugin

    notes, png, raw = PngImagePlugin.PngInfo(), io.BytesIO(), io.BytesIO()
    notes.add_text("Author", SECRET)
    exif = Image.Exif()
    exif[271] = SECRET
    Image.new("RGB", (8, 4), (1, 2, 3)).save(png, format="PNG", pnginfo=notes, exif=exif.tobytes())
    with zipfile.ZipFile(raw, "w") as parts:
        parts.writestr("[Content_Types].xml", "<Types/>")
        parts.writestr("word/media/image1.png", png.getvalue() + SECRET.encode())
        parts.writestr("word/media/image2.bin", picture(camera=SECRET))
        parts.writestr("customXml/item1.xml", (
            "<CoverPageProperties><Abstract>Kept text</Abstract>"
            + "".join(f"<Company{name}>{SECRET}</Company{name}>" for name in ("Address", "Phone", "Fax", "Email")) + "</CoverPageProperties>"))
    kept = sent(anon_client, complaint, raw.getvalue(), "a.docx")
    assert SECRET.encode() not in everything_in(kept) and b"Kept text" in everything_in(kept)
    with zipfile.ZipFile(io.BytesIO(kept)) as parts:
        shown = Image.open(io.BytesIO(parts.read("word/media/image1.png")))
        assert (shown.size, shown.convert("RGB").getpixel((0, 0))) == ((8, 4), (1, 2, 3))
