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
from app.modules.agendas.agenda_pdf.office_html import table_html
from app.pdf.lists import typed_html
from app.modules.codification.body_html import code_body_html
from app.modules.permits.inspections.certificates import qr_verification_html
from app.pdf.ua import blank, names_the_rows, render_pdf_ua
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
    assert made["/A"]["/ListNumbering"] == "/Disc"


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


ITEM = {"id": 1, "position": 1, "title": "Lake rules"}


def attachment(kind: str, data: bytes, title: str = "Trail") -> bytes:
    doc = {"id": 1, "position": 1, "title": title, "filename": f"file.{kind.lower()}", "doc_type": kind, "alt_text": "A trail"}
    return render_single_document_pdf(ITEM, doc, data)


@pytest.mark.parametrize(("column", "named"), [
    (["Permit", "Appeal"], True), (["Permit", "Permit"], False), (["Permit", ""], False), (["2026", "2027"], False), ([], False),
])
def test_a_first_column_names_its_rows_when_it_holds_different_words(column, named):  # 15-001, 15-005
    assert names_the_rows(column) is named


def test_the_first_column_of_a_table_in_a_file_or_the_code_names_its_rows():  # 15-001, 15-005
    assert '<th scope="row">Permit</th><td>$5</td>' in "".join(code_body_html("| Fee | Amount |\n| --- | --- |\n| Permit | $5 |\n"))
    word = table_html([[{"html": "Fee"}, {"html": "Amount"}], [{"html": "<p>Permit</p>"}, {"html": "$5"}]], 1)
    assert '<th scope="row"><p>Permit</p></th><td>$5</td>' in word
    assert [cell["/A"]["/Scope"] for cell in tags(attachment("CSV", b"Fee,Amount\nPermit,5\n"), "TH")] == ["/Column", "/Column", "/Row"]


def test_a_cell_that_reaches_over_rows_does_not_name_them():
    rows = [[{"html": "Fee"}, {"html": "Amount"}], [{"html": "Permit", "rowspan": 2}, {"html": "$5"}], [{"html": "$6"}]]
    assert 'scope="row"' not in table_html(rows, 1)


def test_the_line_that_names_a_table_or_picture_is_its_caption(tmp_path):  # 13-003
    from PIL import Image

    Image.new("RGB", (40, 30), "green").save(tmp_path / "a.png")
    assert len(tags(attachment("CSV", b"Fee,Amount\nPermit,5\n"), "Caption")) == 1
    assert len(tags(attachment("PNG", (tmp_path / "a.png").read_bytes()), "Caption")) == 1
    assert tags(attachment("CSV", b""), "Caption") == []


@pytest.mark.parametrize(("title", "expected"), [("Note", "Note — Lake rules"), ("Exhibit A", "Exhibit A — Lake rules"), ("Staff report", "Staff report — Lake rules"), ("Report on fees", "Report on fees")])
def test_a_title_that_says_little_names_the_agenda_item_too(title, expected):  # 06-004
    assert PdfReader(io.BytesIO(attachment("CSV", b"Fee,Amount\nPermit,5\n", title))).metadata.title == expected


def test_the_words_beside_a_code_to_scan_are_a_paragraph():  # 01-006
    pdf = render_pdf_ua("Permit", qr_verification_html("Permit 7", "https://example.gov/v", alt="Code to scan"))
    assert len(tags(pdf, "P")) == 1


def test_a_numbered_list_starts_where_a_bulleted_one_does():  # 04-001: a deeper place looks like a list inside a list
    import pymupdf

    from app.modules.agendas.agenda_pdf.doc_renderers import html_to_pdf_bytes

    with pymupdf.open(stream=html_to_pdf_bytes(typed_html("- One\n(a) Two"), title="Steps")) as pdf:
        lines = {line["spans"][0]["text"].strip()[:3]: line["bbox"][0] for block in pdf[0].get_text("dict")["blocks"] for line in block["lines"]}
    assert abs(lines["•"] - lines["(a)"]) < 2


def test_a_statement_without_an_address_has_no_empty_paragraph():  # 01-006
    from app.modules.utilities.statement_pdfs import _utility_statement_section_html

    pdf = render_pdf_ua("Statement", _utility_statement_section_html({"amount_due": "$5.00"}))
    assert all(tag.get("/K") for tag in tags(pdf, "P"))


def test_a_first_column_that_does_not_name_every_row_is_not_made_headers():
    def cell(text, **span):
        return {"html": text, **span}

    plain = [[cell("Name"), cell("Paid")], [cell("Alpha"), cell("5")], [cell("Total", colspan=2)]]
    one_column = [[cell("Name")], [cell("Alpha")]]
    for rows in (plain, one_column):
        assert '<th scope="row"' not in table_html(rows, 1)


def test_a_narrow_csv_of_numbers_has_no_row_headers_and_no_caption():
    from app.modules.agendas.agenda_pdf.doc_renderers import render_csv_body_html

    html = render_csv_body_html(b"Year,Total\n2028,5\n")
    assert "<td>2028</td>" in html and "<caption>" not in html


def test_a_code_table_names_its_rows_only_when_the_first_of_several_columns_does():
    for body in ("| Year | Total |\n|---|---|\n| 2028 | 5 |", "| Zone |\n|---|\n| North |"):
        assert '<th scope="row"' not in "".join(code_body_html(body))


def test_a_row_is_kept_on_one_page_unless_a_cell_is_long_or_holds_a_picture():
    from app.modules.agendas.agenda_pdf.office_html import _row_tag

    assert _row_tag([{"html": "a" * 300}]) == '<tr class="short">'
    for tall in ("a" * 301, '<img src="seal.png" alt="Seal">'):
        assert _row_tag([{"html": tall}]) == "<tr>"


def test_a_very_tall_cell_is_cut_only_past_twenty_lines():
    from app.pdf.ua import _pieces

    twenty_wrapped = "a " * 100  # exactly twenty lines of ten letters, kept as typed
    assert _pieces(twenty_wrapped, 10) == [twenty_wrapped]
    twenty = "\n".join("x" * 20)
    assert _pieces(twenty, 10) == [twenty]
    assert _pieces(f"{twenty}\ny", 10) == [twenty, "y"]
