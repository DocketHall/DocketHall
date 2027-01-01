"""PDFs of long, wide, empty and typed data hold every row once, under headers on each page, with nothing cut.

With PDF_LONG_SAMPLES_DIR set, the samples are also written there. With PDF_VERY_LONG set too, the 500-page code book,
the packet at its size limit and the lists of thousands are made as well, which takes many minutes.
"""

import os
from pathlib import Path

import pytest

from tests.support import pdf_long_samples as long
from tests.support.pdf_structure import structure_problems
from tests.support.pdf_tables import sample_problems, tables


def _keep(samples: dict[str, long.Sample]) -> None:
    if folder := os.environ.get("PDF_LONG_SAMPLES_DIR"):
        for name, sample in samples.items():
            (Path(folder) / name).write_bytes(sample.pdf)


def _said(wrong: dict[str, list[str]]) -> str:
    return "\n".join(f"{name}: {problem}" for name, problems in wrong.items() for problem in problems[:20])


def test_long_wide_empty_and_typed_data_is_printed_whole(admin_client, anon_client, monkeypatch):
    monkeypatch.setenv("APP_BASE_URL", long.SITE)
    samples = long.long_and_odd_samples(admin_client, anon_client)
    _keep(samples)
    wrong = {name: found for name, sample in samples.items() if (found := sample_problems(sample) + structure_problems(sample.pdf))}
    assert not wrong, _said(wrong)


_HEAD = ["Permit #", "Name", "Scope"]


def _rows(count: int) -> list[tuple[str, ...]]:
    return [(f"BP-{n:03d}", f"Owner {n:03d}", "New roof") for n in range(1, count + 1)]


@pytest.mark.parametrize(("printed", "said"), [
    (_rows(9), "the row 'BP-010' is there 0 times"),
    ([*_rows(10), _rows(1)[0]], "the row 'BP-001' is there 2 times"),
    ([*_rows(9), ("BP-010", "Owner 010", "New r")], "lacks 'New roof'"),
    ([*_rows(10), ("BP-011", "Owner 011", "New roof")], "the tables have 11 rows, not 10"),
])
def test_a_lost_doubled_cut_or_added_row_is_found(printed, said):
    from app.pdf.ua import data_table_html, render_pdf_ua

    assert sample_problems(long.Sample(render_pdf_ua("Report", data_table_html(_HEAD, _rows(10))), _rows(10))) == []
    assert said in " ".join(sample_problems(long.Sample(render_pdf_ua("Report", data_table_html(_HEAD, printed)), _rows(10))))


def test_missing_headers_and_cut_or_covered_words_are_found():
    from app.pdf.ua import data_table_html, render_pdf_ua

    table = data_table_html(_HEAD, _rows(60))
    unnamed = render_pdf_ua("Report", table.replace("<thead>", "<tbody>").replace("</thead>", "</tbody>").replace('scope="col"', ""))
    assert "a table has no headers" in " ".join(sample_problems(long.Sample(unnamed, _rows(60))))
    wide = render_pdf_ua("Report", f'<div style="width: 14in">{table}</div>')
    assert "runs off the page" in " ".join(sample_problems(long.Sample(wide, _rows(60))))
    covered = render_pdf_ua("Report", f'{table}<p style="position: absolute; top: 60pt">{"Certified by the clerk. " * 20}</p>')
    assert "printed over each other" in " ".join(sample_problems(long.Sample(covered, _rows(60))))


@pytest.mark.parametrize("text", [
    "\n".join(f"Step {n} of the work." for n in range(1, 401)),
    " ".join(f"Step {n} of the work." for n in range(1, 401)),
])
def test_a_row_taller_than_a_page_keeps_its_name_and_the_headers(text):
    from app.modules.codification.body_html import code_body_html
    from app.pdf.ua import data_table_html, kv_table_html, render_pdf_ua

    rows = [("BP-1", "Pat", "New roof"), ("BP-2", "Sam", text), ("BP-3", "Lee", "New door")]
    code = "\n".join(["|A|B|C|", "|---|---|---|", *(f"|{'|'.join(' '.join(cell.split()) for cell in row)}|" for row in rows)])
    for body in (data_table_html(_HEAD, rows), "".join(code_body_html(code))):
        pdf = render_pdf_ua("Report", body)
        found = tables(pdf)
        assert len(found) > 1
        assert all(table.header and table.rows[0][0].startswith("BP-") for table in found)
        assert sample_problems(long.Sample(pdf, rows)) == []
    answers = [("Name", "Pat"), ("Story", text), ("Age", "40")]
    pdf = render_pdf_ua("Form", kv_table_html(answers))
    assert [row[0] for table in tables(pdf) for row in table.rows if not row[0]] == []
    assert sample_problems(long.Sample(pdf, answers)) == []


def test_spreadsheet_rows_are_not_cut_by_the_foot_of_a_page_and_tall_ones_keep_their_name():
    from app.modules.agendas.agenda_pdf import render_single_document_pdf

    words = "The owner must replace the culvert before the winter. "
    rows = [(f"Row {n:02d}", *((words * (18 if n == 4 else 2)).strip(),) * 7) for n in range(1, 13)]
    data = "\n".join(",".join(row) for row in [("Name", *"BCDEFGH"), *rows]).encode()
    document = {"id": 1, "position": 1, "title": "Notes", "filename": "notes.csv", "doc_type": "CSV"}
    pdf = render_single_document_pdf({"id": 1, "position": 1, "title": "Notes"}, document, data)
    assert [row for table in tables(pdf) for row in table.rows if not row[0]] == []
    assert sample_problems(long.Sample(pdf, rows)) == []


@pytest.mark.parametrize("columns", [4, 20])
@pytest.mark.parametrize(("name", "names"), [("Zone {}", True), ("{}", False)])
def test_a_first_column_names_its_rows_in_every_part_on_every_page(columns, name, names):
    from app.modules.agendas.agenda_pdf.doc_renderers import html_to_pdf_bytes, render_csv_body_html
    from app.modules.codification.body_html import code_body_html
    from app.pdf.ua import render_pdf_ua

    tall = " ".join(f"Step {n} of the work." for n in range(1, 41))  # a spreadsheet's cell is cut after 1,000 characters
    head = ("Zone", *(f"Use {n}" for n in range(2, columns + 1)))
    rows = [(name.format(n), tall if n == 40 else f"r{n}c2", *(f"r{n}c{c}" for c in range(3, columns + 1))) for n in range(1, 81)]
    split = columns > 10
    csv = "\n".join(",".join(row) for row in (head, *rows)).encode()
    code = "\n".join(f"|{'|'.join(row)}|" for row in (head, ("---",) * columns, *rows))
    printed = {
        "csv": html_to_pdf_bytes(render_csv_body_html(csv), title="Uses"),
        "code": render_pdf_ua("Uses", "".join(code_body_html(code))),
    }
    for kind, pdf in printed.items():
        found = tables(pdf)
        assert len(found) > (5 if split else 2), kind
        assert {mark for table in found for mark in table.named} == {names or split}, kind
        assert [row[0] for table in found for row in table.rows if not row[0]] == [], kind
        assert sample_problems(long.Sample(pdf, rows, parts=3 if split else 1)) == [], kind


def test_notes_with_a_typed_list_are_read_in_order_and_leave_the_list_they_belong_to():
    from app.modules.permits.documents.printed import noted_list_html
    from app.pdf.lists import typed_html
    from app.pdf.ua import render_pdf_ua

    html = noted_list_html([("Roof: passed", ""), ("Framing: failed", long.TYPED), ("Porch: failed", "- Rail"), ("Door: passed", "Two\nlocks")])
    assert html.count("<ul>") == html.count("</ul>") == 6
    assert html.startswith("<ul><li>Roof: passed</li><li>Framing: failed, with these notes:</li></ul><p>Please")
    assert html.endswith("<ul><li>Rail</li></ul><ul><li>Door: passed — Two<br/>locks</li></ul>")
    assert sample_problems(long.Sample(render_pdf_ua("Permit", html), typed=long.TYPED_AS_READ, times_typed=1)) == []
    inside = f"<ul><li>Framing: failed — {typed_html(long.TYPED)}</li></ul>"
    found = " ".join(sample_problems(long.Sample(render_pdf_ua("Permit", inside), typed=long.TYPED_AS_READ, times_typed=1)))
    assert "a list item holds a /P" in found
    assert "read in its order 0 times" in found


def test_a_word_table_breaks_only_inside_a_tall_row():
    from app.modules.agendas.agenda_pdf.office_html import table_html

    rows = [[{"html": text}] for text in ("Name", "Pat", "word " * 100, '<img src="data:image/png;base64,x" alt="Map">')]
    assert table_html(rows, 1).count('<tr class="short">') == 1


def test_the_parts_of_a_wide_code_table_name_their_rows_and_a_last_column_alone_is_named():
    from app.modules.agendas.agenda_pdf.doc_renderers import render_csv_body_html
    from app.modules.codification.body_html import code_body_html

    header = "|".join(["Use", *(f"Zone {n}" for n in range(1, 16))])
    html = "".join(code_body_html(f"|{header}|\n|{'---|' * 16}\n|Shop|{'P|' * 15}"))
    assert html.count('<th scope="row">Shop</th>') == 3
    assert "<caption>Column 16 of 16</caption>" in html
    assert "<caption>Column 9 of 9</caption>" in render_csv_body_html(b"A,B,C,D,E,F,G,H,I\n1,2,3,4,5,6,7,8,9\n")


@pytest.mark.skipif(not os.environ.get("PDF_VERY_LONG"), reason="takes many minutes; set PDF_VERY_LONG to run it")
@pytest.mark.parametrize("which", ["code_book_500_pages", "packet_at_its_limit", "report_2500_permits", "big_tax_roll"])
def test_very_long_data_is_printed_or_named_as_left_out(admin_client, applicant_client, which):
    made = {
        "code_book_500_pages": lambda: {"code_book_500_pages.pdf": long.code_book_of_500_pages()},
        "packet_at_its_limit": lambda: {"packet_at_its_limit.pdf": long.packet_at_its_limit()},
        "report_2500_permits": lambda: {"report_2500_permits.pdf": long.report_of_thousands(admin_client, applicant_client)},
        "big_tax_roll": lambda: long.tax_roll_of_thousands(admin_client),
    }[which]()
    _keep(made)
    wrong = {name: found for name, sample in made.items() if (found := sample_problems(sample))}
    assert not wrong, _said(wrong)
