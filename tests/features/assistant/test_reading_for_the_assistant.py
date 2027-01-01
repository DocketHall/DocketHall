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

"""How the assistant reads files and searches, and how much of each it takes."""

import io
import zipfile

from app.registry.tool_helpers import extract_document_text, extract_search_terms, find_cms_record, read_storage_object_limited
from app.text.untrusted_text import storable

from tests.support.assistant import sql

MOST_XML = 10 * 1024 * 1024


def docx(xml):
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", xml)
    return file.getvalue()


def test_a_word_file_exactly_at_the_size_limit_is_read():
    xml = b"<a>Hi" + b" " * (MOST_XML - len(b"<a>Hi</a>")) + b"</a>"
    assert extract_document_text("memo.docx", "", docx(xml)) == ("Hi", False)


def test_the_layout_of_a_word_file_adds_no_spaces():
    assert extract_document_text("memo.docx", "", docx(b"<a>\n <p>Snow</p>\n <p>plow</p>\n</a>")) == ("Snow plow", False)


def test_text_exactly_as_long_as_allowed_is_not_called_cut():
    assert extract_document_text("a.txt", "text/plain", b"abcde", max_chars=5) == ("abcde", False)


def test_a_file_exactly_at_the_read_limit_is_accepted():
    assert read_storage_object_limited(io.BytesIO(b"x" * 8), max_bytes=8) == b"x" * 8


def test_search_keeps_short_words_and_drops_common_ones():
    assert extract_search_terms("the EV dock") == ["ev", "dock"]


def test_characters_that_cannot_be_saved_are_replaced_at_any_depth():
    assert storable({"pages": ["Snow\x00plow"], "count": 1}) == {"pages": ["Snow\ufffdplow"], "count": 1}


def find(title):
    from app.db import pool

    with pool.connection() as conn:
        return find_cms_record(conn, "city_pages", None, title)


def add_page(slug, title):
    return sql("INSERT INTO city_pages (slug, title) VALUES (%s, %s) RETURNING id", slug, title)[0][0]


def test_a_page_is_found_by_its_address(api_app):
    page = add_page("winter-parking", "Snow rules")
    assert find("winter-parking")["id"] == page


def test_naming_nothing_finds_no_page(api_app):
    add_page("untitled", "")
    assert find("  ") is None
