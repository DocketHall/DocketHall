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

"""Repairing a PDF keeps its tags, links, form fields, language and title, and never breaks a signature."""

import base64
import io
import shutil

import pymupdf
import pytest
from fastapi import HTTPException
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, NumberObject, TextStringObject

from app.pdf.check_tags import analyze_structure
from app.pdf.ua import render_pdf_ua
from app.pdf_accessibility import remediate
from tests.support.integrations import stored
from tests.support.payments import ok, sql
from tests.support.questions import agree
from tests.support.uploads import limit_size

SIGNED = "has a digital signature"


def picture_of_text() -> str:
    image = Image.new("L", (1200, 1500), 255)
    ImageDraw.Draw(image).text((40, 60), "Trash pickup moves to Wednesday next week", fill=0, font=ImageFont.load_default(size=44))
    out = io.BytesIO()
    image.save(out, format="PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


def rich_pdf(scanned_page: bool) -> bytes:
    """A tagged Spanish PDF with links, a bookmark and a filled form field; with a picture-only second page if asked."""
    scan = f'<div style="break-before: page"><img src="{picture_of_text()}" alt="A notice" style="width: 16cm"></div>'
    html = (
        "<h1>Water rates</h1>"
        '<p><a href="https://example.org/rates">The rate table</a> and <a href="#more">more below</a>.</p>'
        '<h2 id="more">More</h2><p>Pay at the desk.</p>'
        f"{scan if scanned_page else ''}"
    )
    with pymupdf.open(stream=render_pdf_ua("Water rates", html, lang="es"), filetype="pdf") as doc:
        field = pymupdf.Widget()
        field.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        field.field_name, field.field_label, field.field_value = "account", "Account number", "A-1001"
        field.rect = pymupdf.Rect(72, 700, 250, 720)
        doc[0].add_widget(field)
        return doc.tobytes()


def what_is_in(raw: bytes) -> dict:
    reader = PdfReader(io.BytesIO(raw))
    structure = analyze_structure(reader)
    with pymupdf.open(stream=raw, filetype="pdf") as doc:
        return {
            "tagged": "/StructTreeRoot" in reader.root_object and bool(reader.root_object["/MarkInfo"]["/Marked"]),
            "tags": (structure["content_refs"], structure["headings"], [f["alt"] for f in structure["figures"]]),
            "links": [(link.get("uri"), link.get("page")) for page in doc for link in page.get_links()],
            "fields": [(w.field_name, w.field_label, w.field_value) for page in doc for w in page.widgets()],
            "language": str(reader.root_object.get("/Lang")),
            "bookmarks": [entry[:2] for entry in doc.get_toc()],
        }


@pytest.mark.parametrize("scanned_page", [
    pytest.param(False, id="details"),
    pytest.param(True, id="ocr", marks=pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract binary not installed")),
])
def test_a_repair_keeps_tags_links_form_fields_and_language(scanned_page):
    raw = rich_pdf(scanned_page)
    before = what_is_in(raw)
    assert before["tagged"] and len(before["links"]) == 2 and before["fields"] and before["bookmarks"]

    out, _, _, actions = remediate.remediate_pdf_bytes(raw, title="Water rates 2027")

    assert what_is_in(out) == before
    assert any("OCR text layer" in a for a in actions) is scanned_page
    assert PdfReader(io.BytesIO(out)).metadata.title == "Water rates 2027"
    with pymupdf.open(stream=out, filetype="pdf") as doc:
        assert doc.metadata["title"] == "Water rates 2027"


def test_the_title_that_readers_show_is_changed_too():
    """The XMP metadata holds the title that Acrobat and others show."""
    out, *_ = remediate.remediate_pdf_bytes(rich_pdf(False), title="Rates & fees <2027>")
    xmp = PdfReader(io.BytesIO(out)).xmp_metadata
    assert xmp.dc_title == {"x-default": "Rates & fees <2027>"}


def titled(title: str) -> bytes:
    with pymupdf.open() as doc:
        doc.new_page().insert_text((60, 80), "The hearing on water rates is on March 3.")
        doc.set_metadata({"title": title})
        return doc.tobytes()


@pytest.mark.parametrize(("own", "kept"), [("Water rate hearing", "Water rate hearing"), ("Microsoft Word - a.docx", "scan_0042"), ("", "scan_0042")])
def test_an_uploaded_file_keeps_a_good_title_of_its_own(admin_client, own, kept):
    res = ok(admin_client.post("/api/pdf/remediate", files={"file": ("scan_0042.pdf", titled(own), "application/pdf")}))
    assert PdfReader(io.BytesIO(base64.b64decode(res["pdf_base64"]))).metadata.title == kept


def signature_pdf(signed: bool, nested: bool = False) -> bytes:
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(titled(""))))
    field = DictionaryObject({NameObject("/T"): TextStringObject("Signature1"), NameObject("/FT"): NameObject("/Sig")})
    if signed:
        field[NameObject("/V")] = writer._add_object(DictionaryObject({NameObject("/Type"): NameObject("/Sig")}))
    ref = writer._add_object(field)
    if nested:
        del field["/FT"]
        ref = writer._add_object(DictionaryObject({
            NameObject("/T"): TextStringObject("group"), NameObject("/FT"): NameObject("/Sig"),
            NameObject("/Kids"): ArrayObject([ref]),
        }))
    writer._root_object[NameObject("/AcroForm")] = DictionaryObject({
        NameObject("/Fields"): ArrayObject([ref]), NameObject("/SigFlags"): NumberObject(3),
    })
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


@pytest.mark.parametrize("nested", [False, True])
def test_a_signed_file_is_not_changed(nested):
    with pytest.raises(HTTPException) as refused:
        remediate.remediate_pdf_bytes(signature_pdf(True, nested), title="Agreement")
    assert refused.value.status_code == 400 and SIGNED in refused.value.detail


def test_a_stored_signed_file_stays_as_it_is(admin_client):
    number = ok(agree(admin_client, "POST", "/api/notices", json={"title": "Agreement", "body": "Text"}), 201)["id"]
    ok(agree(admin_client, "POST", f"/api/notices/{number}/attachment", files={"file": ("a.pdf", signature_pdf(True), "application/pdf")},
                         reason="A test run"))
    files = stored()
    refused = admin_client.post("/api/pdf/audit/remediate", json={"source_type": "notice", "source_id": number})
    assert refused.status_code == 400 and SIGNED in refused.json()["detail"]
    assert stored() == files
    assert sql("SELECT count(*) FROM pdf_original_versions")[0] == 0


@pytest.mark.parametrize(("limit", "message"), [(100, "Stored PDF exceeds"), (len(titled("")), "repaired file would not be")],
                         # The size of the file differs a little each time, and every worker must give the test the same name.
                         ids=["stored", "repaired"])
def test_a_stored_file_too_large_to_repair_is_refused_without_a_question(admin_client, monkeypatch, limit, message):
    number = ok(agree(admin_client, "POST", "/api/notices", json={"title": "Agreement", "body": "Text"}), 201)["id"]
    ok(agree(admin_client, "POST", f"/api/notices/{number}/attachment", files={"file": ("a.pdf", titled(""), "application/pdf")},
             reason="A test run"))
    limit_size(monkeypatch, "PDF_TO_CHECK", limit)
    refused = admin_client.post("/api/pdf/audit/remediate", json={"source_type": "notice", "source_id": number})
    assert refused.status_code == 413 and message in refused.json()["detail"]


def test_an_empty_signature_field_does_not_stop_a_repair():
    out, *_ = remediate.remediate_pdf_bytes(signature_pdf(False), title="Agreement")
    assert "Signature1" in PdfReader(io.BytesIO(out)).get_fields()


def test_a_repair_that_would_pass_the_size_limit_changes_nothing(monkeypatch):
    limit_size(monkeypatch, "PDF_TO_CHECK", 100)
    with pytest.raises(HTTPException) as refused:
        remediate.remediate_pdf_bytes(titled(""), title="Agreement")
    assert refused.value.status_code == 413


def test_a_repair_exactly_at_the_size_limit_is_kept(monkeypatch):
    pdf = titled("")
    run = remediate._run_repair_job
    repaired = run("update_details", pdf, title="Agreement", language="", fallback_title="")
    monkeypatch.setattr(remediate, "_run_repair_job", lambda job, *a, **kw: repaired if job == "update_details" else run(job, *a, **kw))
    limit_size(monkeypatch, "PDF_TO_CHECK", len(repaired[1]))
    assert remediate.remediate_pdf_bytes(pdf, title="Agreement")[0] == repaired[1]


@pytest.mark.parametrize(("own", "used"), [("Water rate hearing", "Water rate hearing"), ("Microsoft Word - a.docx", "scan_0042.pdf"), ("", "scan_0042.pdf")])
def test_a_record_known_only_by_its_file_name_keeps_the_title_in_the_pdf(admin_client, own, used):
    """The name of a record's file is its only name in the list, and must not become the title of the PDF or of its web page."""
    record = ok(agree(admin_client, "POST", "/api/records", json={"title": "Hearings"}), 201)["id"]
    file = {"file": ("scan_0042.pdf", titled(own), "application/pdf")}
    added = ok(agree(admin_client, "POST", f"/api/records/{record}/files", files=file, reason="Made-up test file"), 201)
    number = added["files"][0]["id"]
    page = ok(admin_client.get(f"/api/pdf/audit/record/{number}/html"))
    assert page["title"] == used and f"<h1>{used}</h1>" in page["html"]
    ok(agree(admin_client, "POST", "/api/pdf/audit/remediate", json={"source_type": "record", "source_id": number}))
    with pymupdf.open(stream=admin_client.get(f"/api/pdf/audit/record/{number}/file").content, filetype="pdf") as doc:
        assert doc.metadata["title"] == used


def test_a_title_typed_for_a_record_replaces_the_one_in_the_pdf():
    assert remediate.pdf_to_accessible_html(titled("Water rate hearing"), title=" Hearing of March 3 ")["title"] == "Hearing of March 3"
    assert remediate.pdf_to_accessible_html(titled(""))["title"] == "Accessible Document View"
