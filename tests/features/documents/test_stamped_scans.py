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

"""A scan with a typed stamp and a photo with a caption look the same in the file. OCR tells them apart."""

import random
import shutil
import subprocess

import pymupdf
import pytest
from fastapi import HTTPException
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from app.db import pool
from app.pdf import document_worker, ocr
from app.pdf.check import check_pdf_compliance, plain_problems
from app.pdf.ua import render_pdf_ua
from app.pdf_accessibility import companions, remediate
from tests.support.scans import STAMP, tagged

needs_tesseract = pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract is not installed")

LETTER = [
    "The sample board met to talk about the footbridge", "near the mill. It has been closed since last spring,",
    "because two of its beams were found to be rotten.", "New beams would arrive in March if ordered now,",
    "and the cost is within the repair budget.",
]


def words_on(image: Image.Image, places: list[tuple[int, int, str]], size: int = 40, fill: int = 0) -> Image.Image:
    draw = ImageDraw.Draw(image)
    for x, y, text in places:
        draw.text((x, y), text, fill=fill, font=ImageFont.load_default(size=size))
    return image


def paper(shade: int = 255) -> Image.Image:
    return Image.new("L", (1700, 2200), shade)


def letter() -> Image.Image:
    return words_on(paper(), [(150, 300 + n * 70, line) for n, line in enumerate(LETTER)])


def photo() -> Image.Image:
    chance = random.Random(4)
    image = Image.effect_noise((85, 110), 90).resize((1700, 2200), Image.Resampling.BICUBIC)
    draw = ImageDraw.Draw(image)
    for _ in range(50):
        x, y = chance.randint(0, 1500), chance.randint(0, 2000)
        draw.ellipse((x, y, x + chance.randint(20, 300), y + chance.randint(20, 300)), fill=chance.randint(20, 235))
    return image.filter(ImageFilter.GaussianBlur(3))


def street_photo() -> Image.Image:
    return words_on(photo(), [(200, 300, "STOP"), (900, 900, "Sample Hardware"), (300, 1500, "OPEN")], size=90, fill=255)


def street_map() -> Image.Image:
    image = paper(245)
    draw = ImageDraw.Draw(image)
    for n in range(12):
        draw.line((n * 150, 0, 1700 - n * 90, 2200), fill=140, width=12)
        draw.line((0, n * 190, 1700, 2200 - n * 170), fill=140, width=12)
    names = ("Alder St", "Birch Ave", "Cedar Lane", "Mill Road", "Sample Park", "Elm St")
    return words_on(image, [(100 + n % 4 * 400, 80 + n * 85, names[n % 6]) for n in range(24)], size=32)


def site_plan() -> Image.Image:
    """Drawn lines, measurements, a title block and a few notes in whole sentences."""
    image = paper()
    draw = ImageDraw.Draw(image)
    draw.rectangle((60, 60, 1640, 2140), outline=0, width=6)
    draw.rectangle((250, 250, 1300, 1450), outline=0, width=6)
    for n in range(60):
        draw.line((400, 400 + n * 12, 400 + n * 12, 400), fill=0, width=2)
    labels = [(150 + n % 4 * 380, 1180 + n * 25, f"{n + 5}'-{n}\"") for n in range(10)]
    block = ["SAMPLE DRAFTING CO", "SITE PLAN", "12 ALDER STREET", "SCALE 1:20", "SHEET A-1", "DRAWN BY XX"]
    notes = ["1. Verify all dimensions on site.", "2. Keep the drainage swale clear.", "3. Install silt fence before digging.",
             "4. Match the grade at the lot line.", "5. Protect the old oak tree roots."]
    words_on(image, labels + [(1050, 1700 + n * 60, line) for n, line in enumerate(block)], size=30)
    return words_on(image, [(90, 1700 + n * 45, line) for n, line in enumerate(notes)], size=26)


def cover() -> Image.Image:
    image = paper(60)
    ImageDraw.Draw(image).ellipse((600, 300, 1100, 800), fill=230)
    return words_on(image, [(200, 1000, "TOWN OF EXAMPLETON"), (200, 1160, "Annual Budget Report"), (200, 1320, "Fiscal Year 2026")], 80, 255)


@pytest.fixture
def policy(admin_client):
    def use(name):
        assert admin_client.put("/api/pdf/settings", json={"publish_policy": name, "remediation_sla_days": 5}).status_code == 200

    yield use
    use("strict")


def upload(raw: bytes, role: str = "clerk", **more) -> dict:
    with pool.connection() as conn:
        user = {"role": role, "username": role, "permissions": ["records.manage"]}
        return companions.enforce_pdf_upload_policy(conn, user, "record", 0, raw, filename="a.pdf", **more)


@needs_tesseract
@pytest.mark.parametrize("turn", [0, 90, 180])
def test_strict_refuses_a_stamped_scan_and_says_what_to_do(policy, turn):
    policy("strict")
    raw = tagged(letter().rotate(turn, expand=True))
    assert check_pdf_compliance(raw)["strict_compliant"]  # nothing else is wrong with it
    with pytest.raises(HTTPException) as refused:
        upload(raw)
    assert refused.value.status_code == 422
    assert "cannot read the words in the picture" in refused.value.detail and "See page 1." in refused.value.detail
    assert "publish the content as a web page" in refused.value.detail and "accessibility checks" in refused.value.detail
    assert upload(raw, role="admin", reason="Needed for tonight")["reason"] == "admin_override"


@needs_tesseract
def test_advisory_accepts_a_stamped_scan_with_a_warning(policy, monkeypatch):
    policy("advisory")
    monkeypatch.setattr(companions, "scans_with_unread_words", lambda _: pytest.fail("OCR is not needed here"))
    raw = tagged(letter())
    assert upload(raw)["compliant"]
    text = text_check(raw)
    assert text["status"] == "warn" and "cannot read its words until OCR adds them" in text["detail"]


@needs_tesseract
@pytest.mark.parametrize("picture", [photo, street_photo, street_map, site_plan, cover, paper])
def test_strict_accepts_a_picture_with_a_caption(policy, picture):
    policy("strict")
    raw = tagged(picture(), "Figure 3. The corner of Alder Street")
    assert check_pdf_compliance(raw)["barely_typed_pages"] == [1]
    assert upload(raw)["compliant"]


def text_check(raw: bytes) -> dict:
    return next(c for c in check_pdf_compliance(raw)["checks"] if c["id"] == "text")


@pytest.mark.parametrize("reading_the_file", [True, False], ids=["while reading the file", "during OCR"])
def test_a_stamped_scan_is_accepted_with_a_warning_when_time_runs_out(policy, monkeypatch, reading_the_file):
    policy("strict")
    raw = tagged(letter())
    monkeypatch.setattr(ocr, "_tesseract_available", lambda: True)
    asked = []
    if reading_the_file:
        monkeypatch.setattr(ocr, "_JUDGE_SECONDS", 0.01)
    else:
        real = subprocess.run

        def run(args, **options):
            if args[0] != "tesseract":
                return real(args, **options)
            asked.append(options["timeout"])
            raise subprocess.TimeoutExpired(args, options["timeout"])

        monkeypatch.setattr(ocr.subprocess, "run", run)
    assert upload(raw)["compliant"]
    assert bool(asked) != reading_the_file and all(seconds <= 21 for seconds in asked)
    assert text_check(raw)["status"] == "warn"


@needs_tesseract
def test_only_a_few_pages_of_a_long_stamped_scan_are_judged(monkeypatch):
    with pymupdf.open(stream=tagged(letter()), filetype="pdf") as doc:
        for _ in range(9):
            doc.fullcopy_page(0)
        raw = doc.tobytes()
    assert len(check_pdf_compliance(raw)["barely_typed_pages"]) == 10
    read = []
    real = ocr._PageOcr.read_page
    monkeypatch.setattr(ocr._PageOcr, "read_page", lambda self, page, reason: (read.append(page), real(self, page, reason))[1])
    assert ocr.scans_with_unread_words(raw) and 1 < len(read) <= 4


def test_leaving_out_the_typed_text_changes_only_the_drawing(tmp_path):
    """The words of the picture are read without the stamp, which stays in the file."""
    raw = tagged(paper())
    file = tmp_path / "scan.pdf"
    file.write_bytes(raw)
    typed, drawn = document_worker.page_image(b"", path=str(file), page=0, scale=1.0, lift_text=True)
    assert " ".join(word["text"] for word in typed) == f"{STAMP} Page 1 of 1"
    assert min(pymupdf.Pixmap(drawn).samples) == 255  # nothing but white paper
    assert file.read_bytes() == raw
    _, whole = document_worker.page_image(b"", path=str(file), page=0, scale=1.0)
    assert min(pymupdf.Pixmap(whole).samples) < 128


def test_a_stamped_scan_is_accepted_with_a_warning_when_ocr_is_busy(policy, monkeypatch):
    policy("strict")
    monkeypatch.setattr(ocr, "_tesseract_available", lambda: True)
    monkeypatch.setattr(ocr, "_JUDGE_SLOT_WAIT_SECONDS", 0)
    raw = tagged(letter())
    assert ocr._TENANT_OCR_LIMITER.acquire("default")
    try:
        assert upload(raw)["compliant"] and text_check(raw)["status"] == "warn"
    finally:
        ocr._TENANT_OCR_LIMITER.release("default")


def draft_check(raw: bytes) -> dict:
    with pool.connection() as conn:
        return companions.check_draft_pdf_upload(conn, raw, filename="a.pdf")


def test_a_stamped_scan_on_a_draft_agenda_needs_a_fix_before_strict_publishing(policy, monkeypatch):
    policy("strict")
    monkeypatch.setattr(companions, "scans_with_unread_words", lambda _: [1])
    raw = tagged(letter())
    assert check_pdf_compliance(raw)["strict_compliant"]  # only OCR can tell that something is wrong with it
    check = draft_check(raw)
    assert (check["reason"], check["compliant"]) == ("needs_fix_before_publish", False)


def test_advisory_accepts_a_stamped_scan_on_a_draft_agenda_without_ocr(policy, monkeypatch):
    policy("advisory")
    monkeypatch.setattr(companions, "scans_with_unread_words", lambda _: pytest.fail("OCR is not needed here"))
    check = draft_check(tagged(letter()))
    assert (check["reason"], check["compliant"]) == ("", True)


def test_ocr_does_not_hold_up_other_uploads_or_the_warnings_for_staff(policy, monkeypatch):
    policy("strict")
    monkeypatch.setattr(companions, "scans_with_unread_words", lambda _: pytest.fail("OCR was started"))
    assert upload(render_pdf_ua("Notice", "<h1>Notice</h1><p>Enough words to count as text on this page.</p>"))["compliant"]
    assert plain_problems(check_pdf_compliance(tagged(letter()))) == []


@needs_tesseract
def test_repairing_a_tagged_stamped_scan_says_that_the_words_are_outside_the_tags():
    out, _, after, actions = remediate.remediate_pdf_bytes(tagged(letter()), title="Sample paper")
    with pymupdf.open(stream=out, filetype="pdf") as doc:
        text = " ".join(doc[0].get_text().split())
    assert text.count("0042") == 1 and " ".join(LETTER) in text
    assert any("outside the document's tags, so a screen reader may skip it" in action for action in actions)
    assert not after["compliant"]


@needs_tesseract
def test_labels_in_a_drawing_do_not_break_the_tags_of_a_file():
    raw = tagged(site_plan())
    out, _, after, actions = remediate.remediate_pdf_bytes(raw, title="Sample paper")
    assert after["strict_compliant"]
    assert any("has a few words that were not added" in action for action in actions)
    assert not any("Added searchable" in action for action in actions)
    with pymupdf.open(stream=out, filetype="pdf") as doc:
        assert "SITE PLAN" not in doc[0].get_text()


@needs_tesseract
def test_a_web_version_of_a_tagged_file_keeps_its_headings_and_gains_the_words_of_a_scan():
    made = remediate.pdf_to_accessible_html(tagged(letter()))
    assert made["from_tags"] and "footbridge" in made["html"] and STAMP in made["html"]
    made = remediate.pdf_to_accessible_html(tagged(photo()))
    assert made["from_tags"] and "Page 1</h2>" not in made["html"]
