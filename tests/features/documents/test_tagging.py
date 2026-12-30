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

"""Tagging."""

from __future__ import annotations

from app.modules.agendas.agenda_pdf.packet_and_minutes import build_agenda_packet_pdf
from app.pdf.check import check_pdf_compliance
from app.pdf_accessibility.remediate import remediate_pdf_bytes
from app.pdf.ua import data_table_html
from app.pdf.ua import kv_table_html
from app.pdf.ua import render_pdf_ua
from openpyxl import Workbook
from pypdf import PdfReader
from pypdf import PdfWriter
from pypdf.generic import BooleanObject
from pypdf.generic import DictionaryObject
from pypdf.generic import NameObject
from pypdf.generic import TextStringObject
from unittest import mock
import io
import os
import pathlib
import tempfile
import unittest
import zipfile


def _nodes(pdf: bytes) -> list[tuple[str, str]]:
    """(role, alt) for every structure element, in reading order."""
    out: list[tuple[str, str]] = []

    def walk(node):
        node = node.get_object() if hasattr(node, "get_object") else node
        if isinstance(node, list):
            for child in node:
                walk(child)
        elif isinstance(node, dict):
            if "/S" in node:
                out.append((str(node["/S"])[1:], str(node.get("/Alt") or "")))
            if "/K" in node:
                walk(node["/K"])

    walk(PdfReader(io.BytesIO(pdf)).trailer["/Root"]["/StructTreeRoot"])
    return out

def _text(pdf: bytes) -> str:
    return " ".join(" ".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(pdf)).pages).split())

def _uris(pdf: bytes) -> list[str]:
    out = []
    for page in PdfReader(io.BytesIO(pdf)).pages:
        for ref in page.get("/Annots") or []:
            action = ref.get_object().get("/A")
            if action and action.get("/URI"):
                out.append(str(action["/URI"]))
    return out

def _make_pdf(*, mark_info: bool = False, struct_tree: bool = False, title: str = "Test Doc", lang: str = "en-US") -> bytes:
    w = PdfWriter()
    w.add_blank_page(width=612, height=792)
    if title:
        w.add_metadata({"/Title": title})
    if lang:
        w._root_object[NameObject("/Lang")] = TextStringObject(lang)
    if mark_info:
        mi = DictionaryObject()
        mi[NameObject("/Marked")] = BooleanObject(True)
        w._root_object[NameObject("/MarkInfo")] = mi
    if struct_tree:
        st = DictionaryObject()
        st[NameObject("/Type")] = NameObject("/StructTreeRoot")
        w._root_object[NameObject("/StructTreeRoot")] = st
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()

def _make_sample_xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Budget"
    ws.append(["Category", "Amount"])
    ws.append(["Streets", "$12,500"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()

def _make_sample_pptx() -> bytes:
    buf = io.BytesIO()
    slide_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<p:cSld><p:spTree><p:sp><p:txBody>'
        '<a:p><a:r><a:t>Capital Improvement Plan</a:t></a:r></a:p>'
        '<a:p><a:r><a:t>Phase 1 Road Overlay</a:t></a:r></a:p>'
        '</p:txBody></p:sp></p:spTree></p:cSld></p:sld>'
    )
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("ppt/slides/slide1.xml", slide_xml)
    return buf.getvalue()


class TaggingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import generate_pdf_ua_samples as samples
        import pdf_ua_fixtures as fixtures

        cls.fixtures = fixtures
        cls.tmp = tempfile.TemporaryDirectory()
        with mock.patch.dict(os.environ, {"APP_BASE_URL": samples.BASE_URL}):
            cls.paths = {p.name: p for p in samples.generate_samples(pathlib.Path(cls.tmp.name))}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def pdf(self, name: str) -> bytes:
        return self.paths[name].read_bytes()

    def test_every_generated_document_passes_the_tag_tree_checks(self):
        from validate_pdf_ua_tree import validate_pdf

        for name, path in self.paths.items():
            with self.subTest(name):
                self.assertEqual(validate_pdf(path, use_verapdf=False)["issues"], [])

    def test_packet_with_a_pdf_attachment_stays_tagged_and_links_to_it(self):
        pdf = self.pdf("agenda_packet.pdf")
        roles = [role for role, _ in _nodes(pdf)]
        for role in ("H2", "H3", "L", "Table", "TH", "Figure", "Link"):
            self.assertIn(role, roles)
        self.assertIn("PDF, 1 page", _text(pdf))
        self.assertIn("https://city.example.gov/api/agendas/public/7/documents/1/file", _uris(pdf))

    def test_header_cells_say_whether_they_head_a_column_or_a_row(self):
        def scopes(name: str) -> list[str]:
            objects = PdfWriter(clone_from=PdfReader(io.BytesIO(self.pdf(name))))._objects
            return [str(o["/A"]["/Scope"]) for o in objects if isinstance(o, DictionaryObject) and o.get("/S") == "/TH"]

        # The split spreadsheet's repeated first column heads its rows
        self.assertEqual(set(scopes("agenda_packet.pdf")), {"/Column", "/Row"})
        self.assertEqual(set(scopes("compliance_certificate.pdf")), {"/Row"})
        self.assertEqual(set(scopes("utility_statement.pdf")), {"/Column", "/Row"})

    def test_header_cell_ids_are_listed_where_a_reader_looks_them_up(self):
        root = PdfReader(io.BytesIO(self.pdf("agenda_packet.pdf"))).trailer["/Root"]["/StructTreeRoot"]
        names = root["/IDTree"]["/Names"]
        listed = {str(key): value.get_object() for key, value in zip(names[::2], names[1::2], strict=True)}
        self.assertEqual(list(listed), sorted(listed))
        for key, element in listed.items():
            self.assertEqual(str(element["/ID"]), key)
        objects = PdfWriter(clone_from=PdfReader(io.BytesIO(self.pdf("agenda_packet.pdf"))))._objects
        cells = [o for o in objects if isinstance(o, DictionaryObject) and o.get("/S") == "/TD" and "/A" in o]
        named = {str(h) for cell in cells for h in cell["/A"].get("/Headers", [])}
        self.assertTrue(named)
        self.assertLessEqual(named, set(listed))

    def test_a_packet_shows_resolutions_and_web_versions_as_text(self):
        text = " ".join(" ".join(p.extract_text() for p in PdfReader(self.paths["agenda_packet_with_inline_documents.pdf"]).pages).split())
        for words in ("RESOLUTION NO. 2027-01", "ORDINANCE NO. 2027-02", "The setback on Lake Street is 12 feet.", "Most neighbors agree."):
            self.assertIn(words, text)
        roles = [role for role, _ in _nodes(self.pdf("agenda_packet_with_inline_documents.pdf"))]
        self.assertEqual(roles.count("H5"), 3, "two sections of the ordinance and a part of the survey, one level under their titles")

    def test_packet_keeps_image_descriptions_of_attachments(self):
        alts = [alt for role, alt in _nodes(self.pdf("agenda_packet.pdf")) if role == "Figure"]
        self.assertEqual(
            alts,
            [self.fixtures.DOCX_IMAGE_ALT, self.fixtures.PPTX_IMAGE_ALT, self.fixtures.AGENDA_IMAGE_ALT],
        )

    def test_word_attachment_keeps_headings_lists_table_and_alt_text(self):
        pdf = self.pdf("attachment_docx.pdf")
        nodes = _nodes(pdf)
        roles = [role for role, _ in nodes]
        for role in ("H1", "H2", "H3", "L", "LI", "Table", "TH", "Figure"):
            self.assertIn(role, roles)
        self.assertIn(("Figure", self.fixtures.DOCX_IMAGE_ALT), nodes)
        text = _text(pdf)
        self.assertIn("(a) First condition", text)
        self.assertIn("(b) Second condition", text)

    def test_slide_title_becomes_a_heading_and_picture_keeps_alt_text(self):
        pdf = self.pdf("attachment_pptx.pdf")
        self.assertIn("Slide 1: Drainage project", _text(pdf))
        self.assertIn(("Figure", self.fixtures.PPTX_IMAGE_ALT), _nodes(pdf))

    def test_wide_spreadsheet_keeps_every_column_and_finds_the_header_row(self):
        pdf = self.pdf("attachment_xlsx.pdf")
        text = _text(pdf).replace("- ", "-")
        for i in range(1, 15):
            self.assertIn(f"value-{i}", text)
        self.assertIn("Columns 9 to 14 of 14", text)
        self.assertIn("Annual budget report", text)
        self.assertEqual([r for r, _ in _nodes(pdf)].count("TH"), 8 + 7 + 2)  # column headers, and the row header of each part

    def test_picture_without_a_description_says_so(self):
        from app.modules.agendas.agenda_pdf import render_single_document_pdf

        doc = {"position": 1, "title": "Site plan", "filename": "p.png", "doc_type": "PNG"}
        pdf = render_single_document_pdf({"position": 1}, doc, self.fixtures.png_bytes())
        self.assertIn(("Figure", "Site plan (no description provided)"), _nodes(pdf))

    def test_qr_codes_are_described(self):
        certificate = [alt for role, alt in _nodes(self.pdf("compliance_certificate.pdf")) if role == "Figure"]
        self.assertEqual(certificate, ["QR code to verify this certificate online"])
        minutes = [alt for role, alt in _nodes(self.pdf("agenda_minutes.pdf")) if role == "Figure"]
        self.assertEqual(len(minutes), 1)
        self.assertTrue(minutes[0].startswith("QR code: verify "), minutes[0])
        self.assertIn("https://city.example.gov/", minutes[0])

    def test_a_table_of_contents_is_tagged_as_one_and_other_lists_are_not(self):
        # macOS Preview shows no links at all when a link sits in a plain list
        for name in ("agenda_packet.pdf", "code_book.pdf"):
            with self.subTest(name):
                roles = [role for role, _ in _nodes(self.pdf(name))]
                self.assertIn("TOC", roles)
                self.assertEqual(roles.count("TOCI"), roles.count("Reference"))  # every entry is a link
        self.assertNotIn("TOC", [role for role, _ in _nodes(self.pdf("attachment_docx.pdf"))])

    def test_a_qr_code_is_a_picture(self):
        # Chrome's PDF reader passes over a code that is drawn with lines
        page = PdfReader(io.BytesIO(self.pdf("compliance_certificate.pdf"))).pages[0]
        kinds = [x.get_object()["/Subtype"] for x in page["/Resources"]["/XObject"].values()]
        self.assertEqual(kinds, ["/Image"])

    def test_code_book_contents_are_linked_nested_lists_with_heading_depth(self):
        pdf = self.pdf("code_book.pdf")
        roles = [role for role, _ in _nodes(pdf)]
        # one chapter and four sections in the contents, plus the link to the attached PDF
        self.assertGreaterEqual(roles.count("Link"), 6)
        for role in ("L", "H2", "H3", "H4"):
            self.assertIn(role, roles)
        self.assertIn("https://city.example.gov/api/codification/sections/4/pdf", _uris(pdf))
        text = _text(pdf)
        self.assertIn("(1) Detail.", text)
        self.assertNotIn("appended PDF", text)

    def test_outline_paragraphs_are_nested_lists(self):
        from app.modules.codification.body_html import code_body_html

        html = "".join(code_body_html("Intro.\na. One.\n(1) Two.\nb. Three.\n\n1. Four."))
        self.assertEqual(html.count("<li>"), 4)
        self.assertEqual(html.count("<ol"), html.count("</ol>"))
        self.assertEqual(html.count("<li>"), html.count("</li>"))

    def test_placeholder_alt_text(self):
        from app.modules.codification.pictures import image_alt_warnings, neutralise_placeholder_alts
        from app.pdf.ua import is_placeholder_alt

        for bad in ("", "alternative text", "Image", "IMG_0042", "town-square.jpg"):
            self.assertTrue(is_placeholder_alt(bad), bad)
        self.assertFalse(is_placeholder_alt("Town square with the war memorial"))
        body = "![alternative text](/api/codification/images/1/0123456789ab.png)"
        self.assertNotIn("alternative text", neutralise_placeholder_alts(body))
        self.assertEqual(len(image_alt_warnings(body)), 1)

    def test_renderer_version_rerenders_packets_but_not_approved_minutes(self):
        from app.modules.agendas import packets

        agenda, _ = self.fixtures.sample_agenda()
        draft = {**agenda, "minutes_status": "draft"}

        def keys():
            return [
                packets._agenda_pdf_cache_key(a, {}, kind)
                for a, kind in ((agenda, "packet"), (agenda, "summary"), (draft, "minutes"), (agenda, "minutes"))
            ]

        before = keys()
        with mock.patch.object(packets, "PDF_RENDERER_VERSION", packets.PDF_RENDERER_VERSION + 1):
            after = keys()
        self.assertEqual([a != b for a, b in zip(before, after, strict=True)], [True, True, True, False])


class Tagging2Tests(unittest.TestCase):
    def test_untagged_pdf_fails_and_is_not_compliant(self) -> None:
        rep = check_pdf_compliance(_make_pdf(mark_info=False, struct_tree=False), filename="untagged.pdf")
        tagged = next(c for c in rep["checks"] if c["id"] == "tagged")
        self.assertEqual(tagged["status"], "fail")
        self.assertFalse(rep["is_tagged"])
        self.assertFalse(rep["compliant"])

    def test_partial_mark_info_only_fails(self) -> None:
        rep = check_pdf_compliance(_make_pdf(mark_info=True, struct_tree=False), filename="partial.pdf")
        tagged = next(c for c in rep["checks"] if c["id"] == "tagged")
        self.assertEqual(tagged["status"], "fail")
        self.assertIn("/StructTreeRoot", tagged["detail"])
        self.assertFalse(rep["is_tagged"])
        self.assertFalse(rep["compliant"])

    def test_partial_struct_tree_only_fails(self) -> None:
        rep = check_pdf_compliance(_make_pdf(mark_info=False, struct_tree=True), filename="partial2.pdf")
        tagged = next(c for c in rep["checks"] if c["id"] == "tagged")
        self.assertEqual(tagged["status"], "fail")
        self.assertIn("/MarkInfo", tagged["detail"])
        self.assertFalse(rep["is_tagged"])
        self.assertFalse(rep["compliant"])

    def test_remediate_labels_untagged_pdf_honestly(self) -> None:
        _, _before, after, actions = remediate_pdf_bytes(
            _make_pdf(mark_info=False, struct_tree=False, title="", lang=""),
            title="Minutes",
            language="en-US",
            run_ocr=False,
        )
        self.assertFalse(after["is_tagged"])
        self.assertFalse(after["compliant"])
        self.assertTrue(any("not tagged" in a.lower() for a in actions))

    def test_render_pdf_ua_is_tagged_and_compliant(self) -> None:
        body = (
            "<h1>Sample Tagged Report</h1>"
            + kv_table_html([("Department", "Clerk"), ("Date", "2026-12-19")], caption="Details")
            + data_table_html(["Item", "Amount"], [["Road Work", "$1,200.00"]])
        )
        pdf_bytes = render_pdf_ua("Sample Tagged Report", body)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
        rep = check_pdf_compliance(pdf_bytes, filename="sample.pdf")
        tagged = next(c for c in rep["checks"] if c["id"] == "tagged")
        self.assertEqual(tagged["status"], "pass", tagged)
        self.assertTrue(rep["compliant"], rep)

    def test_agenda_packet_with_xlsx_and_pptx_stays_tagged_pdf_ua(self) -> None:
        docs_by_key = {
            "budget.xlsx": _make_sample_xlsx(),
            "cip.pptx": _make_sample_pptx(),
        }
        agenda = {
            "id": 101,
            "title": "Regular Council Meeting",
            "body": "City Council",
            "meeting_date": "2026-12-20",
            "meeting_time": "18:30",
            "items": [
                {
                    "position": 1,
                    "title": "2027 Budget & CIP",
                    "section": "New Business",
                    "documents": [
                        {"position": 1, "title": "Budget Sheet", "filename": "budget.xlsx", "doc_type": "XLSX", "object_key": "budget.xlsx"},
                        {"position": 2, "title": "CIP Deck", "filename": "cip.pptx", "doc_type": "PPTX", "object_key": "cip.pptx"},
                    ],
                },
            ],
        }
        pdf_bytes = build_agenda_packet_pdf(agenda, lambda k: docs_by_key[k])
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
        rep = check_pdf_compliance(pdf_bytes, filename="packet.pdf")
        tagged = next(c for c in rep["checks"] if c["id"] == "tagged")
        self.assertEqual(tagged["status"], "pass", tagged)
        self.assertTrue(rep["compliant"], rep)

    def test_codification_body_renders_markdown_table_as_tagged_pdf_ua(self) -> None:
        from app.modules.codification.body_html import code_body_html

        md_body = (
            "2. STRUCTURAL HEIGHT LIMITATION:\n\n"
            "| Structure type | Maximum Structure Height |\n"
            "| --- | --- |\n"
            "| Principal Structure/attached garage | 30 feet |\n"
            "| Detached garage | 18 feet |\n"
            "| Detached storage shed | 12 feet |\n\n"
            "3. Next clause."
        )
        parts = code_body_html(md_body)
        joined = "\n".join(parts)
        self.assertIn('<table class="data-table">', joined)
        self.assertIn('<th scope="col">Structure type</th>', joined)
        self.assertIn('<th scope="col">Maximum Structure Height</th>', joined)
        self.assertIn('<th scope="row">Detached garage</th><td>18 feet</td>', joined)
        self.assertNotIn("| --- |", joined)

        pdf_bytes = render_pdf_ua("Sec. 302.045", "<h1>Sec. 302.045</h1>" + joined)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
        rep = check_pdf_compliance(pdf_bytes, filename="302_045.pdf")
        tagged = next(c for c in rep["checks"] if c["id"] == "tagged")
        self.assertEqual(tagged["status"], "pass", tagged)
        self.assertTrue(rep["compliant"], rep)
