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

COMPLIANCE_PY = REPO_ROOT / "api" / "app" / "permits" / "compliance.py"

def _func_source(path: Path, func_name: str) -> str:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            seg = ast.get_source_segment(src, node)
            if seg is not None:
                return seg
    raise AssertionError(f"Function {func_name} not found in {path}")

ROOT = REPO

def _func_block(src: str, def_prefix: str, length: int = 900) -> str:
    idx = src.index(def_prefix)
    return src[idx : idx + length]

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

def _class_source(rel_path: str, class_name: str) -> str:
    src = (REPO_ROOT_3 / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            return ast.get_source_segment(src, node) or ""
    raise AssertionError(f"{class_name} not found in {rel_path}")

def _func_source_2(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT_3 / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return ast.get_source_segment(src, node) or ""
    raise AssertionError(f"{func_name} not found in {rel_path}")


class SourceChecksTests(unittest.TestCase):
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

    def test_contractor_self_coi_upload_has_rate_limit_cap_and_email_throttle(self):
        """Contractor self-service COI uploads must be rate-limited, capped, and throttle staff emails."""
        rl_src = self._read("api/app/rate_limit.py")
        self.assertIn('"/api/permits/contractors/mine/coi"', rl_src)

        coi_src = self._func_src("api/app/permits/imports_and_contractors.py", "upload_my_contractor_coi")
        self.assertIn("MAX_SELF_CONTRACTOR_DOCS", coi_src)
        self.assertIn('"contractor_coi_email"', coi_src)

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


class SourceChecks2Tests(unittest.TestCase):
    def test_permit_import_templates_have_hardening_headers_and_coi_delete_matches_category(self):
        for fn_name in (
            "download_parcel_import_template",
            "download_contractor_import_template",
            "download_permit_import_template",
        ):
            fn_src = _function_source("api/app/permits/imports_and_contractors.py", fn_name)
            self.assertIn('"X-Content-Type-Options": "nosniff"', fn_src, fn_name)
            self.assertIn('"Cache-Control": "private, no-store"', fn_src, fn_name)

        coi_src = _function_source("api/app/permits/imports_and_contractors.py", "delete_contractor_coi")
        self.assertIn("doc_category IN ('COI', 'Certificate of Insurance')", coi_src)

    def test_compliance_certificate_uses_tenant_base_url(self):
        fn = _func_source(COMPLIANCE_PY, "get_compliance_certificate_pdf")
        self.assertIn("resolve_tenant_base_url", fn)
        self.assertNotIn("APP_BASE_URL", fn)

    def test_contractor_and_records_uploads_validate_document_type(self) -> None:
        contractors = (ROOT / "api" / "app" / "permits" / "imports_and_contractors.py").read_text(
            encoding="utf-8"
        )
        coi_block = _func_block(contractors, "async def _store_contractor_coi_doc(", 900)
        self.assertIn("validate_document_upload(orig_name, data)", coi_block)
        self.assertNotIn("file.content_type", coi_block)

        records = (ROOT / "api" / "app" / "records.py").read_text(encoding="utf-8")
        foia_block = _func_block(records, "async def upload_foia_fulfillment_file(", 1200)
        self.assertIn(
            "validate_document_upload(orig_name, raw, allowed_exts=ALLOWED_RECORDS_DOCUMENT_EXTS)",
            foia_block,
        )
        self.assertNotIn("file.content_type", foia_block)

        repo_block = _func_block(records, "async def upload_record_file(", 1200)
        self.assertIn(
            "validate_document_upload(orig_name, raw, allowed_exts=ALLOWED_RECORDS_DOCUMENT_EXTS)",
            repo_block,
        )
        self.assertNotIn("file.content_type", repo_block)

    def test_record_compliance_inspection_uses_the_rest_function(self):
        src, tree = _parse_file("ai_assistant/rest_actions.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "_record_compliance_inspection")) or ""
        self.assertIn("record_compliance_inspection(", fn_src)

    def test_contractor_models_validate_email_static(self):
        for cls_name in (
            "ContractorIn",
            "ContractorSelfRegisterIn",
            "ContractorSelfPatchIn",
            "ContractorPatch",
        ):
            src = _class_source("api/app/permits/models.py", cls_name)
            self.assertIn('field_validator("email")', src, f"{cls_name} missing email validator")
            self.assertIn("validate_optional_email", src, f"{cls_name} not using validate_optional_email")

    def test_contractor_self_service_locking_cap_and_storage_cleanup_static(self):
        find_src = _func_source_2("api/app/permits/imports_and_contractors.py", "_find_user_contractor_row")
        self.assertIn("for_update: bool = False", find_src)
        self.assertIn("FOR UPDATE", find_src)

        upd_src = _func_source_2("api/app/permits/imports_and_contractors.py", "update_my_contractor_profile")
        self.assertIn("_find_user_contractor_row(conn, user, for_update=True)", upd_src)

        coi_src = _func_source_2("api/app/permits/imports_and_contractors.py", "upload_my_contractor_coi")
        self.assertIn("max_docs=MAX_SELF_CONTRACTOR_DOCS", coi_src)
        self.assertIn("set_pending_status=True", coi_src)
        self.assertIn("reject_suspended=True", coi_src)
        self.assertNotIn("UPDATE contractor_licenses SET status = 'pending'", coi_src)

        store_src = _func_source_2("api/app/permits/imports_and_contractors.py", "_store_contractor_coi_doc")
        self.assertIn("SELECT status FROM contractor_licenses WHERE id = %s FOR UPDATE", store_src)
        self.assertIn("reject_suspended", store_src)
        self.assertIn("max_docs", store_src)
        self.assertIn("set_pending_status", store_src)
        self.assertIn("staged_object(", store_src)

    def test_workflow_caps_renewal_dedup_and_watchers_audit(self):
        wf_src = (ROOT / "api" / "app" / "permits" / "workflow_and_inspections.py").read_text(encoding="utf-8")
        self.assertIn("_MAX_INSPECTIONS_PER_PERMIT", wf_src)
        self.assertIn("_MAX_MESSAGES_PER_PERMIT", wf_src)
        self.assertIn("WHERE renewed_from_id = %s AND status NOT IN ('closed', 'withdrawn', 'expired', 'denied')", wf_src)
        self.assertIn('"permits.watchers_updated"', wf_src)

    def test_complaints_gated_by_module_and_permission_in_compliance_and_reports(self):
        comp_src = (ROOT / "api" / "app" / "permits" / "compliance.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(comp_src.count('is_module_enabled("complaints") and has_permission(user, "complaints.manage")'), 2)

        rep_src = (ROOT / "api" / "app" / "permits" / "reports.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(rep_src.count('is_module_enabled("complaints") and has_permission(user, "complaints.manage")'), 2)

    def test_compliance_record_audit_structured_and_reports_csv_headers(self):
        tree = ast.parse((ROOT / "api" / "app" / "permits" / "compliance.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "record_audit":
                self.assertGreaterEqual(len(node.args), 5, f"Legacy 3-arg record_audit at line {node.lineno}")

        rep_src = (ROOT / "api" / "app" / "permits" / "reports.py").read_text(encoding="utf-8")
        self.assertEqual(rep_src.count('"X-Content-Type-Options": "nosniff"'), 7)
        self.assertEqual(rep_src.count('"Cache-Control": "private, no-store"'), 7)
