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
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

import pymupdf
import pytest
import app.agendas  # noqa: F401, I001 - first, because app.pdf.remediate and app.agendas import each other
from app.pdf import remediate as pdf_remediate
from app.codification_parser import clean_pdf_pages, extract_pdf_document, ocr_and_clean, parse_code_pdf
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
    monkeypatch.setattr(ocr_and_clean, "_tesseract_available", lambda: True)
    seen = []

    def fake_ocr(_path, timeout=45):
        from app.tenancy import get_current_tenant_slug

        seen.append(get_current_tenant_slug())
        return "Readable text"

    monkeypatch.setattr(ocr_and_clean, "_ocr_single_image", fake_ocr)
    with tenant_context("oakridge", "tenant_oakridge"):
        extract_pdf_document(scanned_pdf("One", "Two"))
    assert seen == ["oakridge", "oakridge"]


def test_unread_pages_are_named(monkeypatch):
    monkeypatch.setattr(ocr_and_clean, "_tesseract_available", lambda: True)
    pdf = scanned_pdf("One", "Two", "Three", "Four")
    monkeypatch.setattr(ocr_and_clean, "MAX_OCR_PAGES", 2)
    monkeypatch.setattr(ocr_and_clean, "_ocr_single_image", lambda path, timeout=45: "" if "page_1" in path else "Words")
    out = extract_pdf_document(pdf)
    assert out["ocr_pages"] == [1]
    assert out["unread_pages"] == [2, 3, 4]
    assert any("Page 2 " in w for w in out["warnings"]) and any("Pages 3-4 " in w for w in out["warnings"])

    off = extract_pdf_document(pdf, enable_ocr=False)
    assert off["unread_pages"] == [1, 2, 3, 4] and "1-4" in off["warnings"][0]


def test_busy_ocr_service_is_reported_and_slot_is_returned(monkeypatch):
    monkeypatch.setattr(ocr_and_clean, "_tesseract_available", lambda: True)
    pdf = scanned_pdf("One", "Two")
    monkeypatch.setattr(ocr_and_clean, "OCR_SLOT_WAIT_SECONDS", 0.0)
    monkeypatch.setattr(ocr_and_clean, "_ocr_single_image", lambda path, timeout=45: "Words")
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
        s_letter = ocr_and_clean._compute_ocr_scale(612.0, 792.0)
        self.assertIsNotNone(s_letter)
        self.assertAlmostEqual(s_letter, 200.0 / 72.0, places=4)

        # Oversized page (e.g., 20,000 x 20,000 pt) -> bounded by 3500 px side & 12M px area
        s_huge = ocr_and_clean._compute_ocr_scale(20_000.0, 20_000.0)
        self.assertIsNotNone(s_huge)
        self.assertLessEqual(20_000.0 * s_huge, ocr_and_clean._MAX_OCR_PIXEL_SIDE + 1e-6)
        self.assertLessEqual((20_000.0 * s_huge) ** 2, ocr_and_clean._MAX_OCR_PIXEL_AREA + 1.0)

        # Degenerate dimensions
        self.assertIsNone(ocr_and_clean._compute_ocr_scale(0.0, 792.0))
        self.assertIsNone(ocr_and_clean._compute_ocr_scale(-100.0, 792.0))
        self.assertIsNone(ocr_and_clean._compute_ocr_scale(float("nan"), 792.0))

    def test_ocr_single_image_uses_minimal_allowlisted_env(self):
        captured_env = {}

        def _fake_run(*args, **kwargs):
            captured_env.update(kwargs.get("env") or {})
            return types.SimpleNamespace(returncode=0, stdout="extracted")

        with (
            patch.dict(os.environ, {"DATABASE_URL": "postgres://secret", "SESSION_SECRET": "topsecret", "LANG": "C.UTF-8"}, clear=False),
            patch.object(ocr_and_clean.subprocess, "run", side_effect=_fake_run),
        ):
            out = ocr_and_clean._ocr_single_image("/tmp/fake.png")

        self.assertEqual(out, "extracted")
        self.assertEqual(captured_env.get("OMP_THREAD_LIMIT"), "1")
        self.assertEqual(captured_env.get("LANG"), "C.UTF-8")
        self.assertNotIn("DATABASE_URL", captured_env)
        self.assertNotIn("SESSION_SECRET", captured_env)

    def test_extract_pdf_document_enforces_ocr_budget_and_cleans_up_pngs(self):
        fake_page = MagicMock()
        fake_page.get_text.side_effect = lambda mode="text": "" if mode == "text" else {"blocks": []}
        fake_page.rect = types.SimpleNamespace(width=612.0, height=792.0)

        created_paths: list[str] = []

        def _fake_save(p):
            with open(p, "wb") as fh:
                fh.write(b"PNG")
            created_paths.append(p)

        fake_page.get_pixmap.return_value = types.SimpleNamespace(save=_fake_save)

        fake_doc = MagicMock()
        fake_doc.__len__.return_value = 3
        fake_doc.__iter__.return_value = iter([fake_page, fake_page, fake_page])
        fake_doc.__getitem__.side_effect = lambda _i: fake_page
        fake_doc.get_toc.return_value = []

        fake_fitz = types.SimpleNamespace(
            open=lambda **_kw: fake_doc,
            Matrix=lambda sx, sy: (sx, sy),
            csGRAY="GRAY",
        )

        clock = [0.0]

        def _fake_ocr(_path, timeout=45):
            clock[0] = 200.0
            return "page text"

        with (
            patch.dict(sys.modules, {"pymupdf": fake_fitz}),
            patch.object(ocr_and_clean, "_tesseract_available", return_value=True),
            patch.object(ocr_and_clean, "_ocr_single_image", side_effect=_fake_ocr) as ocr_mock,
            patch.object(ocr_and_clean, "MAX_OCR_SECONDS", 10.0),
            patch.object(ocr_and_clean.time, "monotonic", side_effect=lambda: clock[0]),
        ):
            res = ocr_and_clean.extract_pdf_document(b"%PDF-1.4", enable_ocr=True)

        self.assertGreaterEqual(ocr_mock.call_count, 1)
        self.assertLess(ocr_mock.call_count, 3)
        self.assertTrue(any("time budget exceeded" in w for w in res["warnings"]))
        # Rendered PNGs were deleted after each worker task completed
        self.assertGreaterEqual(len(created_paths), 1)
        self.assertTrue(all(not os.path.exists(p) for p in created_paths))
