"""Regression tests for Round 96 PDF OCR rasterization, budget, env, and page-limit hardening."""
from __future__ import annotations

import builtins
import os
import pathlib
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.app.codification_parser import ocr_and_clean  # noqa: E402


class SecurityRound96Tests(unittest.TestCase):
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

    def test_pypdf_fallback_enforces_1000_page_limit(self):
        fake_reader = types.SimpleNamespace(pages=[object()] * 1001)
        fake_pypdf = types.SimpleNamespace(PdfReader=lambda _bio: fake_reader)
        real_import = builtins.__import__

        def _no_fitz_import(name, *args, **kwargs):
            if name == "pymupdf":
                raise ImportError("no pymupdf")
            return real_import(name, *args, **kwargs)

        with (
            patch.object(builtins, "__import__", side_effect=_no_fitz_import),
            patch.dict(sys.modules, {"pypdf": fake_pypdf}),
            self.assertRaises(ValueError) as ctx,
        ):
            ocr_and_clean.extract_pdf_document(b"%PDF-1.4", enable_ocr=False)
        self.assertIn("1000", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
