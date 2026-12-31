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

"""The public search's synonyms, word matching and order."""
import pytest

from app.text import search_words
from app.text.search_words import ORDINARY, each_word, has_every_word, identity, ranked, relevance, variants


def test_a_word_is_also_looked_for_by_its_synonyms():
    assert variants("  Garbage   Pickup ") == [
        "garbage pickup", "trash pickup", "rubbish pickup", "refuse pickup"]
    assert variants("parking tickets") == ["parking tickets", "parking citation"]
    assert variants("ticket") == ["ticket", "citation"]
    assert variants("dumpsters") == ["dumpsters"]
    # Only whole words: "ticketing" is not a ticket.
    assert variants("ticketing") == ["ticketing"]


def test_there_is_a_limit_to_the_searches_made():
    assert len(variants("trash garbage")) == 6


@pytest.mark.parametrize(("text", "words", "found"), [
    ("Canoe, Kayak and Paddle Board Rack Season", "kayak rack", True),
    ("Kayak launch", "kayak rack", False),
    ("Rack season", "racks", True),
    ("Rack season", "rackz", False),
    ("Ga", "gas", False),
    ("Bu", "bus", False),
    ("Map", "maps", True),
    ("Dock", "docks", True),
])
def test_every_word_must_be_there_in_any_order(text, words, found):
    assert has_every_word(text, words) is found


def hit(title, subtitle="", **more):
    return {"module_id": "pages", "title": title, "subtitle": subtitle, **more}


def test_how_well_a_hit_matches():
    searches = ["kayak rack"]
    assert relevance(hit("Kayak Rack rental"), searches) == 3
    assert relevance(hit("Rack for your kayak"), searches) == 2
    assert relevance(hit("Rentals", "A rack for a kayak"), searches) == 1
    assert relevance(hit("Rentals", None), searches) == 0
    assert relevance(hit(None, "Kayak rack"), searches) == 1


def test_the_best_of_the_searches_counts():
    assert relevance(hit("Trash day"), ["garbage", "trash"]) == 3
    assert relevance(hit("Day of trash", "garbage truck"), ["garbage truck", "trash day"]) == 2
    assert relevance(hit("Day of trash", "garbage truck"), ["trash day", "garbage truck"]) == 2


def test_the_best_match_is_first_then_services_then_the_order_found():
    hits = [
        hit("Minutes", "trash", tier=4), hit("Code", "trash", tier=3), hit("Disposal of trash today", tier=2),
        hit("Unmarked", "trash"), hit("Trash", tier=4), hit("Also", "trash", tier=ORDINARY),
    ]
    assert [h["title"] for h in ranked(hits, ["trash"])] == [
        "Disposal of trash today", "Trash", "Unmarked", "Also", "Code", "Minutes"]


def test_the_same_hit_found_twice_is_one():
    assert identity(hit("A", id=4)) == identity(hit("B", id=4))
    assert identity(hit("A")) != identity(hit("B"))
    assert identity(hit("A", "x")) != identity(hit("A", "y"))
    assert identity(hit("A", slug="x")) != identity(hit("A", slug="y"))
    assert identity(hit("A", href="x")) != identity(hit("A", href="y"))
    assert identity(hit("A", id=4)) != identity({**hit("A", id=4), "module_id": "agendas"})


@pytest.mark.parametrize("typed,patterns", [
    ("kayak racks", ["%kayak%", "%rack%"]),
    ("Gas  BUS PERMITS", ["%Gas%", "%BUS%", "%PERMIT%"]),
    ("hall", ["%hall%"]),
    ("100%  a_b c\\d", [r"%100\%%", r"%a\_b%", r"%c\\d%"]),
    ("  ", []),
])
def test_each_word_typed_is_looked_for_on_its_own(typed, patterns):
    assert each_word(typed) == patterns


def test_a_title_with_one_of_the_words_comes_before_others_that_only_mention_them():
    hits = [
        {"title": "§ 3.1 — Definitions", "tier": 3},
        {"title": "§ 5.2 — Winter Parking", "tier": 3},
        {"title": "Winter Snow Plowing & Parking Policy", "tier": 1},
    ]
    assert [h["title"] for h in search_words.ranked(hits, ["snow parking"])] == [
        "Winter Snow Plowing & Parking Policy", "§ 5.2 — Winter Parking", "§ 3.1 — Definitions",
    ]
