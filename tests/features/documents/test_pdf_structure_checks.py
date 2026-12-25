"""Each check of a PDF's structure finds a planted fault, and the app's PDFs say what the checks cannot read."""

import io

import pymupdf
import pytest
from pypdf import PdfReader

from tests.support.pdf_structure import elements, field_problems, structure_problems


def printed(body: str, css: str = "") -> bytes:
    from app.pdf.ua import render_pdf_ua

    return render_pdf_ua("Sample", body, extra_css=css)


@pytest.mark.parametrize(("body", "css", "found"), [
    ('<p style="position:relative;top:40pt">Lower on the page</p><p>Higher on the page</p>',
     "", "is read after text that is below it or beside it"),
    ('<p><span style="position:relative;left:100pt">Right</span> <span style="position:relative;left:-100pt">Left</span></p>',
     "", "is read after text that is below it or beside it"),
    ('<ul><li><a href="#end">Fees</a></li></ul><h1 id="end">Fees</h1>',
     'li a::after { content: " (page " target-counter(attr(href url), page) ")"; }', "a link is inside another link"),
    ('<p><a href="https://example.gov/api/files/4">https://example.gov/api/files/4</a></p>', "", "a link reads"),
    ('<p><a href="https://example.gov/fees">here</a></p>', "", "a link reads 'here'"),
    ('<p style="color:#999999">Pale words</p>', "", "'Pale words' has 2.85:1"),
    ('<p style="font-size:5pt"><a href="https://example.gov/a">2024</a> <a href="https://example.gov/b">2025</a></p>',
     "", "link is too close to another"),
    ('<h1>One</h1><h2 style="page-break-before:always;bookmark-level:none">Two</h2>', "", "bookmarks go to pages [0]"),
])
def test_a_planted_fault_is_found(body, css, found):
    problems = structure_problems(printed(body, css))
    assert any(found in problem for problem in problems), problems


def test_a_header_cell_that_names_no_row_or_column_is_found():
    from weasyprint import HTML

    bare = HTML(string='<html lang="en"><head><title>T</title></head><body><table><tr><th>Fee</th><td>1</td></tr></table></body></html>')
    assert "a table header cell has no scope" in structure_problems(bare.write_pdf(pdf_variant="pdf/ua-1"))


def test_a_form_field_is_found():
    with pymupdf.open(stream=printed("<p>Name</p>"), filetype="pdf") as pdf:
        field = pymupdf.Widget()
        field.field_type, field.field_name, field.rect = pymupdf.PDF_WIDGET_TYPE_TEXT, "name", pymupdf.Rect(50, 50, 200, 70)
        pdf[0].add_widget(field)
        with_field = pdf.tobytes()
    assert field_problems(PdfReader(io.BytesIO(with_field))) == ["the file has form fields"]


def test_every_row_of_a_data_table_is_named_by_one_of_its_cells():
    from app.pdf.ua import data_table_html

    made = printed(data_table_html(["Date", "Description", "Amount"], [["May 1", "Fee", "$5"], ["", "Total", "$5"]], row_header=1))
    cells = [
        str(element["/S"]) for element, above, _ in elements(PdfReader(io.BytesIO(made)))
        if element.get("/S") in ("/TH", "/TD") and "/TBody" in above
    ]
    assert cells == ["/TD", "/TH", "/TD"] * 2


def test_draft_minutes_say_so_in_the_title_and_on_every_page():
    from app.modules.agendas.agenda_pdf import build_minutes_pdf

    agenda = {"id": 1, "title": "Council", "meeting_date": "2027-03-01", "items": [], "minutes_notes": "\n".join(["A line of notes."] * 90)}
    made = build_minutes_pdf(agenda, lambda key: b"", watermark_draft=True)
    with pymupdf.open(stream=made, filetype="pdf") as pdf:
        assert pdf.metadata["title"] == "Council — Draft Minutes (2027-03-01)"
        assert pdf.page_count > 1
        assert all("DRAFT — UNAPPROVED MINUTES" in " ".join(page.get_text().split()) for page in pdf)
    reader = PdfReader(io.BytesIO(made))
    watermarked = {page for element, _, marks in elements(reader) for page, _ in marks}
    assert watermarked == set(range(len(reader.pages)))


def test_a_chart_shown_as_a_table_says_what_its_numbers_are():
    from app.modules.agendas.agenda_pdf.doc_renderers import render_pptx_body_html
    from pdf_ua_fixtures import pptx_chart_bytes

    assert "Chart shown as a table: Water use by year. Values: Million gallons" in render_pptx_body_html(pptx_chart_bytes())


def test_a_word_chart_that_is_not_shown_keeps_its_description():
    from app.modules.agendas.agenda_pdf.doc_renderers import render_docx_body_html
    from pdf_ua_fixtures import CHART_DESCRIPTION, docx_chart_bytes

    made = render_docx_body_html(docx_chart_bytes())
    assert f"[Chart or diagram not shown: {CHART_DESCRIPTION}]" in made
    assert made.index("Water use is below.") < made.index(CHART_DESCRIPTION)
    assert "[Image not shown: Drawing of the new pump house]" in made
