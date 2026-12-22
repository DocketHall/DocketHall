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

ROOT = REPO

API_ROOT = ROOT / "api"

API_APP = API_ROOT / "app"

REPO_ROOT = REPO

WORKFLOW_PY = REPO_ROOT / "api" / "app" / "permits" / "workflow_and_inspections.py"

def _func_source(path: Path, func_name: str) -> str:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            seg = ast.get_source_segment(src, node)
            if seg is not None:
                return seg
    raise AssertionError(f"Function {func_name} not found in {path}")

REPORTS_PY = REPO_ROOT / "api" / "app" / "permits" / "reports.py"

ROUTES_PY = REPO_ROOT / "api" / "app" / "permits" / "routes.py"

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

def _find_func(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function {name!r} not found")

REPO_ROOT_3 = REPO

def _func_source_2(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT_3 / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return ast.get_source_segment(src, node) or ""
    raise AssertionError(f"{func_name} not found in {rel_path}")


class SourceChecksTests(unittest.TestCase):
    def test_permit_csv_import_and_pdf_filename_sanitization(self):
        imp_src = (API_APP / "permits" / "imports_and_contractors.py").read_text(encoding="utf-8")
        self.assertIn("_PERMIT_NUMBER_RE", imp_src)

        for rel in (
            "permits/documents.py",
            "permits/fees_and_renewals.py",
            "permits/compliance.py",
            "permits/reports.py",
            "complaints/routes.py",
            "codification/routes.py",
            "utilities.py",
        ):
            src = (API_APP / rel).read_text(encoding="utf-8")
            self.assertIn('"X-Content-Type-Options": "nosniff"', src, f"Missing nosniff in {rel}")

    def test_add_inspection_checks_inspection_cap_and_locks_permit(self):
        fn = _func_source(WORKFLOW_PY, "add_inspection")
        self.assertIn("SELECT id FROM permits WHERE id = %s FOR UPDATE", fn)
        self.assertIn("_MAX_INSPECTIONS_PER_PERMIT", fn)
        self.assertNotIn("permit_messages", fn)
        self.assertNotIn("_MAX_MESSAGES_PER_PERMIT", fn)

    def test_post_permit_message_locks_permit_before_count(self):
        fn = _func_source(WORKFLOW_PY, "post_permit_message")
        self.assertIn("SELECT id FROM permits WHERE id = %s FOR UPDATE", fn)
        self.assertLess(
            fn.index("SELECT id FROM permits WHERE id = %s FOR UPDATE"),
            fn.index("SELECT COUNT(*) FROM permit_messages WHERE permit_id = %s"),
        )

    def test_doli_csv_filename_uses_resolved_target_year(self):
        fn = _func_source(REPORTS_PY, "export_doli_report_csv")
        self.assertIn("inspector-fee-report-{target_year}-{q_suffix}.csv", fn)
        self.assertNotIn("inspector-fee-report-{year}-{q_suffix}.csv", fn)

    def test_export_permits_csv_sets_defense_in_depth_headers(self):
        fn = _func_source(ROUTES_PY, "export_permits_csv")
        self.assertIn('"X-Content-Type-Options": "nosniff"', fn)
        self.assertIn('"Cache-Control": "private, no-store"', fn)

    def test_permit_link_add_enforces_terminal_status_prerequisite_and_cap(self):
        fn_src = _function_source("api/app/permits/routes.py", "add_permit_link")
        self.assertIn("conn.transaction()", fn_src)
        self.assertIn("FOR UPDATE", fn_src)
        self.assertIn('"denied", "withdrawn", "expired", "closed"', fn_src)
        self.assertIn('("enables", "enabled_by")', fn_src)
        self.assertIn("_MAX_LINKS_PER_PERMIT", fn_src)
        self.assertIn("status_code=429", fn_src)

    def test_permit_messages_blocked_for_non_managers_on_terminal_permits(self):
        fn_src = _function_source("api/app/permits/workflow_and_inspections.py", "post_permit_message")
        self.assertIn('"denied", "withdrawn", "expired", "closed"', fn_src)
        self.assertIn("Cannot post messages on a", fn_src)

    def test_push_permit_to_agenda_checks_module_and_permission(self):
        src, tree = _parse_file("permits/fees_and_renewals.py")
        fn = _find_func(tree, "push_permit_to_agenda_backlog")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn('is_module_enabled("agendas")', fn_src)
        self.assertIn('has_permission(user, "agendas.manage")', fn_src)
        # Both checks must happen before touching the database
        self.assertLess(fn_src.index('is_module_enabled("agendas")'), fn_src.index("pool.connection()"))
        self.assertLess(fn_src.index('has_permission(user, "agendas.manage")'), fn_src.index("pool.connection()"))

    def test_notify_permit_staff_excludes_non_staff_watchers(self):
        src, tree = _parse_file("permits/helpers.py")
        fn = _find_func(tree, "_notify_permit_staff")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("u.role NOT IN ('applicant', 'read_only')", fn_src)

    def test_download_property_survey_and_archive_use_get_object_or_404(self):
        doc_src, doc_tree = _parse_file("permits/documents.py")
        survey_fn = _find_func(doc_tree, "download_property_survey")
        survey_src = ast.get_source_segment(doc_src, survey_fn) or ""
        self.assertIn("get_object_or_404(", survey_src)
        self.assertNotIn("_storage().get_object(", survey_src)

        ag_src, ag_tree = _parse_file("agendas/item_documents.py")
        arch_fn = _find_func(ag_tree, "archive_agenda_item_to_records")
        arch_src = ast.get_source_segment(ag_src, arch_fn) or ""
        self.assertIn("copy_object(", arch_src)
        self.assertNotIn("_storage().get_object(", arch_src)

    def test_notifications_enforces_permit_permission_like_escape_and_module_gates(self):
        src, tree = _parse_file("notifications.py")
        self.assertIn("def _escape_like(", src)
        fn_src = ast.get_source_segment(src, _find_func(tree, "list_pending_notifications")) or ""

        # Permit workflow step section must require can_manage_permits and escape LIKE wildcards
        self.assertIn("if permits_enabled and not is_resident and can_manage_permits and has_steps and has_permits:", fn_src)
        self.assertIn("_escape_like(clean_title)", fn_src)
        self.assertIn("ESCAPE '\\\\'", fn_src)

        # Every module must be checked via get_enabled_module_ids()
        self.assertIn("get_enabled_module_ids()", fn_src)
        for mod in ("permits", "agendas", "complaints", "calendar", "records", "communications", "citations"):
            self.assertIn(f'"{mod}" in enabled_modules', fn_src)

    def test_renew_permit_static_guards(self):
        src, tree = _parse_file("permits/workflow_and_inspections.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "renew_permit")) or ""
        self.assertIn("_RENEWABLE_PERMIT_STATUSES", fn_src)
        self.assertIn("conn.transaction()", fn_src)
        self.assertIn("is_active = TRUE", fn_src)
        self.assertIn("_validate_submission_fields(", fn_src)
        self.assertIn("_finalize_permit_submission(", fn_src)

    def test_upload_permit_document_static_guards(self):
        src, tree = _parse_file("permits/documents.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "upload_permit_document")) or ""
        self.assertIn("require_not_demo_mode(", fn_src)
        self.assertIn('"denied", "withdrawn", "expired", "closed"', fn_src)
        self.assertIn('"pending_submission", "revision_requested"', fn_src)

    def test_permits_fees_and_renewals_static(self):
        src, tree = _parse_file("permits/fees_and_renewals.py")

        lock_src = ast.get_source_segment(src, _find_func(tree, "_lock_mutable_permit")) or ""
        self.assertIn("SELECT status FROM permits WHERE id = %s FOR UPDATE", lock_src)
        self.assertIn("_TERMINAL_PERMIT_STATUSES", lock_src)

        guard_src = ast.get_source_segment(src, _find_func(tree, "_require_mutable_fee_entry")) or ""
        self.assertIn('"stripe"', guard_src)
        self.assertIn('"payment"', guard_src)

        for fn_name in ("add_fee_entry", "update_fee_entry", "delete_fee_entry", "calculate_permit_fees"):
            fn_src = ast.get_source_segment(src, _find_func(tree, fn_name)) or ""
            self.assertIn("conn.transaction()", fn_src, f"{fn_name} must use conn.transaction()")
            self.assertIn("_lock_mutable_permit", fn_src, f"{fn_name} must lock parent permit")

        for fn_name in ("update_fee_entry", "delete_fee_entry"):
            fn_src = ast.get_source_segment(src, _find_func(tree, fn_name)) or ""
            self.assertIn("FOR UPDATE", fn_src)
            self.assertIn("_require_mutable_fee_entry", fn_src)

        ren_src = ast.get_source_segment(src, _find_func(tree, "run_recurring_renewals")) or ""
        self.assertIn("ON CONFLICT (reference_number) DO NOTHING RETURNING id", ren_src)
        self.assertIn("if not inserted:", ren_src)

    def test_permit_mutations_acquire_for_update_locks(self):
        for fn in ("submit_draft_permit", "update_permit", "delete_permit"):
            src = _func_source_2("api/app/permits/routes.py", fn)
            self.assertIn("FOR UPDATE", src, f"{fn} missing FOR UPDATE")
            self.assertIn("conn.transaction()", src, f"{fn} missing conn.transaction()")
        del_src = _func_source_2("api/app/permits/routes.py", "delete_permit")
        self.assertIn("AND status = 'draft'", del_src)

    def test_update_inspection_uses_transaction_and_audit_logs_present(self):
        insp_src = _func_source_2("api/app/permits/workflow_and_inspections.py", "update_inspection")
        self.assertIn("with pool.connection() as conn, conn.transaction():", insp_src)

        for rel, fns in (
            ("api/app/records.py", ("create_record", "update_record", "delete_record", "upload_record_file", "delete_record_file")),
            ("api/app/permits/routes.py", ("update_portal_settings", "create_permit_type", "update_permit_type", "delete_permit_type", "create_permit_use", "update_permit_use", "delete_permit_use")),
            ("api/app/permits/fees_and_renewals.py", ("add_fee_entry", "update_fee_entry", "delete_fee_entry", "calculate_permit_fees")),
            ("api/app/calendar_mod.py", ("create_calendar_event", "update_calendar_event", "delete_calendar_event")),
        ):
            for fn in fns:
                self.assertIn("record_audit(", _func_source_2(rel, fn), f"{rel}:{fn} missing record_audit")

    def test_workflow_step_queries_exclude_non_staff_roles(self):
        src = (ROOT / "api" / "app" / "permits" / "workflow_and_inspections.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(src.count("AND role NOT IN ('applicant', 'read_only')"), 5)

    def test_applicant_survey_not_promoted_to_property_surveys_before_approval(self):
        src = (ROOT / "api" / "app" / "permits" / "documents.py").read_text(encoding="utf-8")
        self.assertIn('permit.get("status") in ("approved", "issued", "closed") and permit.get("parcel_verified")', src)
        self.assertIn("if is_survey_doc and can_promote_survey:", src)

    def test_no_legacy_three_arg_record_audit_calls_in_permits(self):
        for rel in ("api/app/permits/imports_and_contractors.py", "api/app/permits/fees_and_renewals.py"):
            tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "record_audit":
                    self.assertGreaterEqual(len(node.args), 5, f"Legacy 3-arg record_audit in {rel}:{node.lineno}")


class SourceChecks2Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        if "include /etc/nginx/nginx_rate_limits.conf;" in text:
            text = text.replace(
                "include /etc/nginx/nginx_rate_limits.conf;",
                (REPO_ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8"),
            )
        return text

    def test_property_surveys_require_staff_verified_permit_for_parcel_match(self):
        """Non-staff applicants cannot access neighbor surveys via unverified draft/submitted permits."""
        src = self._read("api/app/permits/documents.py")
        self.assertGreaterEqual(
            src.count("status IN ('approved', 'issued', 'closed')"),
            2,
            "Both lookup_property_surveys and download_property_survey must require staff-verified permits for parcel/address matching",
        )

    def test_public_query_params_and_permit_urls_hardened(self):
        """Remaining public search/lookup query params must enforce max_length; permit portal URLs must reject control chars."""
        self.assertIn('q: str = Query("", max_length=120)', self._read("api/app/records.py"))
        self.assertIn('request_number: str = Query("", max_length=64)', self._read("api/app/records.py"))
        self.assertIn('q: str = Query("", max_length=120)', self._read("api/app/blog/public.py"))
        self.assertIn('category: str = Query("", max_length=64)', self._read("api/app/blog/public.py"))
        self.assertIn('q: str = Query("", max_length=120)', self._read("api/app/codification/routes.py"))
        self.assertIn('q: str = Query("", max_length=120)', self._read("api/app/complaints/public.py"))
        self.assertIn('number: str = Query(..., min_length=3, max_length=64)', self._read("api/app/complaints/public.py"))
        self.assertIn('work_order_number: str = Query("", max_length=64)', self._read("api/app/complaints/public.py"))

        permits = self._read("api/app/permits/routes.py")
        self.assertIn('q: str = Query("", max_length=120)', permits)
        self.assertIn('"%5c" in raw_fee.lower()', permits)
        self.assertIn('"%5c" in raw_pay.lower()', permits)


class SourceChecks3Tests(unittest.TestCase):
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

    def test_delete_permit_link_prevents_applicant_prerequisite_bypass(self):
        """Non-managers cannot delete prerequisite ('enables') links, post-draft links, or links to other owners' permits."""
        src = self._func_src("api/app/permits/routes.py", "delete_permit_link")
        self.assertIn('cur["status"] != "draft"', src)
        self.assertIn('(link[3] or "").lower() == "enables"', src)
        self.assertIn("SELECT applicant_user_id FROM permits WHERE id = %s", src)
        self.assertIn("INSERT INTO permit_activity_log", src)

    def test_historical_survey_upload_validates_parcel_before_storage_and_cleans_up(self):
        """upload_historical_survey must verify parcel existence before staged_object and clean up on DB failure."""
        src = self._func_src("api/app/permits/documents.py", "upload_historical_survey")
        exists_idx = src.index("SELECT id FROM permit_parcels WHERE id = %s")
        put_idx = src.index("staged_object(")
        self.assertLess(exists_idx, put_idx, "Parcel existence must be checked before S3 staged_object")
