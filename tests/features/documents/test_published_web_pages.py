"""The public page made from a web version keeps to one main heading, one main region and a narrow screen."""

from app.pdf_accessibility.companions import _render_companion_html_page


def render(content, **extra):
    return _render_companion_html_page({"title": "Fees", "html_content": content, **extra})


def test_the_page_has_one_main_heading_and_one_main_region():
    page = render("<main><h1>Parks</h1><h1>Permits</h1><p>Text.</p></main>")
    assert page.count("<h1") == 1 and page.count("<main") == 1
    assert "<h2>Parks</h2>" in page and "<h2>Permits</h2>" in page


def test_links_and_headings_with_nothing_in_them_are_left_out():
    page = render('<h2> </h2><p><a href="https://a.example"> </a><a href="https://b.example">Fee list</a></p>')
    assert "a.example" not in page and "<h2" not in page
    assert '<a href="https://b.example">Fee list</a>' in page


def test_each_table_can_be_scrolled_with_the_keyboard():
    table = "<table><tr><th>Fee</th></tr><tr><td><table><tr><td>inner</td></tr></table></td></tr></table>"
    page = render(table + table)
    for number in (1, 2):
        assert f'<div class="table-scroll" role="region" aria-label="Table {number}" tabindex="0"><table>' in page
    assert page.count("</table></div>") == 2 and ".table-scroll{overflow-x:auto;}" in page


def test_the_box_around_a_table_with_a_caption_is_named_by_it():
    page = render("<table><caption>Permit fees</caption><tr><th>Fee</th></tr></table>")
    assert 'role="region" aria-labelledby="table-name-1"' in page
    assert '<caption id="table-name-1">Permit fees</caption>' in page


def test_the_english_around_a_page_in_another_language_is_marked():
    page = render("<p>Tarifas.</p>", language="es", is_archived_exempt=True)
    assert '<html lang="es">' in page
    for chrome in ('class="skip" href="#companion-content"', 'class="meta"', 'class="banner" role="note"'):
        assert f'{chrome} lang="en"' in page
