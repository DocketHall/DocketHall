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

"""Unit tests verifying WeasyPrint PDF/UA-1 output produces tagged PDFs."""
import io
import os
import sys
import unittest
import zipfile

from openpyxl import Workbook

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "api"))

from app.agenda_pdf.packet_and_minutes import build_agenda_packet_pdf
from app.pdf_check import check_pdf_compliance
from app.pdf_ua import data_table_html, kv_table_html, render_pdf_ua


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


class PdfUaRendererTests(unittest.TestCase):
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
        from app.codification.routes import _render_code_body_html

        md_body = (
            "2. STRUCTURAL HEIGHT LIMITATION:\n\n"
            "| Structure type | Maximum Structure Height |\n"
            "| --- | --- |\n"
            "| Principal Structure/attached garage | 30 feet |\n"
            "| Detached garage | 18 feet |\n"
            "| Detached storage shed | 12 feet |\n\n"
            "3. Next clause."
        )
        parts = _render_code_body_html(md_body)
        joined = "\n".join(parts)
        self.assertIn('<table class="data-table">', joined)
        self.assertIn('<th scope="col">Structure type</th>', joined)
        self.assertIn('<th scope="col">Maximum Structure Height</th>', joined)
        self.assertIn("<td>Detached garage</td><td>18 feet</td>", joined)
        self.assertNotIn("| --- |", joined)

        pdf_bytes = render_pdf_ua("Sec. 302.045", "<h1>Sec. 302.045</h1>" + joined)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
        rep = check_pdf_compliance(pdf_bytes, filename="302_045.pdf")
        tagged = next(c for c in rep["checks"] if c["id"] == "tagged")
        self.assertEqual(tagged["status"], "pass", tagged)
        self.assertTrue(rep["compliant"], rep)


if __name__ == "__main__":
    unittest.main()
