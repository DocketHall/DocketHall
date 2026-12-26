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

"""Which pages count as pictures, stamped scans and scans that OCR has read. None of this needs tesseract."""

import io

import pymupdf
import pytest
from PIL import Image

from app.pdf.check_worker import barely_typed_pages, image_only_pages, inspect_pdf, recognised_pages
from app.pdf.picture_pages import is_mostly_picture, is_picture_with_typing
from app.pdf.stamped_scans import dark_pixels, has_clear_words, is_scanned_text, turn_picture, without_typed
from app.pdf_accessibility.repair_worker import add_text_layer
from tests.support.scans import page_of, word


def lines(count: int, words: int = 4, **more) -> list[dict]:
    return [word("beam", 100 + n * 110, 100 + y * 45, 200 + n * 110, 140 + y * 45, **more) for y in range(count) for n in range(words)]


# What OCR read, against what the page has as text


@pytest.mark.parametrize(("read", "repeats"), [
    (word("Received"), True), (word("received,"), True), (word("Footbridge"), False),
    (word("Received", 150, 100, 250, 140), True), (word("Received", 151, 100, 251, 140), False),
    (word("Received", 180, 100, 220, 140), True), (word("Received", 181, 100, 221, 140), False),
    (word("Received", 50, 100, 400, 140), True),
    (word("Received", 100, 139, 200, 179), True), (word("Received", 100, 140, 200, 180), False),
    (word("Received", 100, 60, 200, 100), False),
])
def test_a_word_that_the_page_has_as_text_in_the_same_place_is_left_out(read, repeats):
    """In the same place: some of the height and at least half of the narrower word are shared."""
    assert without_typed([read], [word("RECEIVED")]) == ([] if repeats else [read])


def test_half_of_a_narrow_typed_word_is_enough():
    read = word("Received", 100, 100, 400, 140)
    assert without_typed([read], [word("Received", 380, 100, 420, 140)]) == []
    assert without_typed([read], [word("Received", 381, 100, 421, 140)]) == [read]


@pytest.mark.parametrize(("read", "repeats"), [("commissxyz", True), ("commiswxyz", False)])
def test_a_misread_word_still_counts_as_the_typed_one(read, repeats):
    """Seven of ten letters are the same, or six."""
    assert bool(without_typed([word(read)], [word("commission")])) != repeats


@pytest.mark.parametrize(("words", "enough"), [
    (lines(1, 5), True), (lines(1, 4), False),
    (lines(1, 5, conf=70), True), (lines(1, 5, conf=69), False),
    ([word("St")] * 5, True), ([word("7a")] * 5, False), ([word("1250")] * 5, False),
])
def test_five_clear_words_are_worth_adding(words, enough):
    assert has_clear_words(words) == enough


@pytest.mark.parametrize(("words", "ink_in_words", "is_scan"), [
    (lines(5), 0.5, True), (lines(5), 0.49, False),
    ([*lines(4), *lines(1, 3)], 1.0, False),
    (lines(7, 3), 1.0, False),
    (lines(25), 0.0, True), ([*lines(24), word("beam", 100, 2000, 200, 2040)], 0.49, False),
    (lines(5, conf=69), 1.0, False),
    ([], 1.0, False),
])
def test_a_scan_of_a_text_has_sentences_and_little_other_ink(words, ink_in_words, is_scan):
    """Twenty clear words in lines of four or more, and half of the ink in words. A hundred such words are always a text."""
    assert is_scanned_text(words, ink_in_words) == is_scan


@pytest.fixture
def picture(tmp_path):
    def draw(*dots: tuple[int, int], shade: int = 0, size: tuple[int, int] = (300, 200)) -> str:
        image = Image.new("L", size, 255)
        for dot in dots:
            image.putpixel(dot, shade)
        image.save(tmp_path / "page.png")
        return str(tmp_path / "page.png")

    return draw


@pytest.mark.parametrize(("shade", "count"), [(149, 2), (150, 0)])
def test_dark_pixels_are_counted(picture, shade, count):
    assert dark_pixels(picture((10, 10), (150, 120), shade=shade)) == count


@pytest.mark.parametrize(("inside", "outside"), [
    ((96, 120), (95, 120)), ((204, 120), (205, 120)), ((150, 96), (150, 95)), ((150, 144), (150, 145)),
])
def test_ink_up_to_four_pixels_from_a_word_is_part_of_it(picture, inside, outside):
    file = picture(inside, outside)
    assert dark_pixels(file) == 2 and dark_pixels(file, [word("beam")]) == 1
    assert dark_pixels(file, []) == 0


def test_a_picture_is_turned_clockwise(picture):
    file = picture((0, 0))
    turn_picture(file, 90)
    with Image.open(file) as turned:
        assert turned.size == (200, 300) and turned.getpixel((199, 0)) == 0


# Pages of a PDF


@pytest.mark.parametrize(("covered", "share", "mostly"), [
    (0.375, 0.375, False), (0.38, 0.375, True), (0.75, 0.75, False), (0.76, 0.75, True), (0.0, 0.4, False),
])
def test_a_page_is_mostly_picture_when_pictures_cover_more_than_a_share_of_it(covered, share, mostly):
    with pymupdf.open(stream=page_of(covered=covered)) as doc:
        assert is_mostly_picture(doc[0], share) == mostly


def test_a_wide_flat_picture_is_measured_by_its_height_too():
    with pymupdf.open(stream=page_of()) as doc:
        out = io.BytesIO()
        Image.new("L", (10, 10), 200).save(out, format="PNG")
        doc[0].insert_image((0, 300, 400, 400), stream=out.getvalue(), keep_proportion=False)
        assert not is_mostly_picture(doc[0])


@pytest.mark.parametrize(("chars", "covered", "stamped"), [
    (0, 1.0, False), (1, 1.0, True), (249, 1.0, True), (250, 1.0, False), (40, 0.8, False), (40, 0.9, True),
])
def test_a_stamped_scan_is_almost_all_picture_with_a_few_lines_of_text(chars, covered, stamped):
    with pymupdf.open(stream=page_of(covered=covered)) as doc:
        assert is_picture_with_typing(doc[0], chars) == stamped


STAMP_19, STAMP_20 = "Received-stamp-0042", "Received-stamp-00042"


@pytest.mark.parametrize(("raw", "pictures", "with_text"), [
    (page_of(STAMP_19, 1.0), [1], 1), (page_of(STAMP_20, 1.0), [], 1), (page_of("", 1.0), [1], 0),
    (page_of(STAMP_19), [], 1),
    (page_of(drawn=201), [1], 0), (page_of(drawn=200), [], 0), (page_of(STAMP_20, drawn=201), [], 1),
], ids=["19 letters", "20 letters", "no text", "no picture", "201 lines", "200 lines", "201 lines and text"])
def test_a_page_is_a_picture_when_it_has_next_to_no_text(raw, pictures, with_text):
    assert image_only_pages(raw) == (pictures, with_text)


@pytest.mark.parametrize(("typed", "covered", "pages"), [
    (STAMP_19, 1.0, []), (STAMP_20, 1.0, [1]), (STAMP_20, 0.5, []), ("word " * 60, 1.0, []),
])
def test_a_page_with_a_few_typed_lines_on_a_picture_is_found(typed, covered, pages):
    assert barely_typed_pages(page_of(typed, covered)) == pages


@pytest.mark.parametrize(("typed", "covered", "hidden", "pages"), [
    ("", 1.0, "The words of the scan", [1]), ("", 1.0, "", []),
    (STAMP_19, 0.7, "The words of the scan", [1]), (STAMP_20, 0.7, "The words of the scan", []),
    (STAMP_20, 1.0, "The words of the scan", [1]), (STAMP_20, 1.0, "", []),
])
def test_a_scan_that_ocr_has_read_is_found_by_its_hidden_text(typed, covered, hidden, pages):
    """A page with 20 letters that show is one only when the picture fills it."""
    assert recognised_pages(page_of(typed, covered, hidden)) == pages


def text_check(raw: bytes) -> str:
    return next(c["detail"] for c in inspect_pdf(raw)["checks"] if c["id"] == "text")


def test_staff_are_told_to_add_words_only_when_ocr_has_not_done_so():
    asks = "until OCR adds them"
    assert asks in text_check(page_of(STAMP_20, 1.0))
    read = text_check(page_of(STAMP_20, 1.0, "The words of the scan"))
    assert "text added by OCR" in read and asks not in read


@pytest.mark.parametrize("entry", ["/MarkInfo", "/StructTreeRoot"])
def test_half_of_the_tag_entries_do_not_make_a_tagged_file(entry):
    with pymupdf.open(stream=page_of("A page with words that are not in any tag"), filetype="pdf") as doc:
        value = "<</Marked true>>" if entry == "/MarkInfo" else "<</Type/StructTreeRoot>>"
        doc.xref_set_key(doc.pdf_catalog(), entry[1:], value)
        assert not inspect_pdf(doc.tobytes())["is_tagged"]


# Adding what OCR read


@pytest.mark.parametrize(("typed", "added"), [(STAMP_19, [1]), (STAMP_20, [])])
def test_words_are_not_added_to_a_page_that_has_text(typed, added):
    answer, _ = add_text_layer(page_of(typed, 1.0), ["The words of the scan"], {"0": [word("beam", 20, 200, 60, 210)]})
    assert answer == {"added": added, "missing": []}


def test_words_come_on_top_of_a_stamp_only_on_the_pages_named():
    with pymupdf.open(stream=page_of(STAMP_20, 1.0)) as doc:
        doc.fullcopy_page(0)
        raw = doc.tobytes()
    words = {str(n): [word("beam", 20, 200, 60, 210)] for n in range(2)}
    answer, out = add_text_layer(raw, ["beam", "beam"], words, add_to=[2])
    assert answer == {"added": [2], "missing": []}
    with pymupdf.open(stream=out, filetype="pdf") as doc:
        assert ["beam" in page.get_text() for page in doc] == [False, True]
        assert STAMP_20 in doc[1].get_text()


def test_a_stamped_page_without_new_words_is_left_alone():
    assert add_text_layer(page_of(STAMP_20, 1.0), [STAMP_20], {}, add_to=[1]) == ({"added": [], "missing": []}, b"")
