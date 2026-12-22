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

"""Storage."""

from __future__ import annotations

import ast
import io
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app import storage as storage_mod
from app import tenancy as tenancy_mod
from app.auth import require_infra_admin
from app.backup import storage_admin
from app.storage import LocalStorageClient, staged_object
from fastapi import HTTPException

from tests.support.paths import REPO

REPO_ROOT = REPO

ROOT = REPO


TenantStorage = storage_mod.TenantStorage


def test_storage_cleanup_bag_post_commit_delete(monkeypatch):
    from app import storage

    removed: list[tuple[str, str]] = []

    class _FakeStorage:
        def remove_object(self, bucket, key):
            removed.append((bucket, key))

    fake = _FakeStorage()

    # Rollback / exception must NOT delete queued keys
    try:
        with storage.post_commit_delete(storage=fake, bucket="records") as bag:
            bag.add("/a/b.pdf", "c/d.pdf")
            raise RuntimeError("simulated tx failure")
    except RuntimeError:
        pass
    assert removed == []

    # Clean commit deletes all queued keys
    with storage.post_commit_delete(storage=fake, bucket="records") as bag:
        bag.add("/a/b.pdf", "c/d.pdf", None, "")
    assert removed == [("records", "a/b.pdf"), ("records", "c/d.pdf")]


class StorageTests(unittest.TestCase):
    def test_read_object_limited_enforces_cap(self):
        from app.storage import read_object_limited
        from fastapi import HTTPException

        small = io.BytesIO(b"hello")
        self.assertEqual(read_object_limited(small, max_bytes=10), b"hello")

        exact = io.BytesIO(b"a" * 10)
        self.assertEqual(read_object_limited(exact, max_bytes=10), b"a" * 10)

        oversized = io.BytesIO(b"a" * 11)
        with self.assertRaises(HTTPException) as ctx:
            read_object_limited(oversized, max_bytes=10, detail="Too big")
        self.assertEqual(ctx.exception.status_code, 413)
        self.assertEqual(ctx.exception.detail, "Too big")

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

    def test_local_storage_put_object_enforces_length_and_atomic_cleanup(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            client = storage_mod.LocalStorageClient(tmpdir)
            client.put_object("records", "test/cap.bin", io.BytesIO(b"0123456789"), length=4)
            obj = client.get_object("records", "test/cap.bin")
            try:
                self.assertEqual(obj.read(), b"0123")
            finally:
                obj.close()
                obj.release_conn()

            class BrokenReader:
                def read(self, _n=-1):
                    raise OSError("boom")

            with self.assertRaises(OSError):
                client.put_object("records", "test/cap.bin", BrokenReader(), length=10)

            # Existing file is intact and no temp files remain
            obj2 = client.get_object("records", "test/cap.bin")
            try:
                self.assertEqual(obj2.read(), b"0123")
            finally:
                obj2.close()
                obj2.release_conn()
            leftovers = [f for f in os.listdir(os.path.join(tmpdir, "records", "test")) if f.startswith(".tmp-")]
            self.assertEqual(leftovers, [])

    def test_local_storage_bucket_methods_reject_invalid_buckets(self) -> None:
        from app.storage import LocalStorageClient

        parent = "." * 2
        with tempfile.TemporaryDirectory() as tmp:
            client = LocalStorageClient(tmp)
            self.assertFalse(client.bucket_exists("records"))
            client.make_bucket("records")
            self.assertTrue(client.bucket_exists("records"))
            self.assertEqual(client.list_objects("records"), [])

            for bad_bucket in (parent, f"{parent}/sibling", "nested/bucket", "."):
                with self.assertRaises(ValueError):
                    client.bucket_exists(bad_bucket)
                with self.assertRaises(ValueError):
                    client.make_bucket(bad_bucket)
                with self.assertRaises(ValueError):
                    client.list_objects(bad_bucket)

            with self.assertRaises(ValueError):
                client.list_objects("records", prefix=f"{parent}/sibling")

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

    def test_put_get_copy_remove_and_path_safety(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            client = LocalStorageClient(tmpdir)
            client.put_object("records", "agendas/1/test.pdf", io.BytesIO(b"%PDF-1.4"), length=8)

            obj = client.get_object("records", "agendas/1/test.pdf")
            try:
                self.assertEqual(obj.read(), b"%PDF-1.4")
            finally:
                obj.close()
                obj.release_conn()

            client.copy_object(
                "records",
                "agendas/2/copy.pdf",
                SimpleNamespace(bucket_name="records", object_name="agendas/1/test.pdf"),
            )
            obj2 = client.get_object("records", "agendas/2/copy.pdf")
            try:
                self.assertEqual(obj2.read(), b"%PDF-1.4")
            finally:
                obj2.close()
                obj2.release_conn()

            client.remove_object("records", "agendas/1/test.pdf")
            client.remove_object("records", "agendas/1/test.pdf")  # idempotent
            with self.assertRaises(FileNotFoundError):
                client.get_object("records", "agendas/1/test.pdf")

            with self.assertRaises(ValueError):
                client.get_object("records", "../../etc/passwd")

    def test_commits_without_removing_on_success(self):
        storage = MagicMock()
        buf = io.BytesIO(b"hello")
        with staged_object(storage, "bucket", "k/1.txt", buf, length=5, content_type="text/plain") as key:
            self.assertEqual(key, "k/1.txt")
        storage.put_object.assert_called_once_with(
            "bucket", "k/1.txt", buf, length=5, content_type="text/plain"
        )
        storage.remove_object.assert_not_called()

    def test_removes_object_on_exception_and_reraises(self):
        storage = MagicMock()
        buf = io.BytesIO(b"hello")
        with self.assertRaises(RuntimeError):
            with staged_object(storage, "bucket", "k/2.txt", buf, length=5, content_type="text/plain"):
                raise RuntimeError("db insert failed")
        storage.remove_object.assert_called_once_with("bucket", "k/2.txt")

    def test_reraises_original_exception_even_if_cleanup_fails(self):
        storage = MagicMock()
        storage.remove_object.side_effect = OSError("storage down")
        with self.assertRaisesRegex(RuntimeError, "db insert failed"):
            with staged_object(storage, "bucket", "k/3.txt", io.BytesIO(b"x"), length=1):
                raise RuntimeError("db insert failed")
        storage.remove_object.assert_called_once_with("bucket", "k/3.txt")


class Storage2Tests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.raw = storage_mod.LocalStorageClient(self._tmp.name)
        self.ts = TenantStorage(self.raw)

    def tearDown(self):
        self._tmp.cleanup()

    def test_non_default_tenant_auto_prefixes_and_is_idempotent(self):
        with tenancy_mod.tenant_context("oakdale", "tenant_oakdale"):
            self.ts.put_object("records", "codification/images/1/a.png", io.BytesIO(b"png-bytes"), length=9)
            # Stored under tenants/oakdale/ in the underlying backend
            raw_obj = self.raw.get_object("records", "tenants/oakdale/codification/images/1/a.png")
            self.assertEqual(raw_obj.read(), b"png-bytes")
            raw_obj.close()

            # Reading via either unprefixed or already-prefixed key works idempotently
            o1 = self.ts.get_object("records", "codification/images/1/a.png")
            self.assertEqual(o1.read(), b"png-bytes")
            o1.close()
            o2 = self.ts.get_object("records", "tenants/oakdale/codification/images/1/a.png")
            self.assertEqual(o2.read(), b"png-bytes")
            o2.close()

            # Listing with relative or empty prefix returns only oakdale's keys
            listed = [o.object_name for o in self.ts.list_objects("records", prefix="codification/")]
            self.assertEqual(listed, ["tenants/oakdale/codification/images/1/a.png"])

            # Copy stays scoped within oakdale
            self.ts.copy_object(
                "records",
                "codification/images/1/b.png",
                SimpleNamespace(bucket_name="records", object_name="codification/images/1/a.png"),
            )
            o3 = self.ts.get_object("records", "codification/images/1/b.png")
            self.assertEqual(o3.read(), b"png-bytes")
            o3.close()

            # Remove works via relative key
            self.ts.remove_object("records", "codification/images/1/b.png")
            with self.assertRaises(FileNotFoundError):
                self.ts.get_object("records", "codification/images/1/b.png")

    def test_cross_tenant_access_is_blocked(self):
        with tenancy_mod.tenant_context("riverview", "tenant_riverview"):
            self.ts.put_object("records", "docs/secret.pdf", io.BytesIO(b"riverview-secret"), length=16)

        # Another tenant cannot read, write, list, copy, or delete riverview's objects
        with tenancy_mod.tenant_context("oakdale", "tenant_oakdale"):
            with self.assertRaises(PermissionError):
                self.ts.get_object("records", "tenants/riverview/docs/secret.pdf")
            with self.assertRaises(PermissionError):
                self.ts.put_object("records", "tenants/riverview/docs/pwn.pdf", io.BytesIO(b"x"), length=1)
            with self.assertRaises(PermissionError):
                self.ts.remove_object("records", "tenants/riverview/docs/secret.pdf")
            with self.assertRaises(PermissionError):
                self.ts.list_objects("records", prefix="tenants/riverview/")
            with self.assertRaises(PermissionError):
                self.ts.copy_object(
                    "records",
                    "docs/stolen.pdf",
                    SimpleNamespace(bucket_name="records", object_name="tenants/riverview/docs/secret.pdf"),
                )
            # Empty-prefix listing for oakdale never leaks riverview's objects
            self.assertEqual(self.ts.list_objects("records", prefix=""), [])

        # Default tenant also cannot access or list non-default tenant objects
        with tenancy_mod.tenant_context("default", "public"):
            self.ts.put_object("records", "docs/default.pdf", io.BytesIO(b"default-doc"), length=11)
            with self.assertRaises(PermissionError):
                self.ts.get_object("records", "tenants/riverview/docs/secret.pdf")
            with self.assertRaises(PermissionError):
                self.ts.list_objects("records", prefix="tenants/riverview/")
            default_listed = [o.object_name for o in self.ts.list_objects("records", prefix="")]
            self.assertEqual(default_listed, ["docs/default.pdf"])
