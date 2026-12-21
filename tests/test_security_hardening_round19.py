# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Regression tests for Round 19 comprehensive security review fixes."""
import ast
import io
from pathlib import Path
import sys
import unittest
import zipfile

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))


class SecurityAuditRound19StaticGuards(unittest.TestCase):
    """Static / AST guards enforcing Round 19 security hardening."""

    def _read(self, rel_path: str) -> str:
        text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        if "include /etc/nginx/nginx_rate_limits.conf;" in text:
            text = text.replace(
                "include /etc/nginx/nginx_rate_limits.conf;",
                (REPO_ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8"),
            )
        return text

    def test_agenda_pdf_renderers_enforce_zip_row_slide_caps_and_sanitize_errors(self):
        """PPTX/DOCX must check zip budget; CSV/XLSX/PPTX must cap rows/sheets/slides; errors must not leak."""
        src = self._read("api/app/agenda_pdf/doc_renderers.py")
        self.assertIn("_MAX_PPTX_SLIDES = 150", src)
        self.assertIn("_MAX_SPREADSHEET_SHEETS = 10", src)
        self.assertIn("_MAX_TABLE_ROWS = 1000", src)
        self.assertIn("_MAX_CELL_CHARS = 1000", src)

        tree = ast.parse(src)
        for fn_name in ("_extract_docx_paragraphs", "_render_xlsx_body_html", "_render_pptx_body_html"):
            fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == fn_name)
            fn_src = ast.get_source_segment(src, fn) or ""
            self.assertIn("_validate_zip_archive_budget(data)", fn_src, f"Missing zip budget check in {fn_name}")

        # Raw exception strings must not be interpolated into rendered PDFs
        self.assertNotIn("Unable to read DOCX contents: {exc}", src)
        self.assertNotIn("Unable to read XLSX: {exc}", src)
        self.assertNotIn("Unable to read PPTX: {exc}", src)
        self.assertNotIn("Unable to embed image: {exc}", src)

    def test_offsite_snapshot_download_requires_infra_admin_and_key_bounds(self):
        """GET /api/backup/snapshots/download must require require_infra_admin and reject bad keys."""
        src = self._read("api/app/backup/offsite_and_demo.py")
        tree = ast.parse(src)
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "download_offsite_snapshot")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("Depends(require_infra_admin)", fn_src)
        self.assertIn("max_length=512", fn_src)
        self.assertIn('or "\\\\" in key', fn_src)

    def test_ai_document_readers_use_bounded_storage_reads_and_sanitize_errors(self):
        """AI read_permit_document and read_record_file must use _read_storage_object_limited."""
        permits_src = self._read("api/app/ai_assistant/exec_ops_permits.py")
        self.assertIn("_read_storage_object_limited(obj)", permits_src)
        self.assertNotIn("data = obj.read()", permits_src)
        self.assertIn('f"[Unable to read {fname_doc}]"', permits_src)

        records_src = self._read("api/app/ai_assistant/exec_search_records.py")
        self.assertIn("_read_storage_object_limited(obj)", records_src)
        self.assertNotIn("data = obj.read()", records_src)

    def test_preferences_url_validator_rejects_control_chars_backslashes_and_missing_netloc(self):
        """_validate_optional_http_url must validate raw input before strip and parse via urlsplit."""
        src = self._read("api/app/agendas/preferences.py")
        tree = ast.parse(src)
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_validate_optional_http_url")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn('"%5c"', fn_src)
        self.assertIn("urllib.parse.urlsplit(clean)", fn_src)
        self.assertIn("not parsed.netloc", fn_src)

    def test_public_query_params_bounded_on_share_card_and_calendar(self):
        """Share-card path and public calendar month/reservation_number must enforce max_length."""
        search_src = self._read("api/app/search.py")
        self.assertIn('path: str = Query("/", max_length=512)', search_src)

        cal_src = self._read("api/app/calendar_mod.py")
        self.assertIn('month: str = Query("", max_length=16)', cal_src)
        self.assertIn('reservation_number: str = Query("", max_length=64)', cal_src)

    def test_integrations_notifications_demo_guard_and_email_validation(self):
        """Notification routing updates must enforce demo guard and validate extra_emails / test recipients."""
        src = self._read("api/app/integrations.py")
        tree = ast.parse(src)
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "update_module_notifications")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn('require_not_demo_mode("Modifying notification routing")', fn_src)
        self.assertIn("_parse_and_validate_email_list", fn_src)

        test_fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "test_email_config")
        test_src = ast.get_source_segment(src, test_fn) or ""
        self.assertIn("_parse_and_validate_email_list", test_src)

    def test_admin_users_validate_email_format_and_field_lengths(self):
        """Admin CreateUserIn / UpdateUserIn must enforce field lengths and email regex validation."""
        src = self._read("api/app/users.py")
        self.assertIn('email: str = Field("", max_length=254)', src)
        self.assertIn("email: str | None = Field(None, max_length=254)", src)
        self.assertIn("def _validate_optional_email(", src)
        self.assertIn("_validate_optional_email(body.email)", src)

    def test_nginx_prod_and_demo_security_parity(self):
        """Verify nginx.conf mail-webhook cap / share-card throttling and nginx.demo.conf parity."""
        prod = self._read("web/nginx.conf")
        self.assertIn("location = /api/utilities/mail-webhook", prod)
        self.assertIn("public/share-card", prod)

        demo = self._read("web/nginx.demo.conf")
        self.assertIn("location = /api/ready", demo)
        self.assertIn("auth_request /_auth;", demo)
        self.assertIn("codification/sections/[0-9]+/pdf", demo)
        self.assertIn(r"blog/rss\.xml", demo)
        self.assertIn("public/share-card", demo)
        self.assertIn("client_max_body_size 128k;", demo)
        # Share-card location block in nginx_rate_limits.conf must strip client X-Tenant-Slug
        rl_src = self._read("web/nginx_rate_limits.conf")
        share_idx = rl_src.index("public/share-card")
        share_block = rl_src[share_idx : share_idx + 600]
        self.assertIn('proxy_set_header X-Tenant-Slug     "";', share_block)
        self.assertIn("proxy_set_header X-Forwarded-For   $remote_addr;", share_block)


class SecurityAuditRound19RuntimeTests(unittest.TestCase):
    """Runtime tests for Round 19 helpers and rate-limit rules."""

    def test_share_card_rate_limit_rule(self):
        from app.rate_limit import match_rate_limit_rule

        self.assertIsNotNone(match_rate_limit_rule("GET", "/api/public/share-card"))

    def test_bounded_storage_object_reader(self):
        try:
            from app.ai_assistant.tool_helpers import _read_storage_object_limited
        except ImportError:
            src = (REPO_ROOT / "api/app/ai_assistant/tool_helpers.py").read_text(encoding="utf-8")
            tree = ast.parse(src)
            ns: dict = {}
            for node in tree.body:
                if isinstance(node, ast.Assign) and any(
                    isinstance(t, ast.Name) and t.id == "_MAX_AI_DOCUMENT_BYTES" for t in node.targets
                ):
                    exec(compile(ast.Module(body=[node], type_ignores=[]), "<tool_helpers>", "exec"), ns)
                elif isinstance(node, ast.FunctionDef) and node.name == "_read_storage_object_limited":
                    exec(compile(ast.Module(body=[node], type_ignores=[]), "<tool_helpers>", "exec"), ns)
            _read_storage_object_limited = ns["_read_storage_object_limited"]

        class _FakeObj:
            def __init__(self, payload: bytes):
                self._buf = io.BytesIO(payload)

            def read(self, amt: int = -1) -> bytes:
                return self._buf.read(amt)

        self.assertEqual(_read_storage_object_limited(_FakeObj(b"hello"), max_bytes=16), b"hello")
        self.assertEqual(_read_storage_object_limited(_FakeObj(b"x" * 16), max_bytes=16), b"x" * 16)
        with self.assertRaises(ValueError):
            _read_storage_object_limited(_FakeObj(b"x" * 17), max_bytes=16)

    def test_pdf_renderer_truncation_and_error_sanitization(self):
        try:
            from pypdf import PdfReader
            from app.agenda_pdf import doc_renderers
        except ImportError:
            self.skipTest("PDF dependencies not installed in local python environment")

        def _pdf_text(data: bytes) -> str:
            reader = PdfReader(io.BytesIO(data))
            return "\n".join(page.extract_text() or "" for page in reader.pages)

        item = {"position": 1}
        doc = {"position": 1, "title": "Deck", "filename": "deck.pptx"}

        # Malformed inputs produce generic notices without raw exception text
        txt_pptx = _pdf_text(doc_renderers._render_pptx_pdf(item, doc, b"not-a-zip"))
        self.assertIn("[Unable to read PPTX attachment]", txt_pptx)
        self.assertNotIn("BadZipFile", txt_pptx)

        txt_xlsx = _pdf_text(doc_renderers._render_xlsx_pdf(item, {**doc, "filename": "bad.xlsx"}, b"not-a-zip"))
        self.assertIn("[Unable to read XLSX attachment]", txt_xlsx)
        self.assertNotIn("BadZipFile", txt_xlsx)

        txt_img = _pdf_text(doc_renderers._render_image_pdf(item, {**doc, "filename": "bad.png"}, b"not-an-image"))
        self.assertIn("[Unable to embed image attachment]", txt_img)
        self.assertNotIn("UnidentifiedImageError", txt_img)

        # Slide cap truncates excess slides
        orig_slides = doc_renderers._MAX_PPTX_SLIDES
        orig_rows = doc_renderers._MAX_TABLE_ROWS
        try:
            doc_renderers._MAX_PPTX_SLIDES = 2
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for i in range(1, 5):
                    xml = (
                        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
                        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                        f"<a:p><a:r><a:t>SlideBody{i}</a:t></a:r></a:p></p:sld>"
                    )
                    zf.writestr(f"ppt/slides/slide{i}.xml", xml)
            txt_slides = _pdf_text(doc_renderers._render_pptx_pdf(item, doc, buf.getvalue()))
            self.assertIn("SlideBody1", txt_slides)
            self.assertIn("SlideBody2", txt_slides)
            self.assertNotIn("SlideBody3", txt_slides)
            self.assertIn("truncated to first 2 slides", txt_slides)

            # CSV row cap truncates excess rows
            doc_renderers._MAX_TABLE_ROWS = 5
            csv_data = "\n".join(["ColA,ColB"] + [f"Row{i},Val{i}" for i in range(1, 20)]).encode("utf-8")
            txt_csv = _pdf_text(doc_renderers._render_csv_pdf(item, {**doc, "filename": "a.csv"}, csv_data))
            self.assertIn("Row1", txt_csv)
            self.assertNotIn("Row15", txt_csv)
            self.assertIn("truncated to first 5 rows", txt_csv)
        finally:
            doc_renderers._MAX_PPTX_SLIDES = orig_slides
            doc_renderers._MAX_TABLE_ROWS = orig_rows


if __name__ == "__main__":
    unittest.main()

