"""Regression tests for Round 15 comprehensive security review fixes."""
import ast
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

_HAS_FASTAPI = importlib.util.find_spec("fastapi") is not None


class SecurityAuditRound15StaticGuards(unittest.TestCase):
    """Static / AST guards enforcing Round 15 security hardening."""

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

    def test_public_bill_pdf_restricts_bill_types_and_auto_refs_have_entropy(self):
        """Public bill PDF receipts must reject license/misc bills and auto-generated refs must include random suffix."""
        pdf_src = self._func_src("api/app/payments/pdf_and_reconciliation.py", "download_public_bill_pdf")
        self.assertIn('bill["bill_type"] not in ("utility", "citation")', pdf_src)

        create_src = self._func_src("api/app/payments/bills.py", "create_bill")
        self.assertIn('f"{prefix}-{inserted[0]:05d}-{secrets.token_hex(4).upper()}"', create_src)
        self.assertNotIn('else f"{prefix}-{inserted[0]:05d}"', create_src)

        csv_src = self._func_src("api/app/payments/bills.py", "import_bills_csv")
        self.assertIn('f"{btype[:4].upper()}-{inserted[0]:05d}-{secrets.token_hex(4).upper()}"', csv_src)

    def test_storage_clients_validate_paths_and_isolate_buckets(self):
        """LocalStorageClient and TenantStorage must validate paths and isolate buckets."""
        src = self._read("api/app/storage.py")
        self.assertIn("def _validate_safe_object_path(", src)

        resolve_src = self._func_src("api/app/storage.py", "_resolve")
        self.assertIn("_validate_safe_object_path(object_name)", resolve_src)
        self.assertIn("bucket_prefix = bucket_root.rstrip(os.sep) + os.sep", resolve_src)

        scope_key_src = self._func_src("api/app/storage.py", "_scope_key")
        self.assertIn("_validate_safe_object_path(object_name)", scope_key_src)

        scope_prefix_src = self._func_src("api/app/storage.py", "_scope_prefix")
        self.assertIn("_validate_safe_object_path(prefix, allow_empty=True)", scope_prefix_src)

    def test_complaint_documents_have_rate_limits_cap_and_constant_time_compare(self):
        """Complaint document uploads/downloads must be rate-limited, capped for public uploads, and use compare_digest."""
        rl_src = self._read("api/app/rate_limit.py")
        self.assertIn('"/api/complaints/documents"', rl_src)
        self.assertIn('"/api/complaints/documents/download"', rl_src)

        up_src = self._func_src("api/app/complaints/enforcement.py", "upload_complaint_document")
        self.assertIn("MAX_PUBLIC_COMPLAINT_DOCS", up_src)
        self.assertIn("status_code=429", up_src)

        dl_src = self._func_src("api/app/complaints/enforcement.py", "download_complaint_document")
        self.assertIn("hmac.compare_digest(", dl_src)

    def test_contractor_self_coi_upload_has_rate_limit_cap_and_email_throttle(self):
        """Contractor self-service COI uploads must be rate-limited, capped, and throttle staff emails."""
        rl_src = self._read("api/app/rate_limit.py")
        self.assertIn('"/api/permits/contractors/mine/coi"', rl_src)

        coi_src = self._func_src("api/app/permits/imports_and_contractors.py", "upload_my_contractor_coi")
        self.assertIn("MAX_SELF_CONTRACTOR_DOCS", coi_src)
        self.assertIn('"contractor_coi_email"', coi_src)

    def test_password_reset_rate_limit_key_is_tenant_scoped(self):
        """Password reset per-account rate limiting must include tenant slug."""
        src = self._func_src("api/app/auth.py", "request_password_reset")
        self.assertIn("get_current_tenant_slug()", src)
        self.assertIn('f"{tenant_slug}:{uid}"', src)

    def test_csv_imports_and_profile_update_have_row_caps_and_demo_guards(self):
        """Utility/permit CSV imports must enforce row caps and demo-mode guards; profile update must guard demo mode."""
        util_src = self._func_src("api/app/utilities.py", "import_utility_csv")
        self.assertIn("require_not_demo_mode(", util_src)
        self.assertIn("MAX_UTILITY_CSV_ROWS", util_src)

        reader_src = self._func_src("api/app/permits/imports_and_contractors.py", "_read_csv_dict_rows")
        self.assertIn("MAX_PERMIT_CSV_ROWS", reader_src)
        for fn_name in ("import_parcels_csv", "import_contractors_csv", "import_historical_permits_csv"):
            fn_src = self._func_src("api/app/permits/imports_and_contractors.py", fn_name)
            self.assertIn("require_not_demo_mode(", fn_src, f"{fn_name} missing demo-mode guard")

        prof_src = self._func_src("api/app/my_account.py", "update_my_profile")
        self.assertIn("require_not_demo_mode(", prof_src)

    def test_forms_poll_results_aggregate_in_sql(self):
        """_compute_poll_results must aggregate votes in SQL instead of loading all submission rows."""
        src = self._func_src("api/app/forms.py", "_compute_poll_results")
        self.assertIn("SELECT COUNT(*) FROM city_form_submissions", src)
        self.assertIn("jsonb_each_text(s.responses)", src)
        self.assertNotIn("SELECT responses FROM city_form_submissions", src)

    def test_rich_text_url_validators_block_backslashes(self):
        """RichTextContent URL validators must reject backslash and percent-encoded backslash URLs."""
        src = self._read("web/src/core/RichTextContent.jsx")
        self.assertGreaterEqual(src.count("s.includes('\\\\')"), 2)
        self.assertGreaterEqual(src.count("/%5c/i.test(s)"), 2)

    def test_backup_tracks_contractor_coi_and_calendar_blocks_paid_reg_delete(self):
        """Backup export/restore must cover contractor COI keys; paid program registration deletion must be blocked."""
        arch_src = self._read("api/app/backup/archive.py")
        self.assertIn('"contractor_licenses": ("coi_object_key",)', arch_src)
        self.assertIn('"contractor_documents": ("object_key",)', arch_src)

        del_src = self._func_src("api/app/calendar_programs.py", "delete_program_registration")
        self.assertIn("status_code=409", del_src)
        self.assertIn("Cannot delete a paid program registration", del_src)
        self.assertIn("_promote_waitlist(", del_src)
        self.assertIn("status = 'waitlisted'", self._func_src("api/app/calendar_programs.py", "_promote_waitlist"))


class SecurityAuditRound15RuntimeTests(unittest.TestCase):
    """Runtime unit tests for Round 15 fixes (no external DB required)."""

    def test_rate_limit_rules_match_round15_endpoints(self):
        from app.rate_limit import match_rate_limit_rule

        self.assertEqual(
            match_rate_limit_rule("POST", "/api/complaints/42/documents"),
            ("/api/complaints/documents", 15, 60),
        )
        self.assertEqual(
            match_rate_limit_rule("GET", "/api/complaints/documents/99/download"),
            ("/api/complaints/documents/download", 30, 60),
        )
        self.assertEqual(
            match_rate_limit_rule("POST", "/api/permits/contractors/mine/coi"),
            ("/api/permits/contractors/mine/coi", 5, 600),
        )

    def test_local_storage_blocks_bucket_escape_and_traversal(self):
        from app.storage import LocalStorageClient

        with tempfile.TemporaryDirectory() as tmpdir:
            client = LocalStorageClient(tmpdir)
            resolved = client._resolve("records", "permits/1/plan.pdf")
            self.assertTrue(resolved.endswith("/records/permits/1/plan.pdf"))

            for bad_bucket in ("../other", "records/sub", "records\\sub", "..", "rec\x00ord"):
                with self.assertRaises(ValueError):
                    client._resolve(bad_bucket, "file.pdf")

            for bad_key in ("../other-bucket/secret.pdf", "a/../../secret.pdf", "a\\b.pdf", "file\x00.pdf"):
                with self.assertRaises(ValueError):
                    client._resolve("records", bad_key)

    def test_tenant_storage_blocks_traversal_and_control_chars(self):
        from app.storage import TenantStorage, _validate_safe_object_path

        for bad in ("../tenants/other/file.pdf", "a/../../b", "dir\\file.pdf", "bad\x00key"):
            with self.assertRaises(ValueError):
                TenantStorage._scope_key(bad)
            with self.assertRaises(ValueError):
                TenantStorage._scope_prefix(bad)

        # Empty prefix is allowed for listing
        self.assertEqual(_validate_safe_object_path("", allow_empty=True), "")
        if _HAS_FASTAPI:
            self.assertIsInstance(TenantStorage._scope_prefix(""), str)


if __name__ == "__main__":
    unittest.main()
