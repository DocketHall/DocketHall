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

API_ROOT = ROOT / "api"

API_APP = API_ROOT / "app"

REPO_ROOT = REPO

ROOT_2 = REPO

def _parse(rel_path: str) -> ast.Module:
    return ast.parse((ROOT_2 / rel_path).read_text(encoding="utf-8"), filename=rel_path)

def _find_func(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"Function {name!r} not found")

def _depends_names(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    names: set[str] = set()
    defaults = list(fn.args.defaults) + [d for d in fn.args.kw_defaults if d is not None]
    for default in defaults:
        if isinstance(default, ast.Call):
            callee = default.func
            if isinstance(callee, ast.Name) and callee.id == "Depends" and default.args:
                arg0 = default.args[0]
                if isinstance(arg0, ast.Name):
                    names.add(arg0.id)
                elif isinstance(arg0, ast.Attribute):
                    names.add(arg0.attr)
    return names

def _read(rel_path: str) -> str:
    return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

REPO = REPO

REPO_ROOT_2 = REPO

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
    def test_backup_archive_export_and_settings_guards(self):
        src = (API_APP / "backup" / "archive.py").read_text(encoding="utf-8")
        self.assertIn('require_not_demo_mode("Updating backup settings")', src)
        self.assertIn('require_not_demo_mode("Backup export")', src)
        self.assertIn("Depends(require_infra_admin)", src)
        self.assertIn('"X-Content-Type-Options": "nosniff"', src)

    def test_backup_policy_update_requires_infra_admin_and_recent_reauth(self):
        tree = _parse("api/app/backup/offsite_and_demo.py")
        deps = _depends_names(_find_func(tree, "update_backup_policy"))
        self.assertIn("require_infra_admin", deps)
        self.assertIn("require_recent_reauth", deps)

    def test_utility_workspace_and_backup_page_use_api_and_safe_urls(self):
        util_src = _read("web/src/modules/utilities/UtilityBillingWorkspace.jsx")
        self.assertIn("safeHttpUrl(batchResult.pdf_url)", util_src)
        self.assertIn("safeHttpUrl(b.pdf_url)", util_src)
        self.assertIn("api('/api/utilities/import-csv'", util_src)

        bk_src = _read("web/src/core/BackupRestorePage.jsx")
        self.assertIn("safeHttpUrl(chk.route)", bk_src)
        self.assertIn("api('/api/backup/import'", bk_src)

    def test_offsite_backup_inserts_always_encrypt_secret(self) -> None:
        src = (REPO / "api" / "app" / "backup" / "offsite_and_demo.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        insert_calls = 0
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "execute"
                and len(node.args) >= 2
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
                and "INSERT INTO core_integrations" in node.args[0].value
            ):
                insert_calls += 1
                params_node = node.args[1]
                self.assertIsInstance(params_node, ast.Tuple)
                # api_key is the 2nd parameter in (enabled, api_key, config, updated_by)
                api_key_expr = params_node.elts[1]
                self.assertIsInstance(
                    api_key_expr,
                    ast.Call,
                    f"offsite_backup_policy INSERT at line {node.lineno} must wrap api_key in encrypt_secret()",
                )
                self.assertIsInstance(api_key_expr.func, ast.Name)
                self.assertEqual(api_key_expr.func.id, "encrypt_secret")
        self.assertGreaterEqual(insert_calls, 4)

    def test_export_emits_table_checksums(self):
        src, tree = _parse_file("backup/archive.py")
        fn = _find_func(tree, "_build_backup_zip")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("table_checksums", fn_src)
        self.assertIn('"table_checksums": table_checksums', fn_src)
        self.assertIn("hasher.hexdigest()", fn_src)

    def test_import_enforces_table_checksums_and_audits(self):
        src, tree = _parse_file("backup/archive.py")
        fn = _find_func(tree, "import_archive")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn('manifest.get("table_checksums")', fn_src)
        self.assertIn("Archive manifest is missing table_checksums", fn_src)
        self.assertIn("Archive manifest missing checksum for", fn_src)
        self.assertIn("hashlib.sha256(tbl_bytes).hexdigest() != expected_tbl_sha", fn_src)
        self.assertIn('"backup.imported"', fn_src)

    def test_storage_admin_does_not_use_depends_require_not_demo_mode(self):
        src, tree = _parse_file("backup/storage_admin.py")
        self.assertNotIn("Depends(require_not_demo_mode)", src)
        for fn_name in ("delete_storage_object", "purge_orphaned_storage"):
            fn_src = ast.get_source_segment(src, _find_func(tree, fn_name)) or ""
            self.assertIn("require_not_demo_mode(", fn_src)

    def test_storage_orphan_scanner_uses_savepoints_and_narrow_undefined_table_static(self):
        full_src = (REPO_ROOT_3 / "api/app/backup/storage_admin.py").read_text(encoding="utf-8")
        self.assertIn("from psycopg.errors import UndefinedTable", full_src)

        fn_src = _func_source("api/app/backup/storage_admin.py", "_collect_referenced_keys")
        self.assertGreaterEqual(fn_src.count("with conn.transaction():"), 4)
        self.assertGreaterEqual(fn_src.count("except UndefinedTable:"), 4)
        self.assertNotIn("except Exception:", fn_src)

    def test_download_offsite_snapshot_enforces_not_demo_mode(self):
        src = _func_source_2("api/app/backup/offsite_and_demo.py", "download_offsite_snapshot")
        self.assertIn("require_not_demo_mode(", src)
        self.assertLess(src.index("require_not_demo_mode("), src.index("_load_backup_policy("))

    def test_offsite_s3_client_pins_validated_ip(self):
        offsite_src = (REPO_ROOT_3 / "api/app/backup/offsite_and_demo.py").read_text(encoding="utf-8")
        self.assertIn("def _resolve_s3_endpoint_target(", offsite_src)
        self.assertIn("pinned_ip=pinned_ip", offsite_src)

        storage_src = (REPO_ROOT_3 / "api/app/storage.py").read_text(encoding="utf-8")
        self.assertIn("def _pin_botocore_client_to_ip(", storage_src)
        self.assertIn("pinned_ip: str | None = None", storage_src)
        self.assertIn("_pin_botocore_client_to_ip(self._client, pinned_ip)", storage_src)

    def test_import_archive_validates_file_checksums_and_skips_orphan_notifications(self):
        src = _func_source_2("api/app/backup/archive.py", "import_archive")
        self.assertIn("isinstance(raw_file_checksums, dict)", src)
        self.assertIn('"user_notification_resolutions"', src)
        db_loop_idx = src.index("for row in rows:")
        db_loop_src = src[db_loop_idx:]
        self.assertIn("strip_tenant_prefix(v)", db_loop_src)
        self.assertIn("except ValueError as exc:", db_loop_src)

    def test_backup_reauth_and_active_admin_restore_guard(self):
        archive_src = (ROOT / "api" / "app" / "backup" / "archive.py").read_text(encoding="utf-8")
        offsite_src = (ROOT / "api" / "app" / "backup" / "offsite_and_demo.py").read_text(encoding="utf-8")
        storage_src = (ROOT / "api" / "app" / "backup" / "storage_admin.py").read_text(encoding="utf-8")

        self.assertIn('require_not_demo_mode("Backup export")\n    require_recent_reauth(request)', archive_src)
        self.assertIn("Archive users.json must contain at least one active admin user", archive_src)
        self.assertIn("Depends(require_recent_reauth)", offsite_src)
        self.assertIn("if force:\n        require_recent_reauth(request)", storage_src)
        self.assertIn("if not body.dry_run:\n        require_recent_reauth(request)", storage_src)


class SourceChecks2Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def test_backup_policy_requires_infra_admin_and_sanitizes_offsite_errors(self):
        """GET /api/backup/policy must require infra admin and sanitize S3 error messages."""
        src = self._read("api/app/backup/offsite_and_demo.py")
        self.assertIn("def get_backup_policy(_: dict = Depends(require_infra_admin)):", src)
        self.assertNotIn("error_msg=str(exc)", src)
        self.assertIn("Offsite backup failed", src)

    def test_backup_import_uses_bounded_zip_reads(self):
        """Backup import must not call unbounded zf.read()."""
        src = self._read("api/app/backup/archive.py")
        self.assertNotIn("zf.read(", src)
        self.assertIn("_read_zip_member_bounded(", src)
        self.assertIn("MAX_IMPORT_DECOMPRESSED_BYTES", src)


class SourceChecks3Tests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        if "include /etc/nginx/nginx_rate_limits.conf;" in text:
            text = text.replace(
                "include /etc/nginx/nginx_rate_limits.conf;",
                (REPO_ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8"),
            )
        return text

    def test_offsite_snapshot_download_requires_infra_admin_and_key_bounds(self):
        """GET /api/backup/snapshots/download must require require_infra_admin and reject bad keys."""
        src = self._read("api/app/backup/offsite_and_demo.py")
        tree = ast.parse(src)
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "download_offsite_snapshot")
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("Depends(require_infra_admin)", fn_src)
        self.assertIn("max_length=512", fn_src)
        self.assertIn('or "\\\\" in key', fn_src)
