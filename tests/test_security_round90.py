"""Regression tests for Round 90 backup & storage security hardening."""
from __future__ import annotations

import hashlib
import io
import json
import pathlib
import sys
import unittest
import zipfile
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.app.auth import require_infra_admin  # noqa: E402
from api.app.backup import archive, offsite_and_demo, storage_admin  # noqa: E402


class _FakeResult:
    def __init__(self, rows=None):
        self._rows = list(rows or [])

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class _FakeConn:
    def __init__(self, responses=None):
        self._responses = list(responses or [])
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((str(query), params))
        if self._responses:
            return _FakeResult(self._responses.pop(0))
        return _FakeResult([])

    @contextmanager
    def transaction(self):
        yield


class SecurityRound90Tests(unittest.TestCase):
    def test_import_archive_disables_imported_webhooks_and_integrations(self):
        buf = io.BytesIO()
        wh_rows = [{"id": 1, "name": "Hook", "target_url": "http://127.0.0.1:9000/hook", "secret": "s", "events": ["*"], "enabled": True, "created_by": "admin", "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z"}]
        int_rows = [{"provider": "offsite_backup_policy", "enabled": True, "api_key": "", "project_id": "", "config": {"s3_endpoint": "http://169.254.169.254"}, "validated_at": None, "last_status": "", "updated_by": "admin", "updated_at": "2026-01-01T00:00:00Z"}]
        wh_bytes = json.dumps(wh_rows).encode()
        int_bytes = json.dumps(int_rows).encode()
        manifest = {
            "schema_version": 1,
            "checksums": {
                "data/outbound_webhooks.json": hashlib.sha256(wh_bytes).hexdigest(),
                "data/core_integrations.json": hashlib.sha256(int_bytes).hexdigest(),
            },
        }
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("manifest.json", json.dumps(manifest))
            zf.writestr("data/outbound_webhooks.json", wh_bytes)
            zf.writestr("data/core_integrations.json", int_bytes)
        buf.seek(0)

        conn = _FakeConn([])

        @contextmanager
        def _fake_conn_ctx():
            yield conn

        fake_pool = type("_FakePool", (), {"connection": staticmethod(_fake_conn_ctx)})()
        with (
            patch.object(archive, "pool", fake_pool),
            patch.object(archive, "record_audit"),
            patch.object(archive, "_storage", return_value=MagicMock()),
            patch.object(archive, "_bucket", return_value="bkt"),
        ):
            res = archive.import_archive(buf.getvalue(), {"username": "admin"}, replace_existing=True, include_users=False)

        self.assertTrue(res["ok"])
        inserts = [(q, p) for q, p in conn.executed if "INSERT INTO" in q]
        int_insert = [p for q, p in inserts if '"core_integrations"' in q][0]
        wh_insert = [p for q, p in inserts if '"outbound_webhooks"' in q][0]
        # enabled is index 1 in core_integrations and index 5 in outbound_webhooks
        self.assertFalse(int_insert[1])
        self.assertFalse(wh_insert[5])

    def test_build_backup_zip_enforces_bidirectional_tenant_key_guard(self):
        fake_obj = MagicMock()
        fake_storage = MagicMock()
        fake_storage.get_object.return_value = fake_obj
        fake_storage.list_objects.return_value = []

        conn = MagicMock()
        with (
            patch.object(archive, "get_current_tenant_slug", return_value="oakdale"),
            patch.object(archive, "_storage", return_value=fake_storage),
            patch.object(archive, "_bucket", return_value="bkt"),
            patch.object(archive, "_export_schema_tables", return_value=([("agenda_documents", ["id", "object_key"], set(), True)], set())),
            patch.object(archive, "_fetch_table_rows", return_value=(
                [
                    {"id": 1, "object_key": "tenants/oakdale/agendas/a.pdf"},
                    {"id": 2, "object_key": "tenants/other/secret.pdf"},
                    {"id": 3, "object_key": "agendas/unprefixed.pdf"},
                    {"id": 4, "object_key": "tenants/oakdale/../other/escape.pdf"},
                    {"id": 5, "object_key": "tenants/oakdale/bad\\key.pdf"},
                ],
                ["tenants/oakdale/agendas/a.pdf", "tenants/other/secret.pdf", "agendas/unprefixed.pdf", "tenants/oakdale/../other/escape.pdf", "tenants/oakdale/bad\\key.pdf"],
            )),
            patch("api.app.storage.read_object_limited", return_value=b"%PDF-1.4"),
        ):
            zip_bytes, _counts, warnings, _skipped = archive._build_backup_zip(conn, include_users=False, include_files=True)

        fake_storage.get_object.assert_called_once_with("bkt", "tenants/oakdale/agendas/a.pdf")
        self.assertEqual(len(warnings), 4)
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            names = zf.namelist()
        self.assertIn("files/tenants/oakdale/agendas/a.pdf", names)
        self.assertNotIn("files/tenants/other/secret.pdf", names)

    def test_offsite_local_s3_forces_platform_bucket_and_rejects_blank_s3_compatible_endpoint(self):
        fake_storage = MagicMock()
        with (
            patch.object(offsite_and_demo, "_storage", return_value=fake_storage),
            patch.object(offsite_and_demo, "_bucket", return_value="platform-bucket"),
            patch.object(offsite_and_demo, "get_current_tenant_slug", return_value="oakdale"),
        ):
            client, bucket, prefix = offsite_and_demo._get_offsite_s3_client(
                {"target_type": "local_s3", "s3_bucket": "other-bucket", "s3_prefix": "backups/"},
                "",
            )
            self.assertIs(client, fake_storage)
            self.assertEqual(bucket, "platform-bucket")
            self.assertEqual(prefix, "backups/oakdale/")

            with self.assertRaises(ValueError):
                offsite_and_demo._get_offsite_s3_client(
                    {"target_type": "s3_compatible", "s3_endpoint": "", "s3_bucket": "ext-bucket"},
                    "secret",
                )

    def test_purge_orphaned_storage_rejects_zero_grace_hours_when_not_dry_run(self):
        req = MagicMock()
        with (
            patch.object(storage_admin, "require_not_demo_mode"),
            self.assertRaises(HTTPException) as ctx,
        ):
            storage_admin.purge_orphaned_storage(
                storage_admin.PurgeOrphansIn(grace_hours=0, dry_run=False),
                req,
                {"username": "admin"},
            )
        self.assertEqual(ctx.exception.status_code, 400)

    def test_list_storage_objects_requires_infra_admin(self):
        route = next(r for r in storage_admin.router.routes if getattr(r, "path", "") == "/storage")
        deps = [d.call for d in route.dependant.dependencies]
        self.assertIn(require_infra_admin, deps)


if __name__ == "__main__":
    unittest.main()
