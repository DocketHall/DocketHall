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

"""Scanned pdfs."""

from __future__ import annotations

import io
import os
import shutil
import types
import unittest
from unittest.mock import patch

import pymupdf
import pytest
from app.pdf_accessibility import remediate as pdf_remediate
from app.modules.codification.parser import clean_pdf_pages, extract_pdf_document, parse_code_pdf
from app.pdf import ocr
from app.tenancy import tenant_context
from PIL import Image, ImageDraw, ImageFont


def scanned_pdf(*pages: str) -> bytes:
    font = ImageFont.load_default(size=30)
    images = []
    for text in pages:
        img = Image.new("RGB", (1100, 600), "white")
        ImageDraw.Draw(img).text((50, 80), text, fill="black", font=font)
        images.append(img)
    buf = io.BytesIO()
    images[0].save(buf, format="PDF", save_all=True, append_images=images[1:], resolution=130)
    return buf.getvalue()

def text_pdf(*paragraphs: str) -> bytes:
    doc = pymupdf.open()
    page, y = doc.new_page(), 60
    for text in paragraphs:
        page.insert_textbox(pymupdf.Rect(50, y, 560, y + 40), text, fontsize=10)
        y += 44
    return doc.tobytes()

def flatten(nodes):
    for node in nodes:
        yield node
        yield from flatten(node["children"])


@pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract binary not installed")
def test_every_scanned_page_is_read():
    out = extract_pdf_document(scanned_pdf(*[f"Residents must obtain permit number {n}00" for n in range(1, 6)]))
    assert out["ocr_pages"] == [1, 2, 3, 4, 5]
    assert all(f"{n}00" in txt for n, txt in enumerate(out["pages_text"], 1))
    assert out["unread_pages"] == [] and out["warnings"] == []


def test_ocr_workers_run_as_the_requesting_tenant(monkeypatch):
    monkeypatch.setattr(ocr, "_tesseract_available", lambda: True)
    seen = []

    def fake_ocr(_path, timeout=45, **_):
        from app.tenancy import get_current_tenant_slug

        seen.append(get_current_tenant_slug())
        return "Readable text"

    monkeypatch.setattr(ocr, "_ocr_single_image", fake_ocr)
    with tenant_context("oakridge", "tenant_oakridge"):
        extract_pdf_document(scanned_pdf("One", "Two"))
    assert seen == ["oakridge", "oakridge"]


def test_unread_pages_are_named(monkeypatch):
    monkeypatch.setattr(ocr, "_tesseract_available", lambda: True)
    pdf = scanned_pdf("One", "Two", "Three", "Four")
    monkeypatch.setattr(ocr, "MAX_OCR_PAGES", 2)
    monkeypatch.setattr(ocr, "_ocr_single_image", lambda path, timeout=45, **_: "" if "page_1" in path else "Words")
    out = extract_pdf_document(pdf)
    assert out["ocr_pages"] == [1]
    assert out["unread_pages"] == [2, 3, 4]
    assert any("Page 2 " in w for w in out["warnings"]) and any("Pages 3-4 " in w for w in out["warnings"])

    off = extract_pdf_document(pdf, enable_ocr=False)
    assert off["unread_pages"] == [1, 2, 3, 4] and "1-4" in off["warnings"][0]


def test_a_page_that_cannot_be_drawn_is_named_and_the_others_are_read(monkeypatch):
    real = ocr.run_job

    def run_job(worker, job, *args, **options):
        if job == "page_image" and options["page"] == 1:
            raise ocr.PdfJobError("Stopped")
        return real(worker, job, *args, **options)

    monkeypatch.setattr(ocr, "_tesseract_available", lambda: True)
    monkeypatch.setattr(ocr, "run_job", run_job)
    monkeypatch.setattr(ocr, "_ocr_single_image", lambda path, timeout=45, **_: "Words")
    out = extract_pdf_document(scanned_pdf("One", "Two", "Three"))
    assert (out["ocr_pages"], out["unread_pages"]) == ([1, 3], [2])
    assert out["warnings"] == ["Page 2 could not be read: too complex or damaged to draw for OCR."]


def test_words_ocr_is_not_sure_of_are_named(monkeypatch):
    def fake_ocr(path, words_out, **_):
        box = {"x0": 0, "y0": 0, "x1": 10, "y1": 10}
        words_out += [{"text": "Fee", "conf": 96.0, **box}, {"text": "s100", "conf": 41.0 if "page_1" in path else 95.0, **box}]
        return "Fee s100"

    monkeypatch.setattr(ocr, "_tesseract_available", lambda: True)
    monkeypatch.setattr(ocr, "_ocr_single_image", fake_ocr)
    out = extract_pdf_document(scanned_pdf("One", "Two"))
    assert out["low_confidence_pages"] == [2] and out["unsure_words"] == {2: ["s100"]} and out["ocr_words"] == {}
    [warning] = out["warnings"]
    assert "page(s) 2." in warning and "s100" in warning


def test_busy_ocr_service_is_reported_and_slot_is_returned(monkeypatch):
    monkeypatch.setattr(ocr, "_tesseract_available", lambda: True)
    pdf = scanned_pdf("One", "Two")
    monkeypatch.setattr(ocr, "OCR_SLOT_WAIT_SECONDS", 0.0)
    monkeypatch.setattr(ocr, "_ocr_single_image", lambda path, timeout=45, **_: "Words")
    assert pdf_remediate._TENANT_OCR_LIMITER.acquire("default")
    try:
        out = extract_pdf_document(pdf)
    finally:
        pdf_remediate._TENANT_OCR_LIMITER.release("default")
    assert out["unread_pages"] == [1, 2]
    assert "busy" in out["warnings"][0]
    assert extract_pdf_document(pdf)["used_ocr"] is True


def test_blank_pages_are_not_reported_as_unread():
    doc = pymupdf.open(stream=text_pdf("This page explains when residents may water their lawns."), filetype="pdf")
    doc.new_page()
    assert extract_pdf_document(doc.tobytes())["unread_pages"] == []


def test_code_book_keeps_text_outside_numbered_sections():
    parsed = parse_code_pdf(
        text_pdf(
            "City of Exampleville official code, adopted by the council.",
            "CHAPTER 1 - GENERAL PROVISIONS",
            "The council adopts this chapter to protect the public.",
            "Sec. 1-1. Short title.",
            "This is the city code.",
            "ARTICLE II. - DEFINITIONS",
            "Words in this article have their ordinary meaning.",
            "Sec. 1-2. Nuisance.",
            "A nuisance is anything that offends the public.",
            "ARTICLE III. - PENALTIES",
            "Every violation is a misdemeanor.",
            "ARTICLE IV. - RESERVED",
            "CHAPTER 2 - ADMINISTRATION",
            "The clerk keeps all of the records.",
        ),
        "Book.pdf",
    )
    assert parsed["kind"] == "book"
    assert [ch["code_prefix"] for ch in parsed["chapters"]] == ["Ch. 1", "Ch. 2"]
    nodes = [n for ch in parsed["chapters"] for n in flatten(ch["sections"])]
    everything = "\n".join(n["body"] for n in nodes)
    for phrase in ("adopts this chapter", "ordinary meaning", "offends the public", "is a misdemeanor", "keeps all of the records"):
        assert phrase in everything
    assert next(n for n in nodes if "is a misdemeanor" in n["body"])["title"] == "Penalties"
    assert any("Exampleville" in w for w in parsed["warnings"])
    assert any("Reserved" in w for w in parsed["warnings"])


def test_dotted_leader_rows_inside_a_section_are_kept():
    parsed = parse_code_pdf(
        text_pdf(
            "CHAPTER 1 - FEES", "Sec. 1-1. Schedule.", "Dog license ........ 25",
            "CHAPTER 2 - OTHER", "Sec. 2-1. Rules.", "All fees are due in advance.",
        ),
        "Book.pdf",
    )
    assert "Dog license" in parsed["chapters"][0]["sections"][0]["body"]


@pytest.mark.parametrize("words", ["noise after ten at night is not allowed anywhere", ""])
def test_unnumbered_pdfs_get_distinct_repeatable_numbers(words):
    first, second = text_pdf(words, "alpha"), text_pdf(words, "beta")
    numbers = [parse_code_pdf(p, "Rules.pdf", enable_ocr=False)["chapters"][0]["sections"][0]["section_number"] for p in (first, second, first)]
    assert "100" not in numbers
    assert numbers[0] == numbers[2] != numbers[1]


def test_cleaning_keeps_markdown_tables():
    table = "| Zone | Setback |\n| --- | --- |\n| R-1 | 30 ft |\n| R-2 | 20 ft |"
    body = f"The setbacks\nare listed here:\n\n{table}\n\nMeasure from the\nproperty line."
    cleaned = clean_pdf_pages([body])
    assert cleaned == f"The setbacks are listed here:\n\n{table}\n\nMeasure from the property line."
    assert clean_pdf_pages([cleaned]) == cleaned


class ScannedPdfsTests(unittest.TestCase):
    def test_compute_ocr_scale_bounds_oversized_and_rejects_degenerate_pages(self):
        # Standard US Letter (612 x 792 pt) -> 200 DPI scale (~2.7778)
        s_letter = ocr._compute_ocr_scale(612.0, 792.0)
        self.assertIsNotNone(s_letter)
        self.assertAlmostEqual(s_letter, 200.0 / 72.0, places=4)

        # Oversized page (e.g., 20,000 x 20,000 pt) -> bounded by 3500 px side & 12M px area
        s_huge = ocr._compute_ocr_scale(20_000.0, 20_000.0)
        self.assertIsNotNone(s_huge)
        self.assertLessEqual(20_000.0 * s_huge, ocr._MAX_OCR_PIXEL_SIDE + 1e-6)
        self.assertLessEqual((20_000.0 * s_huge) ** 2, ocr._MAX_OCR_PIXEL_AREA + 1.0)

        # Degenerate dimensions
        self.assertIsNone(ocr._compute_ocr_scale(0.0, 792.0))
        self.assertIsNone(ocr._compute_ocr_scale(-100.0, 792.0))
        self.assertIsNone(ocr._compute_ocr_scale(float("nan"), 792.0))

    def test_ocr_single_image_uses_minimal_allowlisted_env(self):
        captured_env = {}

        def _fake_run(*args, **kwargs):
            captured_env.update(kwargs.get("env") or {})
            return types.SimpleNamespace(returncode=0, stdout="extracted")

        with (
            patch.dict(os.environ, {"DATABASE_URL": "postgres://secret", "SESSION_SECRET": "topsecret", "LANG": "C.UTF-8"}, clear=False),
            patch.object(ocr.subprocess, "run", side_effect=_fake_run),
        ):
            out = ocr._ocr_single_image("/tmp/fake.png")

        self.assertEqual(out, "extracted")
        self.assertEqual(captured_env.get("OMP_THREAD_LIMIT"), "1")
        self.assertEqual(captured_env.get("LANG"), "C.UTF-8")
        self.assertNotIn("DATABASE_URL", captured_env)
        self.assertNotIn("SESSION_SECRET", captured_env)

    def test_extract_pdf_document_enforces_ocr_budget_and_cleans_up_pngs(self):
        pdf = scanned_pdf("One", "Two", "Three")
        drawn: list[str] = []
        clock = [0.0]

        def _fake_ocr(path, timeout=45, **_):
            with Image.open(path) as image:
                self.assertEqual(image.mode, "L")
            drawn.append(path)
            clock[0] = 200.0
            return "page text"

        with (
            patch.object(ocr, "_tesseract_available", return_value=True),
            patch.object(ocr, "_ocr_single_image", side_effect=_fake_ocr) as ocr_mock,
            patch.object(ocr, "MAX_OCR_SECONDS", 10.0),
            patch.object(ocr.time, "monotonic", side_effect=lambda: clock[0]),
        ):
            res = ocr.extract_pdf_document(pdf, enable_ocr=True)

        self.assertGreaterEqual(ocr_mock.call_count, 1)
        self.assertLess(ocr_mock.call_count, 3)
        self.assertTrue(any("time budget exceeded" in w for w in res["warnings"]))
        # The pictures of the pages, and the copy of the PDF beside them, are gone
        self.assertGreaterEqual(len(drawn), 1)
        self.assertTrue(all(not os.path.exists(os.path.dirname(p)) for p in drawn))
