"""Regression tests for Round 14 comprehensive security review fixes."""
import ast
import importlib.util
from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

_HAS_FASTAPI = importlib.util.find_spec("fastapi") is not None


class SecurityAuditRound14StaticGuards(unittest.TestCase):
    """Static / AST guards enforcing Round 14 security hardening."""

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

    def test_finalized_agenda_immutability_in_item_documents_and_council_submissions(self):
        """Item document mutations and council submission attachments/acceptance must block finalized agendas."""
        for fn_name in (
            "upload_document",
            "create_text_document",
            "generate_document_from_template",
            "update_document",
            "delete_document",
        ):
            fn_src = self._func_src("api/app/agendas/item_documents.py", fn_name)
            self.assertIn("_require_agenda_not_finalized(", fn_src, f"{fn_name} missing finalized agenda guard")

        pdf_src = self._func_src("api/app/agendas/item_documents.py", "view_document_as_pdf")
        self.assertIn('"Cache-Control": "private, no-store"', pdf_src)

        # Attachments are checked against the agenda the accepted item is on now, by _lock_accepted_item.
        for fn_name, guard in (
            ("_lock_accepted_item", "_require_agenda_not_finalized("),
            ("upload_council_submission_document", "_lock_accepted_item(conn"),
            ("approve_council_submission_document", "_lock_accepted_item(conn"),
            ("accept_council_submission", "_require_agenda_not_finalized("),
        ):
            fn_src = self._func_src("api/app/agendas/council_submissions.py", fn_name)
            self.assertIn(guard, fn_src, f"{fn_name} missing finalized agenda guard")

    def test_permit_documents_enforce_inspection_ownership_survey_perm_and_delete_authz(self):
        """Permit document uploads must scope inspection_id to permit_id, gate parcel creation, and restrict deletes."""
        up_src = self._func_src("api/app/permits/documents.py", "upload_permit_document")
        self.assertIn("SELECT 1 FROM permit_inspections WHERE id = %s AND permit_id = %s", up_src)
        self.assertIn('allow_create=has_permission(user, "permits.manage")', up_src)

        parcel_src = self._func_src("api/app/permits/documents.py", "_find_or_create_parcel_for_permit")
        self.assertIn("if not allow_create:", parcel_src)
        self.assertIn("ON CONFLICT (parcel_id) DO NOTHING", parcel_src)
        self.assertNotIn("DO UPDATE SET address", parcel_src)

        del_src = self._func_src("api/app/permits/documents.py", "delete_permit_document")
        self.assertIn("uploaded_by", del_src)
        self.assertIn('has_permission(user, "permits.manage")', del_src)

    def test_storage_admin_tracks_property_surveys_and_requires_infra_admin(self):
        """Orphaned storage scan must include property_surveys and destructive actions must require infra_admin."""
        src = self._read("api/app/backup/storage_admin.py")
        self.assertIn("FROM property_surveys WHERE object_key <> ''", src)
        self.assertIn('"surveys": "Permits & Contractors"', src)

        del_src = self._func_src("api/app/backup/storage_admin.py", "delete_storage_object")
        self.assertIn("Depends(require_infra_admin)", del_src)
        self.assertNotIn('Depends(require_permission("settings.manage"))', del_src)

        purge_src = self._func_src("api/app/backup/storage_admin.py", "purge_orphaned_storage")
        self.assertIn("Depends(require_infra_admin)", purge_src)
        self.assertNotIn('Depends(require_permission("settings.manage"))', purge_src)

    def test_public_search_filters_embargoed_notices_and_unpublished_code_chapters(self):
        """search.py must filter city_notices by publish_at <= now() and join code_chapters.is_published."""
        src = self._read("api/app/search.py")
        self.assertEqual(src.count("publish_at <= now()"), 5)  # 2 blog + 3 city_notices
        self.assertIn("JOIN code_chapters c ON c.id = s.chapter_id", src)
        self.assertIn("WHERE s.is_published = TRUE AND c.is_published = TRUE", src)

    def test_calendar_locks_facility_row_in_transaction_and_escapes_ics_cr(self):
        """create_public_reservation must lock the facility row with FOR UPDATE and _ics_esc must normalize CR."""
        res_src = self._func_src("api/app/calendar_mod.py", "create_public_reservation")
        self.assertIn("with pool.connection() as conn, conn.transaction():", res_src)
        self.assertIn("FROM reservable_facilities WHERE id = %s FOR UPDATE", res_src)

        ics_src = self._func_src("api/app/calendar_mod.py", "download_event_ics")
        self.assertIn('.replace("\\r\\n", "\\n")', ics_src)
        self.assertIn('.replace("\\r", "\\n")', ics_src)

    def test_stripe_checkout_blocks_waived_cancelled_and_declined_records(self):
        """create_checkout_session must reject waived, cancelled, and declined registrations and reservations."""
        src = self._func_src("api/app/payments/stripe_routes.py", "create_checkout_session")
        self.assertIn("This program registration fee has been waived", src)
        self.assertIn('Cannot pay a {row[7]} program registration', src)
        self.assertIn("This reservation fee has been waived", src)
        self.assertIn('Cannot pay a {row[7]} reservation', src)

    def test_rate_limits_cover_public_lookup_search_and_utility_apply(self):
        """rate_limit.py must rate-limit public permit lookup, public search, and utility account apply."""
        src = self._read("api/app/rate_limit.py")
        self.assertIn('("GET", "/api/permits/public/lookup", 60, 60)', src)
        self.assertIn('("GET", "/api/public/search", 60, 60)', src)
        self.assertIn('("POST", "/api/utilities/accounts/apply", 15, 300)', src)

    def test_url_scheme_validation_in_pages_and_directory_locations(self):
        """Quick links and directory locations must validate URL schemes server-side."""
        pages_src = self._read("api/app/pages.py")
        self.assertIn("def _validate_quick_link_url(", pages_src)
        self.assertIn("_validate_quick_link_url(body.url)", self._func_src("api/app/pages.py", "create_quick_link"))
        self.assertIn("_validate_quick_link_url(body.url)", self._func_src("api/app/pages.py", "update_quick_link"))

        self.assertIn("_clean_optional_url(body.website_url)", self._func_src("api/app/directory.py", "create_location"))
        self.assertIn("_clean_optional_url(body.website_url)", self._func_src("api/app/directory.py", "update_location"))

    def test_utilities_status_validation_bounds_and_google_cloud_validate_guards(self):
        """utilities.py must validate status and bound AccountApplicationIn; google-cloud/validate requires infra_admin + non-demo."""
        upd_src = self._func_src("api/app/utilities.py", "update_utility_account")
        self.assertIn('if clean_status not in ("active", "pending", "closed"):', upd_src)

        util_src = self._read("api/app/utilities.py")
        self.assertIn('notes: str = Field("", max_length=2000)', util_src)

        val_src = self._func_src("api/app/integrations.py", "validate_google_cloud_key")
        self.assertIn("Depends(require_infra_admin)", val_src)
        self.assertIn('require_not_demo_mode("Validating Google Cloud API key")', val_src)


class SecurityAuditRound14RuntimeTests(unittest.TestCase):
    """Runtime unit tests for Round 14 fixes (no external DB required)."""

    def test_rate_limit_rules_match_new_public_endpoints(self):
        from app.rate_limit import match_rate_limit_rule

        self.assertIsNotNone(match_rate_limit_rule("GET", "/api/permits/public/lookup"))
        self.assertIsNotNone(match_rate_limit_rule("GET", "/api/public/search"))
        self.assertIsNotNone(match_rate_limit_rule("POST", "/api/utilities/accounts/apply"))


if __name__ == "__main__":
    unittest.main()
