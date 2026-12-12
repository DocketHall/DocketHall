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

"""Unit tests for TenantStorage automatic tenant key scoping and cross-tenant isolation."""

import importlib.util
import io
import sys
import tempfile
import types
import unittest
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent


def _load_storage_module():
    """Load api/app/storage.py with either real app.tenancy or a minimal offline stub."""
    api_dir = str(ROOT / "api")
    if api_dir not in sys.path:
        sys.path.insert(0, api_dir)
    try:
        import app.storage as storage_mod
        import app.tenancy as tenancy_mod
        return storage_mod, tenancy_mod
    except ImportError:
        # Host Python without fastapi: load storage.py standalone with a faithful tenancy stub.
        slug_var: ContextVar[str] = ContextVar("test_tenant_slug", default="default")

        def get_current_tenant_slug() -> str:
            return slug_var.get()

        def tenant_object_key(key: str) -> str:
            clean = (key or "").lstrip("/")
            if not clean:
                return ""
            slug = get_current_tenant_slug()
            if slug == "default":
                return clean
            prefix = f"tenants/{slug}/"
            return clean if clean.startswith(prefix) else f"{prefix}{clean}"

        @contextmanager
        def tenant_context(slug: str, schema: str):
            tok = slug_var.set(slug)
            try:
                yield
            finally:
                slug_var.reset(tok)

        pkg = types.ModuleType("app")
        pkg.__path__ = [str(ROOT / "api" / "app")]
        tenancy_stub = types.ModuleType("app.tenancy")
        tenancy_stub.get_current_tenant_slug = get_current_tenant_slug
        tenancy_stub.tenant_object_key = tenant_object_key
        tenancy_stub.tenant_context = tenant_context
        sys.modules.setdefault("app", pkg)
        sys.modules["app.tenancy"] = tenancy_stub

        spec = importlib.util.spec_from_file_location("app.storage", ROOT / "api" / "app" / "storage.py")
        storage_mod = importlib.util.module_from_spec(spec)
        sys.modules["app.storage"] = storage_mod
        spec.loader.exec_module(storage_mod)
        return storage_mod, tenancy_stub


storage_mod, tenancy_mod = _load_storage_module()
LocalStorageClient = storage_mod.LocalStorageClient
TenantStorage = storage_mod.TenantStorage


class TenantStorageTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.raw = LocalStorageClient(self._tmp.name)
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


if __name__ == "__main__":
    unittest.main()
