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

"""The order in which the words of a scan are read: line by line, and one column after the other. Sizes are in pixels."""

import time

import pytest

from app.pdf.reading_order import layout_order


def line(text: str, x: float, y: float, height: float = 20) -> list[dict]:
    """Words 40 wide with 10 between them."""
    return [{"text": word, "x0": x + n * 50, "x1": x + n * 50 + 40, "y0": y, "y1": y + height} for n, word in enumerate(text.split())]


def read(*lines: list[dict]) -> list[str]:
    return [" ".join(w["text"] for w in row) for row in layout_order([w for words in lines for w in words])]


def test_a_page_without_words_has_no_lines():
    assert layout_order([]) == []


def test_lines_are_read_from_the_top_and_words_from_the_left():
    assert read(line("begins lower", 0, 25), line("starts further in", 60, 0)) == ["starts further in", "begins lower"]


@pytest.mark.parametrize(("lower", "lines"), [(10, ["one two"]), (11, ["one", "two"])])
def test_a_word_is_on_a_line_when_it_is_at_most_half_its_height_lower(lower, lines):
    assert read(line("one", 0, 0), line("two", 50, lower)) == lines


def test_a_large_word_elsewhere_does_not_join_small_lines():
    assert read(line("one", 0, 100), line("two", 50, 111), line("TITLE", 0, 140, 60)) == ["one", "two", "TITLE"]


def test_a_large_word_shares_a_line_with_small_ones_on_either_side():
    """Half the height of the larger of the two neighbours counts."""
    assert read(line("Fee:", 0, 15, 10), line("40", 50, 0, 40), line("dollars", 100, 5, 10)) == ["Fee: 40 dollars"]


def test_a_line_that_slopes_stays_one_line():
    """The scan is not quite straight: the last word is lower than the first word of the line below."""
    slope = [w for n in range(6) for w in line(f"a{n}", n * 50, n * 6)]
    below = [w for n in range(6) for w in line(f"b{n}", n * 50, 25 + n * 6)]
    assert read(below, slope) == ["a0 a1 a2 a3 a4 a5", "b0 b1 b2 b3 b4 b5"]


def test_a_word_between_two_lines_joins_the_closer_one():
    assert read(line("upper", 0, 0), line("lower", 0, 16), line("word", 50, 9)) == ["upper", "lower word"]
    assert read(line("upper", 0, 0), line("lower", 0, 16), line("word", 50, 7)) == ["upper word", "lower"]


def columns(left: list[str], right: list[str], gap: float = 100) -> list[list[dict]]:
    """Lines 25 apart; the left column is as wide as its longest line."""
    start = max(len(text.split()) for text in left) * 50 - 10 + gap
    return [line(text, 0, n * 25) for n, text in enumerate(left)] + [line(text, start, n * 25) for n, text in enumerate(right)]


LEFT, RIGHT = ["a b c d", "e f g h"], ["i j k l", "m n o p"]
ACROSS = [f"{one} {two}" for one, two in zip(LEFT, RIGHT, strict=True)]


def test_two_columns_of_text_are_read_one_after_the_other():
    assert read(*columns(LEFT, RIGHT)) == LEFT + RIGHT


@pytest.mark.parametrize(("gap", "lines"), [(24, ACROSS), (25, LEFT + RIGHT)])
def test_columns_need_a_gap_wider_than_the_space_between_words(gap, lines):
    assert read(*columns(LEFT, RIGHT, gap)) == lines


@pytest.mark.parametrize(("left", "right"), [
    (["a b c", "e f g"], RIGHT),
    (LEFT, ["i j k", "m n o"]),
    (["Roof repair", "New gutters"], ["$400", "$150"]),
])
def test_the_rows_of_a_table_are_read_across(left, right):
    """Cells hold fewer than four words."""
    assert read(*columns(left, right)) == [f"{one} {two}" for one, two in zip(left, right, strict=True)]


def test_one_line_with_a_wide_gap_is_still_one_line():
    assert read(*columns(LEFT[:1], RIGHT[:1])) == ACROSS[:1]


def test_columns_under_a_heading_are_found():
    heading = line("A heading across both of the columns of the page", 0, -40)
    assert read(heading, *columns(LEFT, RIGHT)) == ["A heading across both of the columns of the page", *LEFT, *RIGHT]


@pytest.mark.parametrize(("space", "apart"), [(12, False), (13, True)])
def test_a_page_is_cut_between_lines_only_where_the_space_is_wide_enough(space, apart):
    """More than 0.6 of a line's height. Lines closer than that are one block, and a block has columns or has none."""
    heading = line("A heading across both of the columns of the page", 0, -20 - space)
    assert read(heading, *columns(LEFT, RIGHT))[1:] == (LEFT + RIGHT if apart else ACROSS)


@pytest.mark.parametrize(("count", "lines"), [(40, LEFT + RIGHT), (299, LEFT + RIGHT), (300, ACROSS)])
def test_columns_are_found_below_as_many_separate_lines_as_a_page_can_hold(count, lines):
    """The search used to give up after 24 cuts, and then read straight across both columns. After 300 it still does."""
    above = [line(f"Line {n} goes across the whole width of the page", 0, (n - count) * 40) for n in range(count)]
    assert read(*above, *columns(LEFT, RIGHT))[count:] == lines


def test_a_page_made_to_keep_the_server_busy_is_read_soon():
    """This page took minutes. It has thousands of words in two columns that never line up."""
    words = [w for n in range(4000) for w in line("word", 900 + n * 1.5 if n % 2 else 100, n * 40)]
    started = time.process_time()
    assert sum(len(row) for row in layout_order(words)) == 4000
    assert time.process_time() - started < 20
