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

from tests.support.paths import REPO

ROOT = REPO

REPO_ROOT = REPO

DOC_RENDERERS_PY = REPO_ROOT / "api" / "app" / "agenda_pdf" / "doc_renderers.py"

OCR_AND_CLEAN_PY = REPO_ROOT / "api" / "app" / "codification_parser" / "ocr_and_clean.py"

OBSERVABILITY_PY = REPO_ROOT / "api" / "app" / "observability.py"

REGISTRY_PY = REPO_ROOT / "api" / "app" / "registry.py"

ROOT_2 = REPO

def _find_func(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function {name!r} not found")

REPO_ROOT_2 = REPO

def _function_source(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT_2 / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            seg = ast.get_source_segment(src, node)
            assert seg is not None
            return seg
    raise AssertionError(f"Function {func_name} not found in {rel_path}")

APP_ROOT = REPO_ROOT_2 / "api" / "app"

def _parse_file(rel_path: str) -> tuple[str, ast.Module]:
    path = APP_ROOT / rel_path
    src = path.read_text(encoding="utf-8")
    return src, ast.parse(src, filename=str(path))

REPO_ROOT_3 = REPO

def _func_source(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT_3 / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return ast.get_source_segment(src, node) or ""
    raise AssertionError(f"{func_name} not found in {rel_path}")


class SourceChecksTests(unittest.TestCase):
    def test_request_id_storage_key_pdf_ocr_and_webhook_hardening(self):
        main_src = (ROOT / "api" / "app" / "main.py").read_text(encoding="utf-8")
        self.assertIn("_SAFE_REQUEST_ID_RE = re.compile(", main_src)
        self.assertIn("req_id = _resolve_request_id(request.headers.get(\"x-request-id\"))", main_src)

        storage_src = (ROOT / "api" / "app" / "backup" / "storage_admin.py").read_text(encoding="utf-8")
        self.assertIn('or "\\\\" in clean', storage_src)
        self.assertIn('or "//" in clean', storage_src)
        self.assertIn("ord(c) < 32 or ord(c) == 127", storage_src)

        pdf_src = (ROOT / "api" / "app" / "pdf_remediate.py").read_text(encoding="utf-8")
        self.assertIn("_PDF_OCR_SEMAPHORE = threading.Semaphore(", pdf_src)
        self.assertGreaterEqual(pdf_src.count("_PDF_OCR_SEMAPHORE.acquire(blocking=False)"), 2)
        self.assertGreaterEqual(pdf_src.count("_PDF_OCR_SEMAPHORE.release()"), 2)

        util_src = (ROOT / "api" / "app" / "utilities.py").read_text(encoding="utf-8")
        self.assertIn("X-Webhook-Signature", util_src)
        self.assertIn("X-Webhook-Timestamp", util_src)
        self.assertIn("allow_static_webhook_secret", util_src)

    def test_pdf_remediate_uses_threadpool_and_safe_url_blocks_ctrl_chars(self):
        src = (ROOT / "api" / "app" / "pdf_remediate.py").read_text(encoding="utf-8")
        self.assertIn("await run_in_threadpool(", src)

        safe_url_src = (ROOT / "web" / "src" / "core" / "safeUrl.js").read_text(encoding="utf-8")
        self.assertIn("hasControlChars", safe_url_src)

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

    def test_html_packet_csv_rows_are_bounded(self):
        for path, func, bound in (
            ("packet_and_minutes.py", "_attachment_html", "_render_csv_body_html("),
            ("doc_renderers.py", "_render_csv_body_html", "_collect_table_rows(csv.reader("),
            ("doc_renderers.py", "_collect_table_rows", "if len(kept) >= _MAX_TABLE_ROWS:"),
        ):
            src = (ROOT_2 / "api/app/agenda_pdf" / path).read_text(encoding="utf-8")
            seg = ast.get_source_segment(src, _find_func(ast.parse(src), func)) or ""
            self.assertIn(bound, seg)
            self.assertNotIn("list(csv.reader(", seg)

    def test_pdf_compliance_endpoints_enforce_tenant_and_global_concurrency_guards(self):
        records_src = _function_source("api/app/records.py", "check_record_file_compliance")
        self.assertIn("_TENANT_CHECK_LIMITER.acquire(tenant_slug)", records_src)
        self.assertIn("_TENANT_CHECK_LIMITER.release(tenant_slug)", records_src)
        self.assertIn("_PDF_CHECK_SEMAPHORE.acquire(blocking=False)", records_src)
        self.assertIn("_PDF_CHECK_SEMAPHORE.release()", records_src)

        guard_src = _function_source("api/app/agendas/packets_and_comments.py", "_run_guarded_pdf_compliance")
        self.assertIn("_TENANT_CHECK_LIMITER.acquire(tenant_slug)", guard_src)
        self.assertIn("_TENANT_CHECK_LIMITER.release(tenant_slug)", guard_src)
        self.assertIn("_PDF_CHECK_SEMAPHORE.acquire(blocking=False)", guard_src)
        self.assertIn("_PDF_CHECK_SEMAPHORE.release()", guard_src)

        for fn_name in (
            "check_agenda_packet_pdf_compliance",
            "check_agenda_minutes_pdf_compliance",
            "check_agenda_document_pdf_compliance",
        ):
            fn_src = _function_source("api/app/agendas/packets_and_comments.py", fn_name)
            self.assertIn("_run_guarded_pdf_compliance", fn_src, fn_name)

    def test_stored_pdf_ocr_routes_are_sync_threadpool_and_semaphore_guarded(self) -> None:
        src = (ROOT / "api" / "app" / "pdf_remediate.py").read_text(encoding="utf-8")
        self.assertIn("def remediate_stored_pdf(", src)
        self.assertIn("def stored_pdf_accessible_html(", src)
        self.assertNotIn("async def remediate_stored_pdf(", src)
        self.assertNotIn("async def stored_pdf_accessible_html(", src)
        self.assertGreaterEqual(src.count("_PDF_OCR_SEMAPHORE.acquire(blocking=False)"), 4)

    def test_webhooks_and_pdf_remediate_call_require_not_demo_mode_directly(self):
        wh_src, wh_tree = _parse_file("webhooks.py")
        for fn_name in ("create_webhook", "update_webhook", "delete_webhook", "test_webhook"):
            fn_src = ast.get_source_segment(wh_src, _find_func(wh_tree, fn_name)) or ""
            self.assertIn("require_not_demo_mode(", fn_src)

        pr_src, pr_tree = _parse_file("pdf_remediate.py")
        fn_src = ast.get_source_segment(pr_src, _find_func(pr_tree, "remediate_stored_pdf")) or ""
        self.assertIn("require_not_demo_mode(", fn_src)

    def test_pdf_remediate_checks_is_module_enabled(self):
        src, tree = _parse_file("pdf_remediate.py")
        collect_src = ast.get_source_segment(src, _find_func(tree, "_collect_audit_targets")) or ""
        resolve_src = ast.get_source_segment(src, _find_func(tree, "_resolve_single_target")) or ""
        self.assertIn("is_module_enabled(", collect_src)
        self.assertIn("is_module_enabled(", resolve_src)

    def test_agendas_packets_and_comments_static(self):
        src, tree = _parse_file("agendas/packets_and_comments.py")

        up_src = ast.get_source_segment(src, _find_func(tree, "_upload_standalone_agenda_pdf")) or ""
        self.assertIn("_is_council_finalized(conn, agenda_id)", up_src)
        self.assertNotIn("_is_finalized_agenda(", up_src)

        clr_src = ast.get_source_segment(src, _find_func(tree, "_clear_standalone_agenda_pdf")) or ""
        self.assertIn("_is_council_finalized(conn, agenda_id)", clr_src)
        self.assertNotIn("_is_finalized_agenda(", clr_src)

        send_src = ast.get_source_segment(src, _find_func(tree, "send_minutes_for_approval")) or ""
        self.assertIn("require_not_demo_mode(", send_src)
        self.assertIn("_require_agenda_not_finalized(", send_src)
        self.assertNotIn("_is_finalized_agenda(", send_src)

    def test_pdf_audit_collector_uses_savepoints_and_narrow_undefined_table_static(self):
        full_src = (REPO_ROOT_3 / "api/app/pdf_remediate.py").read_text(encoding="utf-8")
        self.assertIn("from psycopg.errors import UndefinedTable", full_src)

        fn_src = _func_source("api/app/pdf_remediate.py", "_collect_audit_targets")
        self.assertIn("with conn.transaction():", fn_src)
        self.assertIn("except UndefinedTable:", fn_src)
        self.assertNotIn("except Exception:", fn_src)

    def test_agenda_packet_mutations_are_transactional_and_locked(self):
        send_src = _func_source("api/app/agendas/packets_and_comments.py", "send_minutes_for_approval")
        self.assertIn("with pool.connection() as conn, conn.transaction():", send_src)
        up_src = _func_source("api/app/agendas/packets_and_comments.py", "_upload_standalone_agenda_pdf")
        self.assertIn("FOR UPDATE", up_src)
        self.assertIn("_is_council_finalized", up_src)
        clr_src = _func_source("api/app/agendas/packets_and_comments.py", "_clear_standalone_agenda_pdf")
        self.assertIn("FOR UPDATE", clr_src)
        self.assertIn("conn.transaction()", clr_src)

    def test_static_guards_for_round63_fixes(self):
        remediate_src = (ROOT / "api" / "app" / "pdf_remediate.py").read_text(encoding="utf-8")
        records_src = (ROOT / "api" / "app" / "records.py").read_text(encoding="utf-8")
        forms_src = (ROOT / "api" / "app" / "forms.py").read_text(encoding="utf-8")
        pages_src = (ROOT / "api" / "app" / "pages.py").read_text(encoding="utf-8")
        search_src = (ROOT / "api" / "app" / "search.py").read_text(encoding="utf-8")
        link_pages_src = (ROOT / "api" / "app" / "confirm_pages.py").read_text(encoding="utf-8")

        self.assertIn("_PDF_CHECK_SEMAPHORE.acquire(blocking=False)", remediate_src)
        self.assertIn("_PDF_CHECK_SEMAPHORE.acquire(blocking=False)", records_src)
        self.assertIn('_validate_optional_iso_date(body.due_date, "due_date")', records_src)
        self.assertIn("check_form_forward_email_rate_limit(form_id)", forms_src)
        self.assertIn("except UniqueViolation:", forms_src)
        self.assertIn("except UniqueViolation:", pages_src)
        self.assertIn("default-src 'none'; frame-ancestors 'none'", search_src)
        self.assertIn("default-src 'none'; style-src 'unsafe-inline'; form-action 'self'", link_pages_src)
        self.assertIn("frame-ancestors 'none'", link_pages_src)

    def test_remediate_stored_pdf_keeps_the_original_file(self):
        src = (ROOT / "api" / "app" / "pdf_remediate.py").read_text(encoding="utf-8")
        self.assertIn("INSERT INTO pdf_original_versions", src)
        self.assertNotIn("_remove_storage_objects([old_key])", src)


class SourceChecks2Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        if "include /etc/nginx/nginx_rate_limits.conf;" in text:
            text = text.replace(
                "include /etc/nginx/nginx_rate_limits.conf;",
                (REPO_ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8"),
            )
        return text

    def test_doc_renderers_stream_bounds_zip_and_restricts_weasyprint_url_fetcher(self):
        """doc_renderers.py must stream-bound ZIP reads, validate XLSX budgets, and restrict WeasyPrint URLs."""
        src = self._read("api/app/agenda_pdf/doc_renderers.py")
        self.assertIn('with zf.open(info, "r") as fh:', src)
        self.assertNotIn("return zf.read(info)", src)
        self.assertIn("def _validate_zip_archive_budget(", src)
        self.assertIn("_validate_zip_archive_budget(data)", src)
        self.assertIn("def _restricted_weasyprint_url_fetcher(", src)
        self.assertIn("url_fetcher=_restricted_weasyprint_url_fetcher", src)

    def test_pdf_remediate_bounds_reads_checks_tenant_and_blocks_finalized_agendas(self):
        """pdf_remediate.py must cap storage reads, verify tenant prefix, and guard finalized agendas."""
        src = self._read("api/app/pdf_remediate.py")
        self.assertIn("def _read_bounded_storage_pdf(", src)
        self.assertIn("def _is_key_in_current_tenant(", src)
        self.assertIn("_is_key_in_current_tenant(row[0])", src)
        self.assertIn("_require_agenda_not_finalized(", src)
        self.assertNotIn("raw = obj.read()", src)

    def test_agenda_pdf_renderers_enforce_zip_row_slide_caps_and_sanitize_errors(self):
        """PPTX/DOCX must check zip budget; CSV/XLSX/PPTX must cap rows/sheets/slides; errors must not leak."""
        src = self._read("api/app/agenda_pdf/doc_renderers.py")
        self.assertIn("_MAX_PPTX_SLIDES = 150", src)
        self.assertIn("_MAX_SPREADSHEET_SHEETS = 10", src)
        self.assertIn("_MAX_TABLE_ROWS = 1000", src)
        self.assertIn("_MAX_CELL_CHARS = 1000", src)

        tree = ast.parse(src)
        for fn_name in ("_render_docx_body_html", "_render_xlsx_body_html", "_render_pptx_body_html"):
            fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == fn_name)
            fn_src = ast.get_source_segment(src, fn) or ""
            self.assertIn("_validate_zip_archive_budget(data)", fn_src, f"Missing zip budget check in {fn_name}")

        # Raw exception strings must not be interpolated into rendered PDFs
        self.assertNotIn("Unable to read DOCX contents: {exc}", src)
        self.assertNotIn("Unable to read XLSX: {exc}", src)
        self.assertNotIn("Unable to read PPTX: {exc}", src)
        self.assertNotIn("Unable to embed image: {exc}", src)


class SourceChecks3Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def test_agenda_packet_enforces_page_cap_csv_cell_cap_and_sanitizes_embed_errors(self):
        """Agenda packet builder must cap total pages and CSV cells and never leak raw embed exceptions."""
        src = self._read("api/app/agenda_pdf/packet_and_minutes.py")
        self.assertIn("_MAX_PACKET_HTML_CHARS = ", src)
        self.assertIn("_render_csv_body_html(raw)", src)
        table_src = self._read("api/app/agenda_pdf/doc_renderers.py")
        self.assertIn("_MAX_CELL_CHARS = 1000", table_src)
        self.assertIn("[:_MAX_CELL_CHARS] for c in islice(row, _MAX_TABLE_COLS)", table_src)
        self.assertIn("trimmed = [_row_cells(r) for r in trimmed]", table_src)
        self.assertIn("embedded_chars >= _MAX_PACKET_HTML_CHARS", src)
        self.assertNotIn("{_esc(str(exc))}", src)
        self.assertNotIn("Could not embed attachment: {exc}", src)
        self.assertNotIn("Could not embed document: {exc}", src)
