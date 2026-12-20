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
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "api"))

from app.pdf_check import check_pdf_compliance
from app.pdf_ua import data_table_html, kv_table_html, render_pdf_ua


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


if __name__ == "__main__":
    unittest.main()
