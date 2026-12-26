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

"""Marks that the first reading of a scan passed over are found, read by themselves, and put in the right place.

The pages are drawn here, and a stand-in does the reading, so these tests need no tesseract. Sizes are in pixels. The
words that were read already are 40 high, unless a test says otherwise, and the search works in steps of 4.
"""

import pytest
from PIL import Image, ImageDraw

from app.pdf.ocr_second_look import look_again, unread_marks

MARK = (400, 100, 440, 140)


def word(x0: float, y0: float, x1: float, y1: float, text: str = "Fee", conf: float = 96.0) -> dict:
    return {"text": text, "x0": x0, "y0": y0, "x1": x1, "y1": y1, "conf": conf}


KNOWN = word(100, 100, 200, 140)


@pytest.fixture
def page(tmp_path):
    def draw(*ink, shade: int = 0, size: tuple[int, int] = (1000, 600)) -> str:
        image = Image.new("L", size, 255)
        for x0, y0, x1, y1 in ink:
            ImageDraw.Draw(image).rectangle((x0, y0, x1 - 1, y1 - 1), fill=shade)
        image.save(tmp_path / "page.png")
        return str(tmp_path / "page.png")

    return draw


def nobody(path: str) -> list[dict]:
    return []


def box(found: dict) -> tuple:
    return found["x0"], found["y0"], found["x1"], found["y1"]


def reads_pieces(path: str) -> list[dict]:
    """Reads nothing on the page, and one word on each line of the sheet with the pieces cut from it."""
    if not path.endswith(".cells.png"):
        return []
    with Image.open(path) as opened:
        ink = opened.convert("L").point(lambda shade: 255 if shade < 150 else 0)
    lines: list[tuple[int, int]] = []
    for y in range(ink.height):
        if ink.crop((0, y, ink.width, y + 1)).getbbox():
            start = lines.pop()[0] if lines and lines[-1][1] == y else y
            lines.append((start, y + 1))
    boxes = [(start, end, ink.crop((0, start, ink.width, end)).getbbox()) for start, end in lines]
    return [word(across[0], start, across[2], end, "read") for start, end, across in boxes]


def reads_on_the_page(*words: dict):
    return lambda path: [] if path.endswith(".cells.png") else [dict(w) for w in words]


# Which ink is a mark


def test_ink_beside_a_word_is_a_mark(page):
    assert unread_marks(page(MARK), [KNOWN]) == [MARK]


def test_nothing_is_a_mark_on_a_page_without_words(page):
    assert unread_marks(page(MARK), []) == []


@pytest.mark.parametrize(("shade", "marks"), [(149, [MARK]), (150, [])])
def test_faint_ink_is_the_color_of_the_paper(page, shade, marks):
    assert unread_marks(page(MARK, shade=shade), [KNOWN]) == marks


def test_a_word_that_was_read_is_not_a_mark(page):
    """Not even a strip along one of its sides, when it is small print."""
    small = (100, 100, 160, 108)
    assert unread_marks(page(small), [word(*small)]) == []


def test_ink_that_touches_is_one_mark_also_when_only_the_corners_touch(page):
    down = [(400, 100, 412, 112), (412, 112, 424, 124), (424, 124, 440, 140)]
    up = [(624, 100, 640, 112), (612, 112, 624, 124), (600, 124, 612, 140)]
    assert sorted(unread_marks(page(*down, *up), [KNOWN])) == [(400, 100, 440, 140), (600, 100, 640, 140)]


def test_strokes_that_meet_lower_down_are_one_mark(page):
    """As in the letter U, and in a W, whose strokes meet two at a time."""
    u = [(400, 100, 408, 132), (432, 100, 440, 132), (400, 132, 440, 140)]
    w = [(600, 100, 604, 132), (616, 100, 620, 132), (636, 100, 640, 132), (600, 132, 640, 140)]
    assert sorted(unread_marks(page(*u, *w), [KNOWN])) == [(400, 100, 440, 140), (600, 100, 640, 140)]


@pytest.mark.parametrize(("y0", "y1", "is_mark"), [(112, 128, False), (108, 128, True), (80, 160, True), (76, 160, False)])
def test_a_mark_is_between_half_and_twice_as_high_as_a_word(page, y0, y1, is_mark):
    assert bool(unread_marks(page((400, y0, 440, y1)), [KNOWN])) == is_mark


@pytest.mark.parametrize(("width", "is_mark"), [(8, False), (12, True)])
def test_a_thin_line_is_not_a_mark(page, width, is_mark):
    assert bool(unread_marks(page((400, 100, 400 + width, 180)), [word(100, 100, 200, 180)])) == is_mark


@pytest.mark.parametrize(("y0", "is_mark"), [(80, True), (76, False), (120, True), (124, False)])
def test_a_mark_is_on_the_line_of_a_word(page, y0, is_mark):
    """Its middle is level with some part of the word."""
    assert bool(unread_marks(page((400, y0, 440, y0 + 40)), [KNOWN])) == is_mark


@pytest.mark.parametrize(("ink", "is_mark"), [
    ((205, 100, 220, 140), False), ((208, 100, 220, 140), True),
    ((80, 100, 95, 140), False), ((80, 100, 92, 140), True),
    ((205, 100, 240, 140), False), ((205, 100, 244, 140), True),
])
def test_a_sliver_close_to_a_word_belongs_to_it(page, ink, is_mark):
    """The box around a word can be a little too narrow. A piece as wide as the word is high is more than a sliver."""
    assert bool(unread_marks(page(ink), [KNOWN])) == is_mark


def frame(x0: int, y0: int, x1: int, y1: int) -> list[tuple[int, int, int, int]]:
    return [(x0, y0, x1, y0 + 4), (x0, y1 - 4, x1, y1), (x0, y0, x0 + 4, y1), (x1 - 4, y0, x1, y1)]


@pytest.mark.parametrize(("width", "height", "is_mark"), [(164, 164, False), (160, 164, True), (164, 160, True)])
def test_marks_inside_a_picture_are_part_of_it(page, width, height, is_mark):
    """Ink is a picture when it is more than four words high, and wider than that too."""
    inside = (460, 100, 500, 140)
    assert unread_marks(page(*frame(400, 40, 400 + width, 40 + height), inside), [KNOWN]) == ([inside] if is_mark else [])


def test_a_mark_in_the_corner_of_a_picture_is_part_of_it(page):
    """The lines of this picture cross in its middle, so its corners are empty."""
    cross = [(500, 100, 508, 400), (400, 248, 600, 256)]
    corners = [(400, 100, 440, 140), (560, 360, 600, 400)]
    beside = [KNOWN, word(100, 360, 200, 400)]
    assert unread_marks(page(*cross, *corners), beside) == []
    outside = [(360, 100, 396, 140), (604, 360, 640, 400)]
    assert sorted(unread_marks(page(*cross, *outside), beside)) == outside


@pytest.mark.parametrize(("more", "count"), [([], 400), ([(800, 100, 812, 112)], 0)])
def test_a_page_with_more_than_400_marks_is_a_picture(page, more, count):
    dots = [(300 + n % 20 * 20, 100 + n // 20 * 20, 312 + n % 20 * 20, 112 + n // 20 * 20) for n in range(400)]
    words = [word(100, 96 + n * 20, 200, 116 + n * 20) for n in range(20)]
    assert len(unread_marks(page(*dots, *more), words)) == count


# Reading again


def test_a_page_without_marks_is_not_read_again(page):
    assert look_again(page(box(KNOWN)), [KNOWN], lambda _: pytest.fail("read again")) == ([], False)


def test_a_mark_that_nobody_can_read_is_reported(page):
    assert look_again(page(MARK), [KNOWN], nobody) == ([], True)


def test_a_mark_that_is_read_on_the_page_is_not_read_by_itself(page):
    def read(path: str) -> list[dict]:
        assert not path.endswith(".cells.png")
        return [word(*MARK, "12")]

    assert look_again(page(MARK), [KNOWN], read) == ([word(*MARK, "12")], False)


def test_what_the_page_leaves_unread_is_read_by_itself(page):
    other = (400, 300, 440, 340)

    def read(path: str) -> list[dict]:
        return reads_pieces(path) or [word(*MARK, "12")]

    found, unread = look_again(page(MARK, other), [KNOWN, word(100, 300, 200, 340)], read)
    assert [box(w) for w in found] == [MARK, other] and not unread


def test_a_file_that_is_not_a_picture_adds_nothing(tmp_path):
    (tmp_path / "page.png").write_bytes(b"no picture")
    assert look_again(str(tmp_path / "page.png"), [KNOWN], nobody) == ([], False)


@pytest.mark.parametrize(("text", "conf", "kept"), [
    ("7", 60, True), ("7", 59, False), ("ab", 60, True), ("ab", 59, False),
    ("I", 90, True), ("I", 89, False), ("--", 99, False), ("$5", 60, True),
])
def test_a_second_reading_must_be_sure(page, text, conf, kept):
    """More so for a lone letter, because what is left of a line of the table looks like one."""
    found, unread = look_again(page(MARK), [KNOWN], reads_on_the_page(word(*MARK, text, conf)))
    assert (bool(found), unread) == (kept, not kept)


@pytest.mark.parametrize(("place", "kept"), [
    ((390, 110, 410, 130), True), ((389, 110, 409, 130), False),
    ((410, 90, 430, 110), True), ((410, 89, 430, 109), False),
    ((420, 90, 520, 150), True), ((421, 90, 521, 150), False),
    ((390, 120, 450, 170), True), ((390, 121, 450, 171), False),
])
def test_a_word_of_the_second_reading_must_be_on_a_mark(page, place, kept):
    """At least half of the smaller of the two is inside the other."""
    found, _ = look_again(page(MARK), [KNOWN], reads_on_the_page(word(*place, "12")))
    assert bool(found) == kept


@pytest.mark.parametrize(("x0", "kept"), [(188, False), (189, True)])
def test_a_word_is_not_read_twice(page, x0, kept):
    """A fifth of the new word is on one that was read before."""
    found, _ = look_again(page((208, 100, 248, 140)), [KNOWN], reads_on_the_page(word(x0, 100, 248, 140, "12")))
    assert bool(found) == kept


@pytest.mark.parametrize(("bottom", "kept"), [(160, True), (161, False)])
def test_a_word_more_than_twice_as_high_as_the_others_is_a_mistake(page, bottom, kept):
    found, _ = look_again(page(MARK), [KNOWN], reads_on_the_page(word(400, 80, 440, bottom, "12")))
    assert bool(found) == kept


# Reading the marks by themselves


def places(path: str, *known: dict) -> list[tuple]:
    found, _ = look_again(path, [*known], reads_pieces)
    return [box(w) for w in found]


def test_words_read_by_themselves_go_back_to_their_place(page):
    marks = [(400, 100, 440, 140), (400, 300, 520, 340), (700, 100, 740, 140)]
    assert sorted(places(page(*marks), KNOWN, word(100, 300, 200, 340))) == marks


def test_marks_at_the_edges_of_the_page_go_back_to_their_place(page):
    marks = [(0, 0, 40, 40), (960, 560, 1000, 600)]
    assert sorted(places(page(*marks), word(100, 0, 200, 40), word(100, 560, 200, 600))) == marks


@pytest.mark.parametrize(("second", "together"), [((468, 100, 508, 140), True), ((472, 100, 512, 140), False)])
def test_marks_close_together_are_read_as_one(page, second, together):
    """The digits of a number are separate marks. Less than 0.8 of a word's height is close."""
    found = places(page(MARK, second), KNOWN)
    assert found == ([(400, 100, second[2], 140)] if together else [MARK, second])


@pytest.mark.parametrize(("y0", "together"), [(124, True), (128, False)])
def test_marks_on_two_lines_are_read_apart(page, y0, together):
    """They are on one line when they share more than 0.3 of their height."""
    second = (460, y0, 500, y0 + 40)
    found = places(page(MARK, second), KNOWN, word(100, 144, 200, 184))
    assert found == ([(400, 100, 500, y0 + 40)] if together else [MARK, second])


@pytest.mark.parametrize("marks", [
    [(400, 96, 440, 160), (460, 152, 480, 172)],
    [(400, 152, 420, 172), (440, 96, 480, 160)],
], ids=["the small one last", "the small one first"])
def test_a_small_mark_is_on_the_line_of_a_tall_one(page, marks):
    """The height of the smaller of the two counts."""
    assert places(page(*marks), KNOWN, word(100, 150, 200, 190)) == [(400, 96, 480, 172)]


@pytest.mark.parametrize(("middle", "kept"), [(79, False), (80, True), (152, True), (153, False)])
def test_what_is_read_between_the_pieces_is_left_out(page, middle, kept):
    """The piece with this mark is on the sheet from 80 to 152: the mark, and a little of the page around it."""
    def read(path: str) -> list[dict]:
        return [word(90, middle - 40, 150, middle + 40, "12")] if path.endswith(".cells.png") else []

    found, _ = look_again(page(MARK), [KNOWN], read)
    assert bool(found) == kept


def test_the_sheet_is_removed(page, tmp_path):
    look_again(page(MARK), [KNOWN], reads_pieces)
    assert [p.name for p in tmp_path.iterdir()] == ["page.png"]
