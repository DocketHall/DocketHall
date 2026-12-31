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

"""Files can hold characters that PostgreSQL refuses: NUL, and half of a surrogate pair."""

import io
import zipfile

import pymupdf
import pytest

from app.modules.agendas.schema import extract_pdf_text
from app.modules.codification import url_discovery
from app.pdf import ocr
from app.pdf.check import check_pdf_compliance
from app.registry.tool_helpers import extract_document_text
from tests.support.agendas import make_agenda
from tests.support.payments import sql
from tests.support.questions import agree

LINE = "The council will consider the contract for snow removal at its next meeting"
WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def damaged_pdf() -> bytes:
    """A PDF with both in its text, its bookmark and its title."""
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 72), LINE)
        doc.set_toc([[1, "Intro", 1]])
        shown = LINE.encode().hex()
        doc.update_stream(page.get_contents()[0], f"BT /helv 11 Tf 72 700 Td <{shown}00> Tj ET".encode())
        for xref in range(1, doc.xref_length()):
            if "/Title" in doc.xref_object(xref):
                doc.xref_set_key(xref, "Title", "<FEFF004100000042D800>")
        return doc.tobytes()


def assert_can_be_saved(text: str) -> None:
    assert text and "\x00" not in text
    text.encode("utf-8")


def test_the_text_and_bookmarks_of_a_pdf():
    pdf = damaged_pdf()
    read = ocr.extract_pdf_document(pdf, enable_ocr=False)
    [[_, bookmark, _]] = read["toc"]
    for text in (read["pages_text"][0], bookmark, *read["line_styles"], extract_pdf_text(pdf)):
        assert_can_be_saved(text)
    assert LINE in read["pages_text"][0]
    assert LINE in extract_document_text("packet.pdf", "application/pdf", pdf)[0]
    assert_can_be_saved(str([check["detail"] for check in check_pdf_compliance(pdf)["checks"]]))


def test_a_text_file():
    text, _ = extract_document_text("notes.txt", "text/plain", b"Snow\x00 removal \xff")
    assert text == "Snow\ufffd removal \ufffd"


def test_a_word_file():
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w") as archive:
        archive.writestr("word/document.xml", "<body><p>Snow removal</p></body>")
    assert extract_document_text("notes.docx", WORD, file.getvalue()) == ("Snow removal", False)


def test_a_scanned_page(monkeypatch):
    with pymupdf.open() as doc:
        doc.new_page().draw_rect((10, 10, 200, 200))
        scan = doc.tobytes()
    monkeypatch.setattr(ocr, "_tesseract_available", lambda: True)
    monkeypatch.setattr(ocr, "_ocr_single_image", lambda *_a, **_k: "Snow\x00 removal")
    assert ocr.extract_pdf_document(scan)["pages_text"] == ["Snow\ufffd removal"]


def test_a_web_page_with_links_to_the_code(monkeypatch):
    monkeypatch.setattr(url_discovery, "_open_public_url", lambda url, *_a, **_k: (url, b"<title>Code\x00</title>"))
    assert_can_be_saved(url_discovery._fetch_public_html("https://city.example/code")[1])


@pytest.mark.parametrize("kind", ["packet", "minutes"])
def test_an_uploaded_packet_is_saved_with_its_text(admin_client, kind):
    agenda = make_agenda(admin_client)
    res = agree(
        admin_client, "POST",
        f"/api/agendas/{agenda['id']}/{kind}-pdf", files={"file": ("packet.pdf", damaged_pdf(), "application/pdf")},
        reason="Only a scan exists",
    )
    assert res.status_code < 300, res.text
    text, = sql(f"SELECT uploaded_{kind}_text FROM agendas WHERE id = %s", agenda["id"])
    assert LINE in text
