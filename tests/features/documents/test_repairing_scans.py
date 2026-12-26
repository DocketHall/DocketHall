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

"""What repairing a scan says and writes: mixed, turned, columned, other-language and locked files."""

import base64
import io
import re
import shutil

import pymupdf
import pytest
from fastapi import HTTPException
from PIL import Image, ImageDraw, ImageFont

from app.pdf import ocr
from app.pdf_accessibility import remediate

needs_tesseract = pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract is not installed")

NOTICE = [
    "Notice of water main flushing", "Crews will flush water mains on Alder Street",
    "from eight in the morning until three.", "Residents may see cloudy water for a while.",
]


def sheet(*blocks: tuple[int, int, list[str]]) -> Image.Image:
    """A white page at 200 dots per inch with lines of text at the places given."""
    image = Image.new("L", (1700, 2200), 255)
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=40)
    for x, y, lines in blocks:
        for number, line in enumerate(lines):
            draw.text((x, y + number * 70), line, fill=0, font=font)
    return image


def add_scan(doc, image: Image.Image, rotate: int = 0):
    out = io.BytesIO()
    image.save(out, format="PNG")
    page = doc.new_page(width=image.width * 72 / 200, height=image.height * 72 / 200)
    page.insert_image(page.rect, stream=out.getvalue())
    page.set_rotation(rotate)
    return page


def scan(image: Image.Image, rotate: int = 0, language: str = "") -> bytes:
    with pymupdf.open() as doc:
        add_scan(doc, image, rotate)
        if language:
            doc.set_language(language)
        return doc.tobytes()


def repair(raw: bytes) -> tuple[list[str], list[str]]:
    """The text of each page afterwards, and what the repair says it did."""
    out, _, _, actions = remediate.remediate_pdf_bytes(raw, title="Sample")
    with pymupdf.open(stream=out, filetype="pdf") as doc:
        return [" ".join(page.get_text().split()) for page in doc], actions


def said(actions: list[str], words: str) -> bool:
    return any(words in action for action in actions)


@needs_tesseract
def test_only_the_scanned_page_of_a_mixed_file_gains_text():
    with pymupdf.open() as doc:
        doc.new_page().insert_text((60, 80), "Typed cover page of the flushing notice")
        add_scan(doc, sheet((150, 200, NOTICE)))
        doc.new_page().insert_text((60, 80), "Typed closing page of the flushing notice")
        raw = doc.tobytes()
    pages, actions = repair(raw)
    assert pages[0] == "Typed cover page of the flushing notice"
    assert "flush water mains on Alder Street" in pages[1]
    assert pages[2] == "Typed closing page of the flushing notice"
    assert said(actions, "OCR text layer to page(s) 2.")


@needs_tesseract
@pytest.mark.parametrize("turn", [90, 180, 270])
def test_a_scan_lying_the_wrong_way_is_left_alone_and_said_to_be(turn):
    pages, actions = repair(scan(sheet((150, 200, NOTICE)).rotate(turn, expand=True)))
    assert pages == [""]
    assert said(actions, "page(s) 1 is sideways or upside down")
    assert said(actions, "Page(s) 1 still have no readable text")
    assert not said(actions, "Added searchable")


@needs_tesseract
def test_a_page_turned_back_by_the_file_gets_its_text_where_the_picture_shows_it():
    raw = scan(sheet((150, 200, NOTICE)).rotate(90, expand=True), rotate=90)
    out = remediate.remediate_pdf_bytes(raw, title="Sample")[0]
    with pymupdf.open(stream=out, filetype="pdf") as doc:
        page = doc[0]
        first = pymupdf.Rect(page.get_text("words")[0][:4]) * page.rotation_matrix
    assert abs(first.x0 - 150 * 72 / 200) < 10 and abs(first.y0 - 200 * 72 / 200) < 10


@needs_tesseract
def test_two_columns_are_read_one_after_the_other():
    left = ["The library will open a new", "reading room next spring.", "Volunteers are welcome to", "help move the shelves."]
    right = ["The parks crew will plant", "forty maple trees along the", "river path in early May.", "Neighbors can adopt a tree."]
    [text], _ = repair(scan(sheet((120, 300, left), (950, 300, right))))
    assert " ".join(left + right) == text


@needs_tesseract
def test_a_table_is_read_row_by_row():
    cells = [(150, 300, ["Permit", "Fence", "Deck"]), (700, 300, ["Fee", "45.00", "120.00"]), (1250, 300, ["Days", "10", "15"])]
    [text], _ = repair(scan(sheet(*cells)))
    assert text == "Permit Fee Days Fence 45.00 10 Deck 120.00 15"


@needs_tesseract
@pytest.mark.parametrize(("language", "warned"), [("es-US", False), ("en-US", False), ("", False), ("vi", True)])
def test_a_language_that_ocr_cannot_read_is_named(language, warned):
    _, actions = repair(scan(sheet((150, 200, NOTICE)), language=language))
    assert said(actions, 'OCR cannot read the language "vi"') is warned
    assert said(actions, "cannot read the language") is warned


@needs_tesseract
@pytest.mark.parametrize(("noise", "warned"), [(1, False), (4, True)])
def test_words_left_out_as_unreadable_are_mentioned(monkeypatch, noise, warned):
    def words(_tsv):
        box = {"y0": 100, "y1": 140}
        return [{"text": f"word{n}", "conf": 10.0 if n < noise else 96.0, "x0": 100 + n * 130, "x1": 200 + n * 130, **box} for n in range(10)]

    monkeypatch.setattr(ocr, "_parse_tsv", words)
    _, actions = repair(scan(sheet((150, 200, NOTICE))))
    assert said(actions, "Some words on page(s) 1 could not be read and were left out.") is warned


def test_a_page_number_is_not_written_twice_and_called_searchable_text(monkeypatch):
    """OCR that reads nothing leaves the page's own short text, which is no new text layer."""
    with pymupdf.open() as doc:
        add_scan(doc, sheet()).insert_text((300, 700), "Page 3")
        raw = doc.tobytes()
    monkeypatch.setattr(remediate, "extract_pdf_document", lambda *_, **__: {"pages_text": ["Page 3"], "unread_pages": [1]})
    pages, actions = repair(raw)
    assert pages == ["Page 3"]
    assert said(actions, "Page(s) 1 still have no readable text") and not said(actions, "Added searchable")


@pytest.mark.parametrize("password", [{"user_pw": "open-me", "owner_pw": "owner"}, {"owner_pw": "owner"}], ids=["to-open", "to-edit"])
def test_a_locked_file_is_refused_with_what_to_do(password):
    with pymupdf.open() as doc:
        doc.new_page().insert_text((60, 80), "A made-up agreement about a fence.")
        raw = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, **password)
    with pytest.raises(HTTPException) as refused:
        remediate.remediate_pdf_bytes(raw)
    assert refused.value.status_code == 400 and "without a password or restrictions" in refused.value.detail


def test_a_file_with_too_many_pages_is_refused():
    with pymupdf.open() as doc:
        for _ in range(501):
            doc.new_page()
        raw = doc.tobytes()
    with pytest.raises(HTTPException) as refused:
        remediate.remediate_pdf_bytes(raw)
    assert refused.value.status_code == 413 and "500 pages" in refused.value.detail


STAMP = "Received by the clerk, stamp 0042"


def stamped(image: Image.Image, typed: str = STAMP, rotate: int = 0) -> bytes:
    with pymupdf.open() as doc:
        page = add_scan(doc, image, rotate)
        page.insert_text(pymupdf.Point(300, 40) * page.derotation_matrix, typed, rotate=rotate)
        return doc.tobytes()


@needs_tesseract
def test_a_file_with_a_scan_and_a_stamped_scan_gains_the_words_of_both():
    with pymupdf.open() as doc:
        add_scan(doc, sheet((150, 200, NOTICE)))
        add_scan(doc, sheet((150, 200, NOTICE))).insert_text((300, 40), STAMP)
        raw = doc.tobytes()
    out, _, after, actions = remediate.remediate_pdf_bytes(raw, title="Sample")
    with pymupdf.open(stream=out, filetype="pdf") as doc:
        assert "Alder Street" in doc[0].get_text() and "Alder Street" in doc[1].get_text()
    assert said(actions, "OCR text layer to page(s) 1-2.")
    [text] = [c for c in after["checks"] if c["id"] == "text"]
    assert text["status"] == "warn"
    assert "Page(s) 1-2 are pictures with text added by OCR, which can be wrong or leave words out." in text["detail"]


@needs_tesseract
@pytest.mark.parametrize("rotate", [0, 90])
def test_a_stamp_is_kept_once_and_the_page_looks_the_same(rotate):
    raw = stamped(sheet((150, 200, NOTICE)).rotate(rotate, expand=True), rotate=rotate)
    out = remediate.remediate_pdf_bytes(raw, title="Sample")[0]
    with pymupdf.open(stream=raw, filetype="pdf") as before, pymupdf.open(stream=out, filetype="pdf") as after:
        text = " ".join(after[0].get_text().split())
        assert before[0].get_pixmap().samples == after[0].get_pixmap().samples
    assert text.startswith(STAMP) and text.count("0042") == 1
    assert text.removeprefix(STAMP).split() == " ".join(NOTICE).split()
    assert remediate.remediate_pdf_bytes(out, title="Sample")[0] == out  # a second repair finds nothing to add


@needs_tesseract
def test_typed_words_that_the_picture_also_shows_are_not_said_twice():
    """A stamp that is typed over its own picture, as some scanners leave it."""
    image = sheet((150, 200, NOTICE))
    with pymupdf.open() as doc:
        page = add_scan(doc, image)
        page.insert_text((150 * 72 / 200, 200 * 72 / 200 + 13), NOTICE[0], fontsize=14)
        raw = doc.tobytes()
    [text], _ = repair(raw)
    assert text.count("flushing") == 1 and "Alder Street" in text


@needs_tesseract
def test_a_photo_with_a_caption_gains_nothing_and_that_is_said():
    pages, actions = repair(stamped(Image.effect_noise((170, 220), 90).resize((1700, 2200)), "The mill in spring, seen from the north"))
    assert pages == ["The mill in spring, seen from the north"]
    assert said(actions, "few or no clear words in the picture on page(s) 1") and not said(actions, "Added searchable")


def ruled_table(rows: list[tuple[str, ...]]) -> Image.Image:
    image = sheet((150, 150, ["Sample fee schedule"]))
    draw = ImageDraw.Draw(image)
    for r, row in enumerate(rows):
        for c, cell in enumerate(row):
            x, y = 150 + c * 450, 300 + r * 100
            draw.rectangle((x, y, x + 450, y + 100), outline=0, width=3)
            draw.text((x + 20, y + 25), cell, fill=0, font=ImageFont.load_default(size=40))
    return image


ROWS = [("Permit", "Fee", "Days"), ("Fence", "45.00", "10"), ("Deck", "120.00", "4"), ("Shed", "60.00", "12"), ("Sign", "35.00", "7")]


@needs_tesseract
@pytest.mark.parametrize("lean", [0, 0.7])
def test_a_lone_digit_in_a_table_is_read_in_its_row(lean):
    image = ruled_table(ROWS).rotate(lean, fillcolor=255, resample=Image.Resampling.BICUBIC)
    [text], actions = repair(scan(image))
    # What is left of a leaning rule can come out as a stray mark
    assert re.findall(r"[a-z0-9.]+", text.lower()) == ["sample", "fee", "schedule", *(cell.lower() for row in ROWS for cell in row)]
    assert not said(actions, "may be words or numbers")


@needs_tesseract
def test_a_cell_that_stays_unread_is_mentioned():
    image = ruled_table([*ROWS[:4], ("Sign", "35.00", "")])
    ImageDraw.Draw(image).ellipse((1070, 730, 1110, 764), fill=0)
    [text], actions = repair(scan(image))
    assert text.endswith("Sign 35.00")
    assert said(actions, "Page(s) 1 have marks beside the text that may be words or numbers")


def test_the_tool_says_when_a_title_is_only_the_file_name_and_when_nothing_changed(admin_client):
    def fix(raw: bytes, **data):
        res = admin_client.post("/api/pdf/remediate", files={"file": ("scan-0042.pdf", raw, "application/pdf")}, data=data)
        assert res.status_code == 200, res.text
        return res.json()

    with pymupdf.open() as doc:
        doc.new_page().insert_text((60, 80), "A made-up agreement about a fence.")
        raw = doc.tobytes()
    named = fix(raw)
    assert named["changed"] and said(named["actions_taken"], 'to "scan-0042", the name of the file. If that does not say')
    typed = fix(raw, title="Fence agreement")
    assert 'Set document /Title to "Fence agreement"' in typed["actions_taken"]
    assert not said(typed["actions_taken"], "the name of the file")
    assert fix(base64.b64decode(typed["pdf_base64"]))["changed"] is False


@pytest.mark.parametrize("stamp", ["", "Received by the clerk, stamp 0042"])
def test_a_web_version_of_a_scan_must_have_its_words_even_when_it_is_stamped(stamp):
    """"An image was not converted" would let a reviewer call the whole page decoration."""
    with pymupdf.open() as doc:
        add_scan(doc, sheet((150, 200, NOTICE))).insert_text((300, 40), stamp)
        raw = doc.tobytes()
    assert remediate.source_gaps(raw) == [
        {"id": "page-1", "message": "Page 1 is a picture. Check that all of its text and images are in the web version."}
    ]
