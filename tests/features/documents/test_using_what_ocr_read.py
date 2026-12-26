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

"""What a repair, a web version and an upload do with the words of a stamped scan.

The reading itself is made up here, so these tests need no tesseract.
"""

import pymupdf
import pytest
from fastapi import HTTPException
from PIL import Image

from app.db import pool
from app.pdf.extraction import Extraction
from app.pdf.ua import render_pdf_ua
from app.pdf_accessibility import companions, remediate
from tests.support.scans import page_of, tagged, word

GRAY = Image.new("L", (10, 10), 200)
SCAN = "The footbridge near the mill"


def pretend(monkeypatch, pages: list[str], **more) -> list[bytes]:
    """OCR finds this in every file. Gives the files that it was asked to read."""
    read = Extraction()
    read.pages_text = pages
    for name, value in more.items():
        assert hasattr(read, name)
        setattr(read, name, value)
    asked = []
    monkeypatch.setattr(remediate, "extract_pdf_document", lambda raw, **options: (asked.append(raw), read.result())[1])
    return asked


def texts(raw: bytes) -> list[str]:
    with pymupdf.open(stream=raw, filetype="pdf") as doc:
        return [" ".join(page.get_text().split()) for page in doc]


def said(actions: list[str], words: str) -> bool:
    return any(words in action for action in actions)


# Repairs


def test_a_tagged_file_gains_the_words_of_a_scan_but_not_the_labels_of_a_drawing(monkeypatch):
    raw = tagged(GRAY, "Figure 1. The site plan of the mill", "Received by the sample clerk")
    pretend(
        monkeypatch, ["SHEET", "footbridge"], used_ocr=True, ocr_pages=[1, 2], stamped={1, 2}, scan_pages=[2], added_to_pages=[1, 2],
        ocr_words={0: [word("SHEET", 60, 300, 160, 320)], 1: [word("footbridge", 60, 300, 160, 320)]},
    )
    out, _, _, actions = remediate.remediate_pdf_bytes(raw, title="Sample paper")
    first, second = texts(out)
    assert "SHEET" not in first and "footbridge" in second
    assert said(actions, "The picture on page(s) 1 has a few words that were not added")
    assert said(actions, "Added searchable OCR text layer to page(s) 2.")


def test_an_untagged_file_gains_the_labels_too(monkeypatch):
    pretend(
        monkeypatch, ["SHEET"], used_ocr=True, ocr_pages=[1], stamped={1}, added_to_pages=[1],
        ocr_words={0: [word("SHEET", 60, 300, 160, 320)]},
    )
    out, _, _, actions = remediate.remediate_pdf_bytes(page_of("Figure 1. The site plan of the mill", 1.0), title="Sample paper")
    assert "SHEET" in texts(out)[0] and not said(actions, "were not added")


@pytest.mark.parametrize(("raw", "run_ocr", "is_read"), [
    (page_of("", 1.0), True, True), (page_of("", 1.0), False, False),
    (page_of("Received by the sample clerk", 1.0), True, True), (page_of("Received by the sample clerk", 1.0), False, False),
    (render_pdf_ua("Notice", "<h1>Notice</h1><p>Enough words to count as text on this page.</p>"), True, False),
], ids=["scan", "scan, no OCR wanted", "stamped scan", "stamped scan, no OCR wanted", "typed page"])
def test_a_repair_reads_only_files_with_scans_and_only_when_asked(monkeypatch, raw, run_ocr, is_read):
    asked = pretend(monkeypatch, [""])
    remediate.remediate_pdf_bytes(raw, title="Sample paper", run_ocr=run_ocr)
    assert bool(asked) == is_read


# Web versions


def test_a_web_version_keeps_the_headings_and_adds_the_words_of_the_scan_at_the_end(monkeypatch):
    pretend(
        monkeypatch, ["Typed one", f"Stamp\n{SCAN}"], used_ocr=True, ocr_pages=[2], stamped={2}, scan_pages=[2], added_to_pages=[2],
    )
    made = remediate.pdf_to_accessible_html(tagged(GRAY, "The first heading", "The second heading"))
    assert made["from_tags"] and "The first heading" in made["html"]
    assert SCAN in made["html"] and "Typed one" not in made["html"]


def test_a_web_version_of_a_real_scan_is_made_from_what_ocr_read(monkeypatch):
    """The tags of a file hold nothing of a page that had no text at all."""
    pretend(monkeypatch, ["Typed one", SCAN], used_ocr=True, ocr_pages=[1, 2], stamped={1}, scan_pages=[1], added_to_pages=[1])
    made = remediate.pdf_to_accessible_html(tagged(GRAY, "The first heading", "The second heading"))
    assert not made["from_tags"] and SCAN in made["html"] and "Typed one" in made["html"]


# Uploads


@pytest.fixture
def strict(admin_client):
    assert admin_client.put("/api/pdf/settings", json={"publish_policy": "strict", "remediation_sla_days": 5}).status_code == 200


def upload(raw: bytes) -> dict:
    with pool.connection() as conn:
        user = {"role": "clerk", "username": "clerk", "permissions": ["records.manage"]}
        return companions.enforce_pdf_upload_policy(conn, user, "record", 0, raw, filename="a.pdf")


def test_strict_refuses_a_stamped_scan_and_names_its_pages(strict, monkeypatch):
    monkeypatch.setattr(companions, "scans_with_unread_words", lambda raw: [2])
    with pytest.raises(HTTPException) as refused:
        upload(tagged(GRAY, "Received by the sample clerk", "Received by the sample clerk"))
    assert refused.value.status_code == 422
    assert "cannot read the words in the picture" in refused.value.detail and "See page 2." in refused.value.detail


def test_strict_accepts_a_photo_with_a_caption(strict, monkeypatch):
    monkeypatch.setattr(companions, "scans_with_unread_words", lambda raw: [])
    assert upload(tagged(GRAY, "Figure 3. The corner of Alder Street"))["compliant"]


def test_a_file_that_is_refused_anyway_is_not_read(strict, monkeypatch):
    """Nobody should wait for OCR to be told what the other checks found already."""
    monkeypatch.setattr(companions, "scans_with_unread_words", lambda raw: pytest.fail("OCR was started"))
    with pytest.raises(HTTPException) as refused:
        upload(page_of("Received by the sample clerk", 1.0))
    assert "the words in the picture" not in refused.value.detail
