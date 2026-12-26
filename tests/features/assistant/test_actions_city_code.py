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


"""Reading and changing the city code through the assistant."""

import pytest

from tests.support.assistant import done, plain, refused, sql

pytestmark = pytest.mark.usefixtures("admin_client")


def chapter(prefix="9"):
    return done("create_code_chapter", code_prefix=prefix, title="Animals")["chapter_id"]


def section(chapter_id, number, body="Old"):
    return done("create_code_section", chapter_id=chapter_id, section_number=number, title="Kennels", body=body)["section_id"]


def history(section_id):
    return [r[0] for r in sql("SELECT change_summary FROM code_revisions WHERE section_id = %s ORDER BY id", section_id)]


@pytest.mark.parametrize("length,cut", [(4500, False), (4501, True)])
def test_a_search_says_when_it_cut_a_section_short(length, cut):
    section(chapter(), "9.01", "kennel " + "a" * (length - 7))
    found = done("search_city_code", query="kennel")["sections"][0]
    assert (len(plain(found["body"])), found["truncated"]) == (4500, cut)


@pytest.mark.parametrize("length,cut", [(16000, False), (16001, True)])
def test_a_whole_section_says_when_it_was_cut_short(length, cut):
    section(chapter(), "9.01", "a" * length)
    found = done("get_city_code_section", section_number="9.01")
    assert (len(plain(found["body"])), found["truncated"]) == (16000, cut)


def test_a_section_is_changed_by_its_number():
    number = chapter()
    section(number, "9.01")
    second = section(number, "9.02")
    assert done("update_code_section", section_number="9.02", body="New")["section_id"] == second


def test_changing_a_section_needs_something_to_change():
    only = section(chapter(), "9.01")
    assert refused("update_code_section", section_id=only) == "No fields provided to update"


def test_publishing_a_section_is_listed_in_its_history():
    only = section(chapter(), "9.01")
    before = history(only)
    done("update_code_section", section_id=only, is_published=True)
    assert history(only) == [*before, "Published"]


def test_the_history_says_the_assistant_changed_the_text():
    only = section(chapter(), "9.01")
    done("update_code_section", section_id=only, title="Dogs", body="New", ordinance_ref="Ord. 5")
    assert history(only)[-1] == "Section updated via AI assistant"


def test_a_section_needs_a_chapter_that_exists():
    chapter()
    assert refused("create_code_section", chapter_id=999999, section_number="9.01", title="T", body="B") == (
        "Code chapter #999999 not found"
    )


def test_each_chapter_numbers_the_order_of_its_own_sections():
    first, second = chapter("9"), chapter("10")
    section(first, "9.01")
    section(first, "9.02")
    other = section(second, "10.01")
    assert sql("SELECT sort_order FROM code_sections WHERE id = %s", other) == [(1,)]
