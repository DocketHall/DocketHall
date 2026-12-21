"""Regression tests for Round 10 security review fixes."""
import ast
import importlib.util
import io
from pathlib import Path
import sys
import unittest
import zipfile

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

_HAS_FASTAPI = importlib.util.find_spec("fastapi") is not None
_HAS_DEFUSEDXML = importlib.util.find_spec("defusedxml") is not None


class SecurityAuditRound10StaticGuards(unittest.TestCase):
    """Static / AST guards enforcing Round 10 security hardening."""

    def _read(self, rel_path: str) -> str:
        text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        if "include /etc/nginx/nginx_rate_limits.conf;" in text:
            text = text.replace(
                "include /etc/nginx/nginx_rate_limits.conf;",
                (REPO_ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8"),
            )
        return text

    def test_docx_extractor_does_not_call_unbounded_zf_read(self):
        """AI DOCX text extractor must stream bounded chunks instead of zf.read()."""
        src = self._read("api/app/ai_assistant/tool_helpers.py")
        self.assertNotIn("zf.read(", src)
        self.assertIn("zf.open(info", src)
        self.assertIn("max_xml_bytes", src)

    def test_ai_tools_enforce_cross_module_rbac_and_finalized_agenda_immutability(self):
        """Cross-module AI tools must check secondary permissions and finalized agendas."""
        helpers_src = self._read("api/app/ai_assistant/tool_helpers.py")
        self.assertIn("_SECONDARY_TOOL_ACCESS", helpers_src)
        self.assertIn('"push_permit_to_agenda"', helpers_src)
        self.assertIn('"archive_item_to_records"', helpers_src)

        exec_src = self._read("api/app/ai_tools_ext/exec_civic.py")
        self.assertIn("def _check_agenda_mutable(", exec_src)
        self.assertGreaterEqual(
            exec_src.count("_check_agenda_mutable("),
            4,  # 1 definition + delete, merge and push handlers
            "All agenda-mutating AI tool handlers must call _check_agenda_mutable()",
        )
        # Assigning a todo and accepting a submission run the shared agenda code instead.
        rest_src = self._read("api/app/ai_assistant/rest_actions.py")
        self.assertIn("assign_backlog_item_to_agenda(", rest_src)
        self.assertIn("accept_council_submission(", rest_src)
        self.assertIn('has_permission(user, "records.manage")', exec_src)
        self.assertIn('has_permission(user, "agendas.manage")', exec_src)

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

    def test_inline_downloads_use_safe_inline_media_type(self):
        """Agenda, backlog, notice, and codification inline downloads must verify magic bytes."""
        for rel_path in (
            "api/app/agendas/item_documents.py",
            "api/app/agendas/backlog.py",
            "api/app/notices.py",
            "api/app/codification/routes.py",
        ):
            src = self._read(rel_path)
            self.assertIn(
                "safe_inline_media_type(",
                src,
                f"{rel_path} must use safe_inline_media_type() before inline rendering",
            )

    def test_markdown_message_blocks_protocol_relative_urls(self):
        """MarkdownMessage.jsx normalizeSafeHref must reject // and backslash URLs."""
        src = self._read("web/src/core/MarkdownMessage.jsx")
        self.assertIn("href.startsWith('//')", src)
        self.assertIn("href.includes('\\\\')", src)

    def test_codification_bulk_import_caps_batches_and_sanitizes_errors(self):
        """Codification bulk import must enforce batch caps and sanitize URL fetch errors."""
        src = self._read("api/app/codification/bulk_import.py")
        self.assertIn("MAX_IMPORT_FILES", src)
        self.assertIn("MAX_IMPORT_URLS", src)
        self.assertIn("Failed to fetch or parse PDF", src)

    def test_ai_sse_and_public_bill_pdf_set_private_no_store(self):
        """AI SSE stream and public bill receipt PDF must set Cache-Control: private, no-store."""
        ai_src = self._read("api/app/ai_assistant/routes.py")
        self.assertIn("private, no-store, no-cache", ai_src)

        bill_src = self._read("api/app/payments/pdf_and_reconciliation.py")
        self.assertGreaterEqual(bill_src.count("private, no-store"), 2)
        self.assertGreaterEqual(bill_src.count("X-Content-Type-Options"), 2)

    def test_nginx_rate_limits_and_crawler_tenant_header_scrubbing(self):
        """nginx.conf must scrub X-Tenant-Slug on crawler rewrites and rate-limit public routes."""
        nginx_src = self._read("web/nginx.conf")
        # Crawler share-card block in nginx_rate_limits.conf must scrub X-Tenant-Slug
        rl_src = self._read("web/nginx_rate_limits.conf")
        share_idx = rl_src.index("public/share-card")
        crawler_block = rl_src[share_idx : share_idx + 600]
        self.assertIn('proxy_set_header X-Tenant-Slug     "";', crawler_block)

        # Missing public endpoints must be covered by limit_req locations
        for pattern in (
            "complaints/public|",
            "calendar/programs/registrations/public-lookup",
            r"payments/public/bills/[^/]+/receipt\.pdf",
            r"codification/public/full\.pdf",
        ):
            self.assertIn(pattern, nginx_src, f"nginx.conf missing rate-limit coverage for {pattern}")


class SecurityAuditRound10StdlibTests(unittest.TestCase):
    """Stdlib-only unit tests that run in any Python environment."""

    def test_rate_limit_rules_cover_round10_public_endpoints(self):
        from app.rate_limit import match_rate_limit_rule

        cases = [
            ("GET", "/api/codification/public/full.pdf"),
            ("GET", "/api/payments/public/bills/UTL-2026-0001/receipt.pdf"),
            ("GET", "/api/calendar/programs/registrations/public-lookup"),
            ("GET", "/api/complaints/public-lookup"),
            ("GET", "/api/complaints/work-orders/public-lookup"),
            ("POST", "/api/complaints/public"),
        ]
        for method, path in cases:
            self.assertIsNotNone(
                match_rate_limit_rule(method, path),
                f"Expected rate limit rule for {method} {path}",
            )


@unittest.skipUnless(_HAS_FASTAPI and _HAS_DEFUSEDXML, "Requires FastAPI and defusedxml")
class SecurityAuditRound10RuntimeTests(unittest.TestCase):
    """Runtime unit tests executed in CI."""

    def test_login_attempt_tracker_isolates_tenants(self):
        from app.rate_limit import LoginAttemptTracker
        from app.tenancy import tenant_context

        tracker = LoginAttemptTracker(max_failures=3, account_max_failures=5, lockout_sec=120)

        with tenant_context("city_a", "tenant_city_a"):
            for i in range(5):
                tracker.record_failure("admin", f"198.51.100.{i + 1}")
            self.assertGreater(tracker.is_locked("admin", "203.0.113.9"), 0)

        # Tenant B must NOT be locked out by Tenant A's failures
        with tenant_context("city_b", "tenant_city_b"):
            self.assertEqual(tracker.is_locked("admin", "203.0.113.9"), 0)
            # Clearing on Tenant B must NOT clear Tenant A's lockout
            tracker.clear("admin", "203.0.113.9")

        with tenant_context("city_a", "tenant_city_a"):
            self.assertGreater(tracker.is_locked("admin", "203.0.113.9"), 0)

    def test_docx_extractor_rejects_oversized_decompressed_xml(self):
        from fastapi import HTTPException
        from app.ai_assistant.tool_helpers import _extract_document_text

        # Small valid DOCX works
        small_buf = io.BytesIO()
        with zipfile.ZipFile(small_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(
                "word/document.xml",
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p>Hello City</w:p></w:body></w:document>',
            )
        text, truncated = _extract_document_text("memo.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", small_buf.getvalue())
        self.assertIn("Hello City", text)
        self.assertFalse(truncated)

        # Highly compressible >10 MB XML is rejected even if header file_size were bypassed
        bomb_buf = io.BytesIO()
        with zipfile.ZipFile(bomb_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("word/document.xml", b"<a>" + (b" " * (10 * 1024 * 1024 + 4096)) + b"</a>")
        with self.assertRaises(HTTPException) as ctx:
            _extract_document_text("bomb.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", bomb_buf.getvalue())
        self.assertEqual(ctx.exception.status_code, 400)

    def test_secondary_ai_tool_access_blocks_cross_module_escalation(self):
        from unittest import mock
        from app.ai_assistant.tool_helpers import _check_tool_access

        permit_only_user = {"id": 2, "username": "permit_clerk", "role": "non_admin_staff", "permissions": ["permits.manage"]}
        agenda_only_user = {"id": 3, "username": "agenda_clerk", "role": "non_admin_staff", "permissions": ["agendas.manage"]}
        both_user = {"id": 4, "username": "clerk", "role": "non_admin_staff", "permissions": ["permits.manage", "agendas.manage", "records.manage"]}

        with mock.patch("app.ai_assistant.tool_helpers.is_module_enabled", return_value=True):
            self.assertIsNotNone(_check_tool_access("push_permit_to_agenda", permit_only_user))
            self.assertIsNotNone(_check_tool_access("archive_item_to_records", agenda_only_user))
            self.assertIsNone(_check_tool_access("push_permit_to_agenda", both_user))
            self.assertIsNone(_check_tool_access("archive_item_to_records", both_user))

        # Disabled secondary module must also deny even if user has permissions
        with mock.patch(
            "app.ai_assistant.tool_helpers.is_module_enabled",
            side_effect=lambda mod: mod != "records",
        ):
            self.assertIsNotNone(_check_tool_access("archive_item_to_records", both_user))


if __name__ == "__main__":
    unittest.main()
