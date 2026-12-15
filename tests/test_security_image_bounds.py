# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.

"""Regression tests for image pixel/dimension bounds and animation hardening."""

from __future__ import annotations

import ast
from pathlib import Path
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
BLOG_UTILS_PY = REPO_ROOT / "api" / "app" / "blog_utils.py"
PREFERENCES_PY = REPO_ROOT / "api" / "app" / "agendas" / "preferences.py"
CODIF_ROUTES_PY = REPO_ROOT / "api" / "app" / "codification" / "routes.py"
DOC_RENDERERS_PY = REPO_ROOT / "api" / "app" / "agenda_pdf" / "doc_renderers.py"
OCR_AND_CLEAN_PY = REPO_ROOT / "api" / "app" / "codification_parser" / "ocr_and_clean.py"
OBSERVABILITY_PY = REPO_ROOT / "api" / "app" / "observability.py"
REGISTRY_PY = REPO_ROOT / "api" / "app" / "registry.py"


def _func_source(path: Path, func_name: str) -> str:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            seg = ast.get_source_segment(src, node)
            if seg is not None:
                return seg
    raise AssertionError(f"Function {func_name} not found in {path}")


class TestSecurityImageBounds(unittest.TestCase):
    def test_strip_image_metadata_enforces_pixel_bounds_and_strict_importerror(self):
        src = BLOG_UTILS_PY.read_text(encoding="utf-8")
        self.assertIn("MAX_IMAGE_PIXELS = 25_000_000", src)
        self.assertIn("MAX_IMAGE_DIMENSION = 10_000", src)

        fn = _func_source(BLOG_UTILS_PY, "strip_image_metadata")
        self.assertIn('raise ValueError("Image sanitization library unavailable")', fn)
        self.assertIn("Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS", fn)
        self.assertIn("MAX_IMAGE_DIMENSION", fn)
        self.assertIn("(w * h) > MAX_IMAGE_PIXELS", fn)

        # Bounds check must occur before ImageOps.exif_transpose decodes pixels
        bounds_idx = fn.index("(w * h) > MAX_IMAGE_PIXELS")
        transpose_idx = fn.index("ImageOps.exif_transpose(img)")
        self.assertLess(bounds_idx, transpose_idx)

    def test_preferences_logo_and_hero_enforce_image_bounds_and_animation_checks(self):
        src = PREFERENCES_PY.read_text(encoding="utf-8")
        self.assertIn("PILImage.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS", src)

        for fn_name in ("upload_preferences_logo", "upload_preferences_hero"):
            fn = _func_source(PREFERENCES_PY, fn_name)
            self.assertIn("w > MAX_IMAGE_DIMENSION", fn)
            self.assertIn("(w * h) > MAX_IMAGE_PIXELS", fn)
            self.assertIn('getattr(im, "is_animated", False)', fn)
            self.assertIn("Animated images are not permitted", fn)
            # Bounds check must precede im.verify()
            self.assertLess(fn.index("(w * h) > MAX_IMAGE_PIXELS"), fn.index("im.verify()"))

    def test_codification_pdf_image_flowable_enforces_pixel_bounds(self):
        fn = _func_source(CODIF_ROUTES_PY, "_build_pdf_image_flowable")
        self.assertIn("PILImage.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS", fn)
        self.assertIn("w > MAX_IMAGE_DIMENSION", fn)
        self.assertIn("(w * h) > MAX_IMAGE_PIXELS", fn)

    def test_audited_renderers_ocr_observability_and_registry_invariants(self):
        doc_src = DOC_RENDERERS_PY.read_text(encoding="utf-8")
        self.assertIn("PILImage.MAX_IMAGE_PIXELS = 25_000_000", doc_src)
        self.assertIn("_restricted_weasyprint_url_fetcher", doc_src)
        self.assertIn("_validate_zip_archive_budget", doc_src)

        ocr_src = OCR_AND_CLEAN_PY.read_text(encoding="utf-8")
        self.assertIn('MAX_OCR_PAGES = int(os.environ.get("MAX_OCR_PAGES", "60"))', ocr_src)
        self.assertIn('MAX_OCR_SECONDS = float(os.environ.get("MAX_OCR_SECONDS", "120"))', ocr_src)
        self.assertIn("_build_tesseract_env", ocr_src)

        obs_src = OBSERVABILITY_PY.read_text(encoding="utf-8")
        self.assertIn("ssrf_safe_urlopen", obs_src)
        self.assertIn("max_redirects=0", obs_src)

        reg_src = REGISTRY_PY.read_text(encoding="utf-8")
        self.assertIn("require_admin", reg_src)
        self.assertIn("require_not_demo_mode", reg_src)
        self.assertIn("record_audit", reg_src)


if __name__ == "__main__":
    unittest.main()
