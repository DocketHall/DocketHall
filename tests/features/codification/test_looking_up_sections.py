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

"""Finding sections by words or number: what comes first, what drafts hide, and that the assistant finds the same."""

import pytest

from tests.support.backup import make_chapter, make_section
from tests.support.payments import uid

STAFF = {"id": 1, "username": "clerk", "role": "non_admin_staff", "permissions": ["codification.manage"]}
OTHER = {**STAFF, "permissions": ["calendar.manage"]}


@pytest.fixture()
def word(admin_client):
    """A word in sections of each kind, all in one chapter but the last."""
    word = f"newt{uid()}".lower()
    chapter = make_chapter(admin_client, title="Animals")
    draft = make_section(admin_client, chapter, f"D-{word}", title="Draft", is_published=False)
    make_section(admin_client, chapter, uid(), title="In text", body=f"No {word[:4]}-{word[4:]} here.", sort_order=1)
    make_section(admin_client, chapter, uid(), title=f"Title {word}", sort_order=2)
    parent = make_section(admin_client, chapter, f"N-{word}", title="Number", sort_order=3)
    make_section(admin_client, chapter, uid(), title=f"Below {word}", parent_id=parent, sort_order=4)
    make_section(admin_client, chapter, uid(), title=f"Below a draft {word}", parent_id=draft, sort_order=5)
    make_section(admin_client, make_chapter(admin_client, is_published=False), uid(), title=f"Hidden chapter {word}", sort_order=6)
    return word


def titles(rows, word):
    return [r["title"].replace(f" {word}", "") for r in rows]


@pytest.mark.parametrize(("user", "best", "in_order"), [
    (OTHER, ["Number", "Title", "Below", "In text"], ["In text", "Title", "Number", "Below"]),
    (STAFF, ["Draft", "Number", "Title", "Below", "Below a draft", "Hidden chapter", "In text"],
     ["Draft", "In text", "Title", "Number", "Below", "Below a draft", "Hidden chapter"]),
])
def test_numbers_come_before_titles_and_text(word, user, best, in_order):
    from app import ai_assistant
    from app.modules.codification import queries
    from app.db import pool

    drafts = user is STAFF
    with pool.connection() as conn:
        rows = queries.best_matches(conn, [word], include_drafts=drafts, limit=12)
        index = queries.matching_titles(conn, [word], include_drafts=drafts, limit=30)
        assert len(queries.best_matches(conn, [word], include_drafts=drafts, limit=2)) == 2
        shown = titles(queries.first_sections(conn, include_drafts=drafts, limit=100_000), word)
    assert (titles(rows, word), titles(index, word)) == (best, in_order)
    assert ("Below a draft" in shown, "Hidden chapter" in shown, "Below" in shown) == (drafts, drafts, True)
    below = next(r for r in rows if r["title"] == f"Below {word}")
    assert (below["chapter"], below["parent_number"], below["parent_title"]) == ("Animals", f"N-{word}", "Number")

    found = ai_assistant.execute_tool("search_city_code", {"query": word}, user)[0]
    assert titles(found["sections"], word) == best
    assert titles(found["matching_index"], word) == in_order


@pytest.mark.parametrize(("typed", "drafts", "found"), [
    ("N-{}", False, "Number"), ("n-{}", False, "Number"), ("{}", False, "Number"),
    ("D-{}", False, None), ("D-{}", True, "Draft"), ("{}", True, "Draft"),
])
def test_a_number_may_be_typed_in_part(word, typed, drafts, found):
    from app import ai_assistant
    from app.modules.codification import queries
    from app.db import pool

    number = typed.format(word)
    with pool.connection() as conn:
        row = queries.section_by_number(conn, number, include_drafts=drafts)
    assert (row["title"] if row else None) == found
    answer = ai_assistant.execute_tool("get_city_code_section", {"section_number": number}, STAFF if drafts else OTHER)[0]
    assert answer.get("title") == found
