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

"""Audit log."""

from __future__ import annotations

import ast
import re
import unittest
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

from app import audit as audit_mod

from tests.support.paths import REPO

REPO_ROOT = REPO

APP_ROOT = REPO_ROOT / "api" / "app"

def _parse_file(rel_path: str) -> tuple[str, ast.Module]:
    path = APP_ROOT / rel_path
    src = path.read_text(encoding="utf-8")
    return src, ast.parse(src, filename=str(path))


def test_login_records_auth_login_in_audit_log(admin_client):
    audit_res = admin_client.get("/api/audit", params={"target_type": "user", "q": "auth.login"})
    assert audit_res.status_code == 200
    items = audit_res.json().get("items", [])
    assert any(it.get("action") == "auth.login" for it in items)


class AuditLogTests(unittest.TestCase):
    def test_record_audit_logs_warning_on_failure(self):
        broken_conn = MagicMock()
        broken_conn.execute.side_effect = RuntimeError("db error")
        with patch.object(audit_mod.logger, "warning") as mock_warn:
            audit_mod.record_audit("admin", "test.action", "item", "1", "summary", conn=broken_conn)
            mock_warn.assert_called_once()
            self.assertIn("audit insert failed", mock_warn.call_args[0][0])

    def test_audit_normalization_behavior(self):
        src, tree = _parse_file("audit.py")
        # Extract _AUDIT_TARGET_TYPE_RE and record_audit into an isolated namespace with a fake DB connection
        ns: dict = {"re": re}
        executed: list[tuple[str, tuple]] = []

        class _FakeConn:
            def execute(self, query, params):
                executed.append((query, params))

        class _FakePool:
            def connection(self):
                class _Ctx:
                    def __enter__(self_inner):
                        return _FakeConn()

                    def __exit__(self_inner, *exc):
                        return False

                return _Ctx()

        ns["pool"] = _FakePool()
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name) and t.id == "_TARGET_TYPE_RE":
                        exec(compile(ast.Module(body=[node], type_ignores=[]), "audit.py", "exec"), ns)
            elif isinstance(node, ast.FunctionDef) and node.name == "record_audit":
                exec(compile(ast.Module(body=[node], type_ignores=[]), "audit.py", "exec"), ns)

        record_audit = ns["record_audit"]

        # Legacy 3-arg call with free-form summary text in target_type
        record_audit("admin", "integrations.webhook_create", "Created webhook My Hook")
        self.assertEqual(len(executed), 1)
        _, params = executed[-1]
        actor, action, target_type, target_id, summary = params
        self.assertEqual(actor, "admin")
        self.assertEqual(action, "integrations.webhook_create")
        self.assertEqual(target_type, "integrations")
        self.assertEqual(target_id, "")
        self.assertEqual(summary, "Created webhook My Hook")

        # Proper 5-arg call stays intact
        record_audit("admin", "backup.imported", "backup", "archive", "Restored backup")
        _, params2 = executed[-1]
        self.assertEqual(params2, ("admin", "backup.imported", "backup", "archive", "Restored backup"))

        # 3-arg call with a short identifier-like target_type (no spaces) is preserved as target_type
        record_audit("admin", "system.ping", "health_check")
        _, params3 = executed[-1]
        self.assertEqual(params3, ("admin", "system.ping", "health_check", "", ""))

    def test_integrations_backup_and_subscriptions_emit_audit_events(self):
        from app import integrations, subscriptions
        from app.backup import archive

        class _SimpleConn:
            def __init__(self, row=None):
                self._row = row

            @contextmanager
            def transaction(self):
                yield self

            def execute(self, q, params=None):
                res = MagicMock()
                res.fetchone.return_value = self._row
                return res

        @contextmanager
        def _pool_of(conn):
            yield conn

        audit_calls = []
        with patch.object(integrations, "require_not_demo_mode"), patch.object(
            integrations.pool, "connection", side_effect=lambda: _pool_of(_SimpleConn(None))
        ), patch.object(integrations, "record_audit", side_effect=lambda *a, **kw: audit_calls.append(a)):
            integrations.delete_google_cloud_config({"username": "admin"})
            integrations.delete_email_config({"username": "admin"})
            integrations.delete_print_mail_config({"username": "admin"})
        actions = [c[1] for c in audit_calls]
        self.assertEqual(
            actions,
            [
                "integrations.google_cloud_deleted",
                "integrations.email_deleted",
                "integrations.print_mail_deleted",
            ],
        )

        backup_audits = []
        with patch.object(archive, "require_not_demo_mode"), patch.object(
            archive.pool, "connection", side_effect=lambda: _pool_of(_SimpleConn((7, None)))
        ), patch.object(archive, "record_audit", side_effect=lambda *a, **kw: backup_audits.append(a)):
            archive.update_backup_settings(archive.BackupSettingsIn(reminder_days=7), {"username": "admin"})
        self.assertEqual(len(backup_audits), 1)
        self.assertEqual(backup_audits[0][1], "backup.settings_updated")

        sub_audits = []
        with patch.object(subscriptions, "require_not_demo_mode"), patch.object(
            subscriptions.pool, "connection", side_effect=lambda: _pool_of(_SimpleConn((4, "a@example.com", "agendas")))
        ), patch.object(subscriptions, "record_audit", side_effect=lambda *a, **kw: sub_audits.append(a)):
            subscriptions.delete_subscriber(4, {"username": "clerk"})
        self.assertEqual(len(sub_audits), 1)
        self.assertEqual(sub_audits[0][1], "subscription.deleted")
