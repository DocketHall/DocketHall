"""A small PDF with three links that DocketHall did not make: what a viewer does with it is the viewer's doing."""
from __future__ import annotations

import pathlib
import sys

from pypdf import PdfWriter
from pypdf.annotations import Link
from pypdf.generic import DictionaryObject, NameObject, StreamObject


def make(path: pathlib.Path) -> None:
    writer = PdfWriter()
    font = writer._add_object(DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                                                NameObject("/BaseFont"): NameObject("/Helvetica")}))
    for number in (1, 2):
        page = writer.add_blank_page(612, 792)
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
        lines = "".join(f"BT /F1 14 Tf 72 {700 - 30 * i} Td (Control page {number}, link {i + 1}) Tj ET\n" for i in range(3))
        content = StreamObject()
        content.set_data(lines.encode())
        page[NameObject("/Contents")] = writer._add_object(content)
    for index, target in enumerate(({"url": "https://example.com/"}, {"target_page_index": 1}, {"target_page_index": 1})):
        writer.add_annotation(0, Link(rect=(72, 696 - 30 * index, 260, 714 - 30 * index), **target))
    writer.write(path)


if __name__ == "__main__":
    make(pathlib.Path(sys.argv[1]))
