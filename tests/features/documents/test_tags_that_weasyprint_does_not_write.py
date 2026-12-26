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

"""Tags that WeasyPrint does not write by itself: blanks to sign, notes, numbered lists, page numbers and draft marks.

Each test names the failure condition of the Matterhorn Protocol 1.1 that it keeps away.
"""

import io
import re

import pytest
from pypdf import PdfReader

from app.modules.agendas.agenda_pdf import build_minutes_pdf, render_single_document_pdf
from app.pdf.lists import typed_html
from app.pdf.ua import blank, render_pdf_ua
from pdf_ua_fixtures import docx_notes_bytes
from tests.support.pdf_structure import elements


def tags(pdf: bytes, role: str) -> list[dict]:
    return [element for element, _, _ in elements(PdfReader(io.BytesIO(pdf))) if element.get("/S") == f"/{role}"]


def artifacts(pdf: bytes) -> list[set[str]]:
    """For each page, the kinds of pagination artifact on it."""
    return [set(re.findall(r"/Artifact\s*<<\s*/Type /Pagination\s*/Subtype /(\w+)", page.get_contents().get_data().decode("latin1")))
            for page in PdfReader(io.BytesIO(pdf)).pages]


def test_page_numbers_are_marked_as_a_footer():  # 18-002
    assert artifacts(render_pdf_ua("Fees", "<h1>Fees</h1><p class='page-break'>More</p>")) == [{"Footer"}, {"Footer"}]


def test_a_line_above_the_page_is_marked_as_a_header():  # 18-002
    pdf = render_pdf_ua("Fees", "<h1>Fees</h1>", extra_css="@page { @top-left { content: 'City of Oakridge' } }")
    assert artifacts(pdf) == [{"Header", "Footer"}]


def test_a_draft_mark_is_no_part_of_the_text():  # 01-001
    agenda = {"id": 1, "title": "Council", "meeting_date": "2027-03-01", "items": [], "minutes_notes": "\n".join(["A line of notes."] * 90)}
    pdf = build_minutes_pdf(agenda, lambda key: b"", watermark_draft=True)
    pages = artifacts(pdf)
    assert len(pages) > 1
    assert pages == [{"Watermark", "Footer"}] * len(pages)
    # The mark says what the first tagged line says, so a listener misses nothing
    first = next(marks for _, _, marks in elements(PdfReader(io.BytesIO(pdf))) if marks)
    assert first
    assert PdfReader(io.BytesIO(pdf)).pages[0].extract_text().count("PENDING APPROVAL") == 2


@pytest.mark.parametrize(("typed", "numbering"), [
    ("1. One\n2. Two", "Decimal"),
    ("a) One\nb) Two", "LowerAlpha"),
    ("(i) One\n(j) Two", "LowerAlpha"),
])
def test_a_typed_list_says_how_it_is_numbered(typed, numbering):  # 16-001, 16-002
    (made,) = tags(render_pdf_ua("Steps", typed_html(typed)), "L")
    assert made["/A"]["/ListNumbering"] == f"/{numbering}"


@pytest.mark.parametrize(("labels", "numbering"), [
    (("i.", "ii."), "LowerRoman"), (("I.", "II."), "UpperRoman"), (("A.", "B."), "UpperAlpha"), (("c)", "d)"), "LowerAlpha"),
    (("1.1", "1.2"), "Decimal"), (("iv)", "v)"), "LowerRoman"),
])
def test_a_list_with_its_labels_in_the_text_says_how_it_is_numbered(labels, numbering):  # 16-002
    items = "".join(f"<li>{label} Words</li>" for label in labels)
    (made,) = tags(render_pdf_ua("Steps", f'<ol style="list-style-type:none">{items}</ol>'), "L")
    assert made["/A"]["/ListNumbering"] == f"/{numbering}"


def test_a_bulleted_list_is_not_called_numbered():
    (made,) = tags(render_pdf_ua("Steps", "<ul><li>One</li></ul>"), "L")
    assert "/A" not in made


def test_a_blank_to_sign_is_tagged_as_a_printed_field():  # 24-001
    (field,) = tags(render_pdf_ua("Certificate", f"<p>Clerk: {blank('9em', 'Signature')}</p>"), "Form")
    assert field["/A"] == {"/O": "/PrintField", "/Role": "/tv", "/Desc": "Signature"}


def test_the_notes_of_a_word_file_are_tagged_as_notes():  # 19-001 to 19-004
    item = {"id": 1, "position": 1, "title": "Budget"}
    doc = {"id": 1, "position": 1, "title": "Report", "filename": "report.docx", "doc_type": "DOCX", "alt_text": ""}
    pdf = render_single_document_pdf(item, doc, docx_notes_bytes())
    assert len(tags(pdf, "Reference")) == 2
    names = [note["/ID"] for note in tags(pdf, "Note")]
    assert len(names) == len(set(names)) == 2
