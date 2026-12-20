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

"""Unit tests for honest PDF tagging compliance checks and remediation labeling."""
import io
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "api"))

from pypdf import PdfWriter
from pypdf.generic import BooleanObject, DictionaryObject, NameObject, TextStringObject

from app.pdf_check import check_pdf_compliance
from app.pdf_remediate import remediate_pdf_bytes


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


class PdfTaggingHonestyTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
