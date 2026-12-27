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

"""Files attached to an agenda are copied into its packet: how much of each, and what is said when one cannot be read."""

import csv
import io
import re
import struct
import threading
import zipfile
import zlib
from http.server import BaseHTTPRequestHandler, HTTPServer

import pymupdf
import pytest
from openpyxl import Workbook
from PIL import Image

from app.modules.agendas.agenda_pdf import doc_renderers, packet_and_minutes

SECRET = "s3-internal-host"


def workbook(*sheets) -> bytes:
    book, out = Workbook(), io.BytesIO()
    book.remove(book.active)
    for number, rows in enumerate(sheets, 1):
        sheet = book.create_sheet(f"Sheet{number}")
        for row in rows:
            sheet.append(row)
    book.save(out)
    return out.getvalue()


def archive(**files) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return out.getvalue()


def slides(*texts) -> bytes:
    names = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
    return archive(**{f"ppt/slides/slide{n}.xml": f"<p:sld {names}><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:sld>" for n, text in enumerate(texts, 1)})


def word(text) -> bytes:
    names = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    return archive(**{"word/document.xml": f"<w:document {names}><w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>"})


OFFICE = {
    "DOCX": (doc_renderers.render_docx_body_html, word("Budget")),
    "XLSX": (doc_renderers.render_xlsx_body_html, workbook([["Budget"], ["1"]])),
    "PPTX": (doc_renderers.render_pptx_body_html, slides("Budget")),
}


def padded(data, *extra) -> bytes:
    out = io.BytesIO(data)
    with zipfile.ZipFile(out, "a", zipfile.ZIP_DEFLATED) as zf:
        for name, content in extra:
            zf.writestr(name, content)
    return out.getvalue()


@pytest.mark.parametrize("extra", [
    [(f"extra/{n}.txt", "x") for n in range(500)],
    [("extra/large.bin", bytes(11 * 1024 * 1024))],
    [(f"extra/{n}.bin", bytes(9 * 1024 * 1024)) for n in range(3)],
], ids=["too many parts", "one large part", "large in all"])
@pytest.mark.parametrize("kind", OFFICE)
def test_an_office_file_that_unpacks_to_too_much_is_not_read(kind, extra):
    render, data = OFFICE[kind]
    assert "Budget" in render(data)
    refused = render(padded(data, *extra))
    assert "Unable to read" in refused and "Budget" not in refused


@pytest.mark.parametrize("kind", OFFICE)
def test_a_damaged_office_file_does_not_show_the_error(kind, monkeypatch):
    def fail(_):
        raise OSError(SECRET)

    monkeypatch.setattr(doc_renderers, "check_unpacked_size", fail)
    html = OFFICE[kind][0](OFFICE[kind][1])
    assert "Unable to read" in html and SECRET not in html


def test_a_damaged_picture_does_not_show_the_error(monkeypatch):
    def fail(_):
        raise OSError(SECRET)

    monkeypatch.setattr(doc_renderers, "_image_bytes_to_png_b64", fail)
    monkeypatch.setattr(doc_renderers, "html_to_pdf_bytes", lambda html, **_: html)
    html = doc_renderers.render_image_pdf({"position": 1}, {"position": 1, "title": "Map", "filename": "map.png"}, b"")
    assert "Unable to embed" in html and SECRET not in html


def test_a_workbook_shows_ten_sheets():
    html = doc_renderers.render_xlsx_body_html(workbook(*[[[f"Page{n}-"]] for n in range(1, 12)]))
    assert "Page10-" in html and "Page11-" not in html
    assert "truncated to first 10 sheets" in html


def test_a_presentation_shows_a_hundred_and_fifty_slides():
    html = doc_renderers.render_pptx_body_html(slides(*[f"Slide{n}-" for n in range(1, 152)]))
    assert "Slide150-" in html and "Slide151-" not in html
    assert "truncated to first 150 slides" in html


def as_csv(rows) -> bytes:
    out = io.StringIO()
    csv.writer(out).writerows(rows)
    return out.getvalue().encode()


@pytest.mark.parametrize("render", [
    lambda rows: doc_renderers.render_xlsx_body_html(workbook(rows)), lambda rows: doc_renderers.render_csv_body_html(as_csv(rows)),
], ids=["spreadsheet", "csv"])
def test_a_table_shows_a_thousand_rows_and_a_thousand_letters_a_cell(render):
    html = render([[f"Row{n}-", "x" * 1500 if n == 1 else ""] for n in range(1, 1003)])
    assert "Row1000-" in html and "Row1001-" not in html
    assert "truncated to first 1000 rows" in html
    assert max(map(len, re.findall("x+", html))) == 1000


def test_a_long_csv_is_not_read_to_its_end(monkeypatch):
    read, real = [], csv.reader

    def counting(lines):
        for row in real(lines):
            read.append(1)
            yield row

    monkeypatch.setattr(doc_renderers.csv, "reader", counting)
    doc_renderers.render_csv_body_html(b"\n" * 50_000)
    assert len(read) <= 2 * doc_renderers._MAX_SCANNED_ROWS + 2


def test_a_picture_that_would_unpack_to_too_much_is_refused(monkeypatch):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    claims_64_megapixels = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 8000, 8000, 8, 2, 0, 0, 0)) + chunk(b"IDAT", b"junk"))
    with pytest.raises(Image.DecompressionBombError):
        doc_renderers._image_bytes_to_png_b64(claims_64_megapixels)


def test_a_document_cannot_make_the_server_fetch_anything():
    asked = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        address = f"http://127.0.0.1:{server.server_port}"
        pdf = doc_renderers.html_to_pdf_bytes(f'<p>Budget</p><img src="{address}/a.png" alt=""><div style="background: url({address}/b.png)">x</div>')
    finally:
        server.shutdown()
        server.server_close()
    assert pdf.startswith(b"%PDF")
    assert asked == []


@pytest.fixture()
def packet(monkeypatch):
    """Builds a packet from (type, name, contents) attachments and returns its text before it becomes a PDF."""
    monkeypatch.setattr(packet_and_minutes, "html_to_pdf_bytes", lambda html, **_: html)

    def build(*attachments):
        documents = [{"id": n, "position": n, "title": name, "filename": name, "doc_type": kind, "object_key": str(n)}
                     for n, (kind, name, _) in enumerate(attachments, 1)]

        def fetch(key):
            contents = attachments[int(key) - 1][2]
            if isinstance(contents, Exception):
                raise contents
            return contents

        agenda = {"id": 1, "title": "Meeting", "items": [{"position": 1, "title": "Budget", "documents": documents}]}
        return packet_and_minutes.build_agenda_packet_pdf(agenda, fetch)

    return build


def test_a_packet_stops_copying_attachments_when_it_is_full(packet, monkeypatch):
    monkeypatch.setattr(packet_and_minutes, "_MAX_PACKET_HTML_CHARS", 1000)
    html = packet(("TEXT", "a.txt", b"First " * 300), ("TEXT", "b.txt", b"Second"), ("PDF", "c.pdf", b"%PDF-"))
    assert "First" in html and "Second" not in html
    assert html.count("Packet truncated") == 1
    assert "separate file" in html  # a PDF is only linked, so it is always listed


def test_a_packet_says_how_long_a_linked_pdf_is(packet):
    letter = pymupdf.open()
    letter.new_page()
    html = packet(("PDF", "a.pdf", letter.tobytes()), ("PDF", "b.pdf", b"%PDF-"))
    assert html.count("this packet (PDF, 1 page).") == 1
    assert html.count("this packet (PDF, page count unknown).") == 1


def test_a_packet_is_full_at_four_million_letters(packet):
    page = ("TEXT", "a.txt", b"x" * 290_000)
    assert "Packet truncated" not in packet(*[page] * 14)
    assert packet(*[page] * 15).count("Packet truncated") == 1


@pytest.mark.parametrize("kind", ["PDF", "TEXT", "CSV", "XLSX", "PNG"])
def test_an_attachment_that_cannot_be_fetched_does_not_show_the_error(packet, kind):
    html = packet((kind, "plan", RuntimeError(SECRET)), ("TEXT", "b.txt", b"Second"))
    assert f"Could not embed {kind} (plan)" in html
    assert SECRET not in html and "Second" in html
