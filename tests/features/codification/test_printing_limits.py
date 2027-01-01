"""Text and pictures that are too much for one City Code PDF: refused when saved, and never tried when a PDF is asked for."""

import pymupdf
import pytest

from tests.support.backup import make_chapter, make_section
from tests.support.payments import ok, sql

URL = "/api/codification"


def table(columns: int, rows: int = 1) -> str:
    heading = "|" + " Zone |" * columns
    return "\n".join([heading, "|" + " --- |" * columns] + ["| R-1 |"] * rows)


WIDE = table(101)


def words(pdf: bytes) -> str:
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        return " ".join(" ".join(page.get_text().split()) for page in doc)


def test_a_large_real_table_is_saved_and_printed(admin_client, anon_client):
    section = make_section(admin_client, body=table(60, rows=40))
    res = anon_client.get(f"{URL}/sections/{section}/pdf")
    assert res.status_code == 200, res.text[:300]
    assert res.content.startswith(b"%PDF-")


def test_a_table_too_big_to_print_is_refused_when_saved(admin_client):
    section = make_section(admin_client, body="Setbacks.")
    chapter = sql("SELECT chapter_id FROM code_sections WHERE id = %s", section)[0]
    new = {"chapter_id": chapter, "section_number": "2-2", "title": "Uses", "body": WIDE}
    edits = [
        admin_client.post(f"{URL}/sections", json=new),
        admin_client.patch(f"{URL}/sections/{section}", json={"body": WIDE}),
        admin_client.post(f"{URL}/sections/{section}/reformat?apply=true", json={"body": WIDE}),
    ]
    for res in edits:
        assert res.status_code == 400, res.text
        assert "has 101 columns. A table can have at most 100" in res.json()["detail"]
    assert sql("SELECT body FROM code_sections WHERE id = %s", section) == ("Setbacks.",)


def test_all_the_tables_of_a_section_count_together(monkeypatch):
    from app.modules.codification import body_html

    monkeypatch.setattr(body_html, "MAX_TABLE_CELLS", 100)
    one = table(10, rows=4)  # 50 cells with its heading
    assert body_html.table_problem(f"{one}\n\n{one}") is None
    assert "150 cells in all" in body_html.table_problem(f"{one}\n\nText.\n\n{one}\n\n{one}")


def test_a_table_saved_before_the_limit_is_named_instead_of_printed(admin_client, anon_client, monkeypatch):
    from app.modules.codification import body_html

    chapter = make_chapter(admin_client)
    old = make_section(admin_client, chapter, "1-1")
    make_section(admin_client, chapter, "1-2", body="Setbacks.")
    sql("UPDATE code_sections SET body = %s WHERE id = %s", WIDE, old)
    monkeypatch.setattr(body_html, "_table_html", lambda *_: pytest.fail("The table was built"))

    for path in (f"sections/{old}/pdf", "public/full.pdf"):
        said = words(anon_client.get(f"{URL}/{path}").content)
        assert "Table not printed here" in said and "101 columns" in said
    assert "Setbacks." in said
    assert "does not hold the whole City Code" in said and "Sec. 1-1" in said
    ok(admin_client.patch(f"{URL}/sections/{old}", json={"title": "Uses"}))  # its text is not being changed


def test_tables_past_the_room_in_one_pdf_are_left_out(monkeypatch):
    from app.modules.codification import body_html

    monkeypatch.setattr(body_html, "MAX_DOCUMENT_TABLE_CELLS", 100)
    size = body_html.PrintedSize()
    html = "".join(body_html.code_body_html(f"{table(10, rows=8)}\n\n{table(10, rows=8)}\n\n{table(2)}", size))
    assert html.count("<table") == 2  # the second does not fit; the small one after it does
    assert html.count("Table not printed here") == 1


def test_one_document_may_hold_only_so_much_text(monkeypatch):
    from app.modules.codification import body_html
    from app.processes.render_limits import RenderFailed

    monkeypatch.setattr(body_html, "MAX_DOCUMENT_CHARS", 1000)
    size = body_html.PrintedSize()
    body_html.code_body_html("word " * 100, size)
    with pytest.raises(RenderFailed):
        body_html.code_body_html("word " * 100, size)


def test_one_document_may_hold_only_so_many_pictures(monkeypatch):
    from app.modules.codification import body_html
    from app.processes.render_limits import RenderFailed

    read = []
    monkeypatch.setattr(body_html, "picture_html", lambda url, alt: read.append(url) or "<figure></figure>")
    monkeypatch.setattr(body_html, "MAX_DOCUMENT_PICTURES", 3)
    size = body_html.PrintedSize()
    assert body_html.code_body_html("![Map](/a)\n![Map](/a)\n![Plan](/b)", size) == ["<figure></figure>"] * 3
    assert read == ["/a", "/b"]  # one that is used again is not read again
    with pytest.raises(RenderFailed):
        body_html.code_body_html("![Map](/a)", size)
