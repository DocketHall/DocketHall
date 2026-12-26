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

"""What becomes of the words that OCR finds: which pages are read, for how long, and what staff are told.

A stand-in answers for tesseract, so these tests need none. test_stamped_scans.py and test_repairing_scans.py use the real one.
"""

import pymupdf
import pytest
from PIL import Image

from app.pdf import ocr
from app.pdf.extraction import Extraction
from tests.support.scans import joined, page_of, use_fake_tesseract, word

STAMP = "Received by the sample clerk"
TYPED = "A typed page of the sample report, with enough words on it that nobody takes it for a scan."
GARBLED = "/12 /45 /33 /27 /81 /19 /64 /52 /38"


def sentences(count: int = 25) -> list[dict]:
    """Lines of four words each."""
    return [word(text, 100 + n * 110, 200 + y * 30, 200 + n * 110, 220 + y * 30)
            for y in range(count) for n, text in enumerate(("Repairs", "began", "last", "spring"))]


@pytest.fixture
def tesseract(monkeypatch):
    return use_fake_tesseract(monkeypatch)


@pytest.fixture
def blank(tmp_path) -> str:
    Image.new("L", (1000, 600), 255).save(tmp_path / "page.png")
    return str(tmp_path / "page.png")


@pytest.fixture
def marked(tmp_path) -> str:
    """A page with a mark to the right of the first line of ``sentences``."""
    image = Image.new("L", (1000, 600), 255)
    image.paste(0, (700, 200, 720, 220))
    image.save(tmp_path / "page.png")
    return str(tmp_path / "page.png")


def told(result: dict, words: str) -> bool:
    return any(words in warning for warning in result["warnings"])


# One image


def test_an_image_that_tesseract_failed_on_has_no_text(tesseract, blank):
    tesseract.says = lambda path, layout: sentences(1)
    assert ocr._ocr_single_image(blank) == "Repairs began last spring"
    tesseract.exit_code = 1
    assert ocr._ocr_single_image(blank) == ""


@pytest.mark.parametrize(("first_takes", "again"), [(43, [2]), (44, [])])
def test_marks_are_read_again_only_while_there_is_time(tesseract, marked, first_takes, again):
    """More than one second must be left of the 45 for the whole page."""
    tesseract.says = lambda path, layout: sentences(1) if layout == "3" else []
    tesseract.takes = {"3": first_takes, "6": 5}
    found = set()
    ocr._ocr_single_image(marked, timeout=45, found=found)
    assert [seconds for layout, seconds in tesseract.asked if layout == "6"] == again
    assert found == {"marks"}


def test_marks_that_stay_unread_do_not_change_the_text(tesseract, marked):
    tesseract.says = lambda path, layout: sentences(1) if layout == "3" else []
    assert ocr._ocr_single_image(marked) == "Repairs began last spring"


def test_marks_are_mentioned_only_when_there_are_some(tesseract, blank):
    tesseract.says = lambda path, layout: sentences(1)
    found = set()
    ocr._ocr_single_image(blank, found=found)
    assert found == set()


@pytest.mark.parametrize(("conf", "turn", "sure", "is_turned"), [
    (50, 90, 2.0, True), (50, 90, 1.9, False), (50, 0, 9.0, False), (95, 90, 9.0, False),
])
def test_a_page_is_turned_when_it_reads_badly_and_tesseract_is_sure_enough(tesseract, blank, conf, turn, sure, is_turned):
    tesseract.says = lambda path, layout: [{**w, "conf": conf} for w in sentences(1)]
    tesseract.turned = lambda path: (turn, sure)
    found = set()
    text = ocr._ocr_single_image(blank, found=found)
    assert (text, found) == (("", {"turned"}) if is_turned else ("Repairs began last spring", set()))


# Which pages are read


def test_a_typed_page_is_not_read(tesseract):
    result = ocr.extract_pdf_document(joined(page_of(TYPED * 4), page_of(TYPED * 4, 1.0)))
    assert not tesseract.asked and not result["used_ocr"] and result["stamped_pages"] == []


def test_real_scans_come_before_pages_that_may_be_photos(tesseract, monkeypatch):
    """The limit on pages is spent on the scans first."""
    monkeypatch.setattr(ocr, "MAX_OCR_PAGES", 1)
    tesseract.says = lambda path, layout: sentences()
    result = ocr.extract_pdf_document(joined(page_of(STAMP, 1.0), page_of("", 1.0)))
    assert result["ocr_pages"] == [2] and result["stamped_pages"] == [1]
    assert told(result, "Any words in the picture on page(s) 1 were not read") and result["unread_pages"] == []


def ink_at_the_top(path: str) -> bool:
    """Whether the typed line of ``page_of`` is in the drawing."""
    with Image.open(path) as image:
        return image.convert("L").crop((0, 0, image.width, 150)).getextrema()[0] < 100


def test_the_words_of_a_stamped_scan_are_added_and_the_stamp_is_not_read_again(tesseract):
    drawn = []

    def says(path, layout):
        drawn.append(ink_at_the_top(path))
        return sentences()

    tesseract.says = says
    result = ocr.extract_pdf_document(joined(page_of(TYPED * 4), page_of(STAMP, 1.0)))
    assert drawn == [False]
    assert result["added_to_pages"] == result["scan_pages"] == result["ocr_pages"] == [2]
    assert result["pages_text"][1].startswith(f"{STAMP}\nRepairs began last spring\n")


def test_typed_text_that_makes_no_sense_is_read_from_the_drawing_and_replaced(tesseract):
    drawn = []

    def says(path, layout):
        drawn.append(ink_at_the_top(path))
        return sentences(1)

    tesseract.says = says
    result = ocr.extract_pdf_document(page_of(GARBLED, 1.0))
    assert drawn == [True]
    assert result["pages_text"] == ["Repairs began last spring"] and result["added_to_pages"] == []


def test_a_page_that_cannot_be_drawn_is_named(tesseract, monkeypatch):
    real = ocr.run_job

    def run_job(worker, job, *args, **options):
        if job == "page_image":
            raise ocr.UnreadablePdfError("too complex")
        return real(worker, job, *args, **options)

    monkeypatch.setattr(ocr, "run_job", run_job)
    result = ocr.extract_pdf_document(page_of("", 1.0))
    assert result["unread_pages"] == [1] and told(result, "Page 1 could not be read: too complex or damaged to draw")


# A scan, or a photo with a caption


def dark_below() -> Image.Image:
    """Mostly dark, with a light part at the top where the words are, and a little ink in the first word."""
    image = Image.new("L", (100, 100), 0)
    image.paste(230, (0, 0, 100, 60))
    for x in (10, 12, 14):
        image.putpixel((x, 18), 0)
    return image


def test_a_picture_with_much_ink_outside_its_words_is_not_a_scan(tesseract):
    """Its words are still worth adding, but the file need not be refused."""
    tesseract.says = lambda path, layout: sentences(5)
    result = ocr.extract_pdf_document(page_of(STAMP, 1.0, picture=dark_below()))
    assert result["scan_pages"] == [] and result["added_to_pages"] == [1]
    assert not ocr.scans_with_unread_words(page_of(STAMP, 1.0, picture=dark_below()))


def test_a_photo_with_a_word_or_two_gains_nothing(tesseract):
    tesseract.says = lambda path, layout: sentences(1)
    result = ocr.extract_pdf_document(joined(page_of(TYPED * 4), page_of(STAMP, 1.0)))
    assert result["pages_text"][1] == STAMP and result["added_to_pages"] == result["ocr_pages"] == []
    assert told(result, "few or no clear words in the picture on page(s) 2, so it added none")


def test_marks_beside_the_text_are_mentioned_with_their_page(tesseract):
    picture = Image.new("L", (1111, 1111), 230)
    picture.paste(0, (700, 200, 720, 220))
    tesseract.says = lambda path, layout: sentences(1) if layout == "3" else []
    result = ocr.extract_pdf_document(joined(page_of(TYPED * 4), page_of("", 1.0, picture=picture)))
    assert told(result, "Page(s) 2 have marks beside the text")
    tesseract.says = lambda path, layout: sentences(1)
    assert not told(ocr.extract_pdf_document(page_of("", 1.0)), "have marks beside the text")


def sideways(count: int):
    """Read badly until the drawing is turned: the picture is wider than high afterwards."""
    def says(path: str, layout: str) -> list[dict]:
        with Image.open(path) as image:
            upright = image.width > image.height
        return sentences(count) if upright else [{**w, "conf": 40} for w in sentences(1)]

    return says


def tall(typed: str = STAMP) -> bytes:
    with pymupdf.open(stream=page_of(typed, 1.0), filetype="pdf") as doc:
        doc[0].set_cropbox((0, 0, 380, 400))
        return doc.tobytes()


def test_a_sideways_stamped_scan_is_turned_to_see_that_it_is_a_scan(tesseract):
    tesseract.turned = lambda path: (90, 9.0)
    tesseract.says = sideways(25)
    raw = joined(page_of(TYPED * 4), tall())
    assert ocr.scans_with_unread_words(raw) == [2]
    assert all(seconds <= 21 for _, seconds in tesseract.asked)
    result = ocr.extract_pdf_document(raw)
    assert result["unread_pages"] == [2] and told(result, "The scan of page(s) 2 is sideways or upside down")


def test_a_sideways_photo_with_a_few_words_is_only_a_photo(tesseract):
    """Its words would come out sideways, so they are not added."""
    tesseract.turned = lambda path: (90, 9.0)
    tesseract.says = sideways(3)
    result = ocr.extract_pdf_document(tall())
    assert result["unread_pages"] == [] and result["added_to_pages"] == []
    assert told(result, "few or no clear words") and not told(result, "is sideways")


# While somebody waits for an upload


def test_an_upload_waits_about_twenty_seconds_for_ocr_at_most(tesseract):
    """Five to get a turn, and fifteen to read."""
    tesseract.says = lambda path, layout: sentences()
    assert ocr.scans_with_unread_words(page_of(STAMP, 1.0)) == [1]
    assert tesseract.asked == [("3", 21)]


def test_at_most_four_pages_are_read_while_an_upload_waits(tesseract):
    tesseract.says = lambda path, layout: sentences()
    assert ocr.scans_with_unread_words(joined(*[page_of(STAMP, 1.0)] * 10)) == [1, 4, 7, 10]


@pytest.fixture
def busy():
    assert ocr._TENANT_OCR_LIMITER.acquire("default")
    yield
    ocr._TENANT_OCR_LIMITER.release("default")


def test_an_upload_does_not_wait_long_for_other_documents(tesseract, busy):
    tesseract.says = lambda path, layout: sentences()
    before = tesseract.now
    assert ocr.scans_with_unread_words(page_of(STAMP, 1.0)) == []
    assert tesseract.now - before == pytest.approx(5, abs=0.3) and not tesseract.asked


def test_a_repair_waits_longer_and_then_says_that_ocr_was_busy(tesseract, busy):
    before = tesseract.now
    result = ocr.extract_pdf_document(page_of("", 1.0))
    assert tesseract.now - before == pytest.approx(ocr.OCR_SLOT_WAIT_SECONDS, abs=0.3)
    assert told(result, "busy with other documents") and result["unread_pages"] == [1]


def test_nothing_is_judged_without_tesseract(tesseract, monkeypatch):
    tesseract.says = lambda path, layout: sentences()
    monkeypatch.setattr(ocr, "_tesseract_available", lambda: False)
    assert ocr.scans_with_unread_words(page_of(STAMP, 1.0)) == [] and not tesseract.asked


# What staff are told


def test_unread_pages_are_told_apart_from_pages_that_may_be_photos():
    out = Extraction()
    out.stamped = {2}
    out.note_unread([1, 2, 3], "out of time.")
    assert out.warnings == ["Any words in the picture on page(s) 2 were not read: out of time.", "Pages 1, 3 could not be read: out of time."]
    assert out.unread_pages == [1, 3] and out.notes == out.warnings[:1]


def test_one_unread_page_is_a_page():
    out = Extraction()
    out.note_unread([4], "out of time.")
    assert out.warnings == ["Page 4 could not be read: out of time."]
