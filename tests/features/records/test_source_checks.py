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

REPO_ROOT = REPO

ROOT = REPO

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

def _func_source(rel_path: str, func_name: str) -> str:
    src = (REPO_ROOT_3 / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            return ast.get_source_segment(src, node) or ""
    raise AssertionError(f"{func_name} not found in {rel_path}")

ROOT_2 = REPO


class SourceChecksTests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        return (REPO_ROOT / rel_path).read_text(encoding="utf-8")

    def test_public_notices_enforce_publish_at_expires_at_and_deadline_at(self):
        """Public notices list, attachment download, and respond must enforce publish_at, expires_at, and deadline_at."""
        src = self._read("api/app/notices.py")
        self.assertIn('sql.SQL("publish_at <= now()")', src)
        self.assertIn("WHERE id = %s AND is_published = TRUE AND publish_at <= now()", src)
        self.assertIn("AND (expires_at IS NULL OR expires_at >= %s)", src)
        self.assertIn("(notice_id, city_today(conn))", src)
        self.assertIn("The response deadline for this posting has passed", src)


class SourceChecks2Tests(unittest.TestCase):
    def test_notice_upload_validates_ole2_magic_bytes(self) -> None:
        notices_src = (ROOT / "api" / "app" / "notices.py").read_text(encoding="utf-8")
        self.assertIn("validate_document_upload(", notices_src)
        storage_src = (ROOT / "api" / "app" / "storage.py").read_text(encoding="utf-8")
        self.assertIn('(".doc", ".xls")', storage_src)
        self.assertIn("xd0", storage_src)

    def test_public_record_download_rate_limited(self):
        src, tree = _parse_file("rate_limit.py")
        fn_src = ast.get_source_segment(src, _find_func(tree, "match_rate_limit_rule")) or ""
        self.assertIn("/api/records/public/files/", fn_src)

    def test_records_date_validation_and_fail_closed_static(self):
        vis_src = _func_source("api/app/records.py", "_is_publicly_visible")
        self.assertIn("except ValueError:", vis_src)
        self.assertIn("return False", vis_src)

        create_src = _func_source("api/app/records.py", "create_record")
        self.assertIn('_validate_optional_iso_date(body.effective_date, "effective_date")', create_src)
        self.assertIn('_validate_optional_iso_date(body.expiration_date, "expiration_date")', create_src)

        update_src = _func_source("api/app/records.py", "update_record")
        self.assertIn('_validate_optional_iso_date(body.effective_date, "effective_date")', update_src)
        self.assertIn('_validate_optional_iso_date(body.expiration_date, "expiration_date")', update_src)

    def test_delete_record_file_removes_storage_outside_db_conn(self):
        src = _func_source("api/app/records.py", "delete_record_file")
        self.assertIn("conn.transaction()", src)
        self.assertIn("record_audit(", src)
        self.assertLess(src.index("rec = _get_record_or_404"), src.index("_remove_storage_objects([row[0]])"))

    def test_notices_audit_calls_use_five_arg_signature(self):
        notices_src = (ROOT_2 / "api" / "app" / "notices.py").read_text(encoding="utf-8")
        self.assertEqual(notices_src.count('"city_notices"'), 5)
