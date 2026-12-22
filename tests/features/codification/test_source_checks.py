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

"""Source checks."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

from tests.support.paths import REPO

REPO_ROOT = REPO

CODIF_ROUTES_PY = REPO_ROOT / "api" / "app" / "codification" / "routes.py"

def _func_source(path: Path, func_name: str) -> str:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            seg = ast.get_source_segment(src, node)
            if seg is not None:
                return seg
    raise AssertionError(f"Function {func_name} not found in {path}")

BULK_WORKERS_PY = REPO_ROOT / "api" / "app" / "codification" / "bulk_workers.py"

ROOT = REPO

def _func_block(src: str, def_prefix: str, length: int = 1800) -> str:
    idx = src.index(def_prefix)
    return src[idx : idx + length]

REPO_ROOT_2 = REPO

APP_ROOT = REPO_ROOT_2 / "api" / "app"

def _parse_file(rel_path: str) -> tuple[str, ast.Module]:
    path = APP_ROOT / rel_path
    src = path.read_text(encoding="utf-8")
    return src, ast.parse(src, filename=str(path))

def _find_func(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function {name!r} not found")

REPO_ROOT_3 = REPO

def _func_node(rel_path: str, func_name: str) -> ast.AST:
    src = (REPO_ROOT_3 / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return node
    raise AssertionError(f"{func_name} not found in {rel_path}")

def _func_source_2(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT_3 / rel_path).read_text(encoding="utf-8")
    node = _func_node(rel_path, func_name)
    return ast.get_source_segment(src, node) or ""


class SourceChecksTests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        if "include /etc/nginx/nginx_rate_limits.conf;" in text:
            text = text.replace(
                "include /etc/nginx/nginx_rate_limits.conf;",
                (REPO_ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8"),
            )
        return text

    def test_codification_section_image_verifies_chapter_is_published(self):
        """serve_section_image must join code_chapters and verify c.is_published."""
        src = self._read("api/app/codification/routes.py")
        tree = ast.parse(src)
        fn = next(
            n for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "serve_section_image"
        )
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("JOIN code_chapters", fn_src)
        self.assertIn("c.is_published", fn_src)

    def test_codification_bulk_import_caps_batches_and_sanitizes_errors(self):
        """Codification bulk import must enforce batch caps and sanitize URL fetch errors."""
        src = self._read("api/app/codification/bulk_import.py")
        self.assertIn("MAX_IMPORT_FILES", src)
        self.assertIn("MAX_IMPORT_URLS", src)
        self.assertIn("Failed to fetch or parse PDF", src)

    def test_codification_bulk_workers_enforces_demo_mode_on_external_fetches(self):
        """External PDF fetching in codification bulk workers must enforce require_not_demo_mode."""
        src = self._read("api/app/codification/bulk_workers.py")
        self.assertGreaterEqual(src.count("require_not_demo_mode("), 2)


class SourceChecks2Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def _func_src(self, rel_path: str, func_name: str) -> str:
        src = self._read(rel_path)
        tree = ast.parse(src)
        fn = next(
            n for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == func_name
        )
        return ast.get_source_segment(src, fn) or ""

    def test_pdf_remediate_and_codification_workers_do_not_leak_raw_exceptions(self):
        """PDF audit and codification bulk workers must log internally and return generic error messages."""
        pdf_src = self._func_src("api/app/pdf_remediate.py", "audit_stored_pdfs")
        self.assertIn("_MAX_AUDIT_TOTAL_BYTES", pdf_src)
        self.assertIn("limit: int = Query(50, ge=1, le=50)", pdf_src)
        self.assertIn("offset: int = Query(0, ge=0)", pdf_src)
        self.assertIn('"truncated": truncated', pdf_src)
        self.assertNotIn("str(exc)", pdf_src)

        linked_src = self._func_src("api/app/codification/bulk_workers.py", "_run_bulk_linked_worker")
        self.assertIn("Failed to fetch or parse PDF", linked_src)

        bulk_src = self._func_src("api/app/codification/bulk_workers.py", "_bulk_section_action_worker")
        self.assertIn("Conflict moving section {snum} to target chapter", bulk_src)
        self.assertIn("Failed to re-extract PDF", bulk_src)
        self.assertNotIn("Conflict moving {snum}: {exc}", bulk_src)


class SourceChecks3Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def test_codification_demo_guard_and_webhook_error_sanitization(self):
        """import_code_pdfs must enforce demo mode and sanitize PDF upload warnings; webhooks must sanitize errors."""
        bulk_src = self._read("api/app/codification/bulk_import.py")
        self.assertIn('require_not_demo_mode("Bulk PDF code import")', bulk_src)
        self.assertNotIn("PDF upload failed ({exc})", bulk_src)

        wh_src = self._read("api/app/webhooks.py")
        self.assertNotIn("err_msg = str(exc)[:300]", wh_src)
        self.assertIn("Delivery failed (network or connection error)", wh_src)

    def test_codification_storage_reads_url_validation_bounds_and_demo_guards(self):
        """Codification routes and bulk workers must bound reads, validate source_pdf_url, and enforce demo guards."""
        routes_src = self._read("api/app/codification/routes.py")
        self.assertIn("def _read_storage_limited(", routes_src)
        self.assertIn("def _validate_optional_source_pdf_url(", routes_src)
        self.assertIn("_MAX_CODIF_IMAGE_BYTES = 10 * 1024 * 1024", routes_src)
        self.assertNotIn("raw = obj.read()", routes_src)
        self.assertNotIn("data = obj.read()", routes_src)

        imp_src = self._read("api/app/codification/bulk_import.py")
        self.assertIn("obj.read(MAX_CODE_PDF_BYTES + 1)", imp_src)
        self.assertNotIn("data = obj.read()", imp_src)
        self.assertIn('require_not_demo_mode("Importing code tree")', imp_src)
        self.assertIn("chapters: list[dict] = Field(..., max_length=200)", imp_src)

        wrk_src = self._read("api/app/codification/bulk_workers.py")
        self.assertIn("obj.read(MAX_CODE_PDF_BYTES + 1)", wrk_src)
        self.assertNotIn("data = obj.read()", wrk_src)
        self.assertIn("section_ids: list[int] = Field(..., max_length=500)", wrk_src)
        self.assertIn('require_not_demo_mode("Bulk code section modification")', wrk_src)


class SourceChecks4Tests(unittest.TestCase):
    def test_codification_pdf_image_flowable_enforces_pixel_bounds(self):
        fn = _func_source(CODIF_ROUTES_PY, "_build_pdf_image_html")
        self.assertIn("PILImage.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS", fn)
        self.assertIn("w > MAX_IMAGE_DIMENSION", fn)
        self.assertIn("(w * h) > MAX_IMAGE_PIXELS", fn)

    def test_bulk_reextract_caps_pdf_sections(self):
        src = BULK_WORKERS_PY.read_text(encoding="utf-8")
        self.assertIn("MAX_BULK_REEXTRACT_SECTIONS = 50", src)

        worker_fn = _func_source(BULK_WORKERS_PY, "_bulk_section_action_worker")
        self.assertIn("MAX_BULK_REEXTRACT_SECTIONS", worker_fn)
        self.assertIn("raise ValueError(", worker_fn)

        cap_idx = worker_fn.index("MAX_BULK_REEXTRACT_SECTIONS")
        loop_idx = worker_fn.index("for row in rows:")
        self.assertLess(cap_idx, loop_idx)

        route_fn = _func_source(BULK_WORKERS_PY, "bulk_section_action")
        self.assertIn("except ValueError as exc:", route_fn)
        self.assertIn("status_code=400", route_fn)

    def test_bulk_import_validates_source_pdf_url(self) -> None:
        bulk = (ROOT / "api" / "app" / "codification" / "bulk_import.py").read_text(encoding="utf-8")
        self.assertIn("_validate_optional_source_pdf_url", bulk)
        upsert_block = _func_block(bulk, "def _upsert_section_tree(", 2000)
        self.assertIn('_validate_optional_source_pdf_url(str(sec.get("source_pdf_url") or ""))', upsert_block)

    def test_adopt_ordinance_to_code_checks_codification_module(self):
        src, tree = _parse_file("agendas/item_documents.py")
        fn = _find_func(tree, "adopt_ordinance_to_code")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn('is_module_enabled("codification")', fn_src)
        self.assertLess(fn_src.index('is_module_enabled("codification")'), fn_src.index("pool.connection()"))

    def test_upload_section_pdf_has_demo_guard(self):
        src, tree = _parse_file("codification/bulk_import.py")
        fn = _find_func(tree, "upload_section_pdf")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("require_not_demo_mode(", fn_src)

    def test_import_code_pdfs_enforces_cumulative_caps(self):
        src, tree = _parse_file("codification/bulk_import.py")
        fn = _find_func(tree, "import_code_pdfs")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("total_pdf_bytes", fn_src)
        self.assertIn("len(pdf_entries) >= MAX_IMPORT_FILES", fn_src)
        self.assertIn("total_pdf_bytes + len(", fn_src)
        self.assertIn("> MAX_ZIP_UNCOMPRESSED_BYTES", fn_src)

    def test_codification_section_pdf_uses_get_object_or_404(self):
        src, tree = _parse_file("codification/routes.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "get_section_pdf")) or ""
        self.assertIn("get_object_or_404(", fn_src)
        self.assertIn("read_object_limited(", fn_src)
        self.assertNotIn(".get_object(", fn_src)

    def test_codification_updates_catch_unique_violation_and_all_mutations_audit(self):
        for fn in ("update_chapter", "update_section"):
            src = _func_source_2("api/app/codification/routes.py", fn)
            self.assertIn("except UniqueViolation:", src, f"{fn} must catch UniqueViolation")
            self.assertIn("status_code=409", src, f"{fn} must return HTTP 409 on duplicate key")

        for fn in (
            "create_chapter",
            "update_chapter",
            "delete_chapter",
            "create_section",
            "update_section",
            "delete_section",
            "upload_section_image",
        ):
            src = _func_source_2("api/app/codification/routes.py", fn)
            self.assertIn("record_audit(", src, f"{fn} must record an audit entry")
