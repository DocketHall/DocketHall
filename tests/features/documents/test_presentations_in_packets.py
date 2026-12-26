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

"""Slides keep the order of the presentation, and their charts become tables."""
import re

import pytest

from app.modules.agendas.agenda_pdf.chart_numbers import number_text
from app.modules.agendas.agenda_pdf.doc_renderers import html_to_pdf_bytes, render_pptx_body_html
from app.pdf.check import check_office_compliance, check_pdf_compliance
from tests.support import office


def cache(kind, values, code=""):
    points = "".join(f'<c:pt idx="{n}"><c:v>{v}</c:v></c:pt>' for n, v in enumerate(values) if v is not None)
    return f"<c:{kind}Ref><c:{kind}Cache>{f'<c:formatCode>{code}</c:formatCode>' if code else ''}{points}</c:{kind}Cache></c:{kind}Ref>"


def series(name, labels, values, code="General"):
    return (
        f"<c:ser><c:tx>{cache('str', [name])}</c:tx><c:cat>{cache('str', labels)}</c:cat>"
        f"<c:val>{cache('num', values, code)}</c:val></c:ser>"
    )


def chart(*all_series, title="", kind="barChart", before=""):
    heading = f"<c:title><c:tx><c:rich><a:p><a:r><a:t>{title}</a:t></a:r></a:p></c:rich></c:tx></c:title>" if title else ""
    return (
        f'<c:chartSpace xmlns:c="{office.CHART}" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">{before}'
        f"<c:chart>{heading}<c:plotArea><c:{kind}>{''.join(all_series)}</c:{kind}></c:plotArea></c:chart></c:chartSpace>"
    )


def drawn(chart_xml, description=""):
    """The packet's HTML for a slide with this chart."""
    return render_pptx_body_html(office.deck([office.slide("Visitors", office.chart_frame(description=description))], extra={
        "ppt/slides/_rels/slide1.xml.rels": office.relationships({"rId1": "../charts/chart1.xml"}),
        "ppt/charts/chart1.xml": chart_xml,
    }))


def rows(html):
    return [re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row) for row in re.findall(r"<tr[^>]*>(.*?)</tr>", html)]


def test_slides_come_in_the_order_of_the_presentation_without_deleted_ones():
    slides = [office.slide(name) for name in ("One", "Two", "Three", "Deleted")]
    html = render_pptx_body_html(office.deck(slides, order=[3, 1, 2]))
    assert re.findall(r"<h2>(.*?)</h2>", html) == ["Slide 1: Three", "Slide 2: One", "Slide 3: Two"]


def test_a_deleted_slide_does_not_fail_the_check():
    slides = [office.slide("Goals"), office.slide("")]
    assert check_office_compliance(office.deck(slides, order=[1]), "plan.pptx")["compliant"]
    assert not check_office_compliance(office.deck(slides), "plan.pptx")["compliant"]


def test_a_chart_becomes_a_table_with_headers():
    years = ["2028", "2029"]
    html = drawn(chart(series("Visits", years, [1200, 1500], "#,##0"), series("Cost", years, [3.5, None], '"$"0.00'), title="Park use"), "Visits went up")
    assert rows(html) == [["Category", "Visits", "Cost"], ["2028", "1,200", "$3.50"], ["2029", "1,500", ""]]
    assert '<th scope="col">Visits</th>' in html and '<th scope="row">2028</th>' in html
    assert "<caption>Chart shown as a table: Park use</caption>" in html and "<p>Visits went up</p>" in html
    assert "not shown" not in html.lower()
    assert check_pdf_compliance(html_to_pdf_bytes(html, title="Plan", include_page_numbers=False), filename="a.pdf")["compliant"]


def test_a_chart_with_many_series_is_split_and_repeats_its_labels():
    html = drawn(chart(*(series(f"Park{n}", ["May"], [n]) for n in range(9))))
    assert html.count("<table") == 2 and html.count(">May</th>") == 2
    assert all(f">Park{n}</th>" in html for n in range(9))


def test_series_with_their_own_labels_get_their_own_table():
    points = "".join(
        f"<c:ser><c:xVal>{cache('num', xs)}</c:xVal><c:yVal>{cache('num', ys)}</c:yVal></c:ser>" for xs, ys in (([1, 2], [5, 6]), ([3], [7]))
    )
    assert rows(drawn(chart(points, kind="scatterChart"))) == [["X value", "Series 1"], ["1", "5"], ["2", "6"], ["X value", "Series 2"], ["3", "7"]]


def test_labels_in_two_levels_are_joined():
    levels = "".join(f"<c:lvl>{points}</c:lvl>" for points in (
        "".join(f'<c:pt idx="{n}"><c:v>{v}</c:v></c:pt>' for n, v in enumerate(["Q1", "Q2", "Q1"])),
        '<c:pt idx="0"><c:v>2028</c:v></c:pt><c:pt idx="2"><c:v>2029</c:v></c:pt>',
    ))
    labels = f"<c:cat><c:multiLvlStrRef><c:multiLvlStrCache>{levels}</c:multiLvlStrCache></c:multiLvlStrRef></c:cat>"
    html = drawn(chart(f"<c:ser>{labels}<c:val>{cache('num', [1, 2, 3])}</c:val></c:ser>"))
    assert [row[0] for row in rows(html)[1:]] == ["2028, Q1", "2028, Q2", "2029, Q1"]


@pytest.mark.parametrize("broken", [chart(), "<c:chartSpace", chart('<c:ser><c:val><c:numLit><c:pt idx="x"/></c:numLit></c:val></c:ser>')])
def test_a_chart_without_numbers_has_a_note_on_its_slide(broken):
    html = drawn(broken, "Visits by year")
    assert html.index("Slide 1: Visitors") < html.index("[Chart not shown here: Visits by year. Ask the City Clerk")


def test_a_diagram_has_a_note_on_its_own_slide():
    html = render_pptx_body_html(office.deck([office.slide("Goals"), office.slide("Steps", office.graphic("diagram")), office.slide("Costs")]))
    assert html.index("Slide 2") < html.index("[Diagram not shown here. Ask the City Clerk") < html.index("Slide 3")


def test_a_very_long_chart_is_shortened(monkeypatch):
    monkeypatch.setattr("app.modules.agendas.agenda_pdf.doc_renderers._MAX_TABLE_CELLS", 10)
    html = drawn(chart(series("Visits", [f"Day {n}" for n in range(50)], range(50))))
    assert "Day 4" in html and "Day 5" not in html and "Shortened here" in html


@pytest.mark.parametrize(("raw", "code", "shown"), [
    ("0.30000000000000004", "General", "0.3"),
    ("0.256", "0.0%", "25.6%"),
    ("-1234.5", '"$"#,##0;[Red]\\("$"#,##0\\)', "-$1,234"),
    ("12", "[$€-407]#,##0.00", "€12.00"),
    ("47119", "m/d/yyyy", "January 1, 2029"),
    ("47119", "mmm\\-yy", "January 2029"),
    ("47119", "yyyy", "2029"),
    ("#N/A", "0", "#N/A"),
])
def test_numbers_read_as_the_chart_shows_them(raw, code, shown):
    assert number_text(raw, code) == shown


# ------------------------------------------------------------------ small files that would fill the memory


def test_a_long_number_format_is_read_quickly_and_ignored():
    import time

    start = time.process_time()
    assert number_text("1200", "[$" * 20_000) == "1200"
    assert [number_text("1", "[$" * 127) for _ in range(500)] == ["$1"] * 500
    assert time.process_time() - start < 1
    assert number_text("1200", "[$€-407]#,##0") == "€1,200"
    assert [number_text("1", f'0.00"{"x" * filler}"') for filler in (249, 250)] == ["1.00", "1"]  # 255 and 256 characters


def test_a_long_outer_label_is_not_copied_whole_to_every_point():
    from defusedxml import ElementTree

    from app.modules.agendas.agenda_pdf.chart_numbers import chart_tables

    inner = "".join(f'<c:pt idx="{n}"><c:v>{n}</c:v></c:pt>' for n in range(500))
    labels = f'<c:cat><c:multiLvlStrRef><c:multiLvlStrCache><c:lvl>{inner}</c:lvl><c:lvl><c:pt idx="0"><c:v>{"A" * 50_000}</c:v></c:pt></c:lvl></c:multiLvlStrCache></c:multiLvlStrRef></c:cat>'
    [table] = chart_tables(ElementTree.fromstring(chart(f"<c:ser>{labels}<c:val>{cache('num', range(500))}</c:val></c:ser>")))
    assert len(table.labels) == 500
    assert sum(map(len, table.labels.values())) <= 500 * 200


@pytest.mark.parametrize("wide_cell", ["first", "spanning"])
def test_tables_inside_the_cells_of_wide_tables_do_not_multiply(wide_cell):
    from app.modules.agendas.agenda_pdf.doc_renderers import render_docx_body_html

    names = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    wide = '<w:tcPr><w:gridSpan w:val="99"/></w:tcPr>'
    inside = "<w:p><w:r><w:t>deep</w:t></w:r></w:p>"
    for _ in range(4):
        cells = f"<w:tc>{inside}</w:tc><w:tc>{wide}</w:tc>" if wide_cell == "first" else f"<w:tc/><w:tc>{wide}{inside}</w:tc>"
        inside = f"<w:tbl><w:tr>{cells}</w:tr><w:tr><w:tc/></w:tr></w:tbl>"
    html = render_docx_body_html(office.archive({"word/document.xml": f"<w:document {names}><w:body>{inside}</w:body></w:document>"}))
    assert html.count("deep") == 17  # the parts of the innermost table, however many are around it


def test_only_a_table_that_is_too_wide_is_printed_in_parts():
    from app.modules.agendas.agenda_pdf.office_html import table_html

    def printed(width, **cells):
        row = [{"html": cells.get(f"c{n}", str(n))} for n in range(width)]
        return table_html([row, row], 1)

    assert "Columns 2 to" not in printed(7)
    assert "Columns 2 to 7 of 8" in printed(8)
    assert "Columns 2 to 7 of 8" in printed(8, c3="<table></table>")  # this cell is not repeated
    assert "Columns 2 to" not in printed(8, c0="<table></table>")
