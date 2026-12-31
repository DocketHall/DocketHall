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

import io
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from app import storage as storage_mod
from app import tenancy as tenancy_mod
from app.auth.sessions import require_infra_admin
from app.backup import storage_admin
from app.storage import LocalStorageClient, staged_object
from fastapi import HTTPException

TenantStorage = storage_mod.TenantStorage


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

    def test_an_upload_is_read_up_to_its_limit_and_no_further(self):
        import asyncio

        from fastapi import UploadFile

        from app.storage.file_types import UploadKind
        from app.storage.reading import read_upload, read_upload_now

        kind = UploadKind(".txt", max_bytes=10)
        for read in (lambda file: asyncio.run(read_upload(file, kind)), lambda file: read_upload_now(file, kind)):
            self.assertEqual(read(UploadFile(io.BytesIO(b"a" * 10))), b"a" * 10)
            for size, status in ((11, 413), (0, 400)):
                with self.assertRaises(HTTPException) as ctx:
                    read(UploadFile(io.BytesIO(b"a" * size)))
                self.assertEqual((ctx.exception.status_code, ctx.exception.detail[0]["loc"]), (status, ["body", "file"]))
            much = io.BytesIO(b"a" * 99)
            with self.assertRaises(HTTPException):
                read(UploadFile(much))
            self.assertEqual(much.tell(), 11)

    def test_a_stored_file_at_its_limit_is_sent_and_one_over_it_is_not(self):
        obj = MagicMock(size=10)
        storage_mod.StoredFile(obj, 10, "Too big")
        obj.close.assert_not_called()

        obj = MagicMock(size=11)
        with self.assertRaises(HTTPException) as ctx:
            storage_mod.StoredFile(obj, 10, "Too big")
        self.assertEqual((ctx.exception.status_code, ctx.exception.detail), (413, "Too big"))
        obj.close.assert_called_once()

    def test_a_download_says_its_length_only_when_storage_knows_it(self):
        def headers(size):
            stored = storage_mod.StoredFile(MagicMock(size=size), None, "")
            return storage_mod.StoredFileResponse(stored, media_type="application/pdf", headers={}).headers

        self.assertEqual(headers(5)["content-length"], "5")
        self.assertNotIn("content-length", headers(None))

    def test_a_bucket_that_links_out_of_the_store_is_refused(self):
        with tempfile.TemporaryDirectory() as store, tempfile.TemporaryDirectory() as outside:
            client = LocalStorageClient(store)
            os.symlink(outside, os.path.join(store, "linked"))
            with self.assertRaises(ValueError):
                client.list_objects("linked")
            with self.assertRaises(ValueError):
                client.put_object("linked", "file.pdf", io.BytesIO(b"x"), length=1)
            self.assertEqual(os.listdir(outside), [])

    def test_s3_storage_needs_both_keys_unless_the_server_has_its_own_role(self):
        with patch.dict(os.environ, {"S3_USE_IAM_ROLE": "false"}):
            for keys in ({}, {"access_key": "a"}, {"secret_key": "b"}):
                with self.assertRaisesRegex(RuntimeError, "S3_ACCESS_KEY and S3_SECRET_KEY"):
                    storage_mod.BotoS3StorageClient("storage.invalid", **keys)

    def test_s3_refusal_to_make_a_bucket_is_accepted_only_where_the_bucket_is_assumed_to_exist(self):
        def client_refused_with(code, *, assume):
            client = storage_mod.BotoS3StorageClient(
                "storage.invalid", access_key="a", secret_key="b", assume_bucket_exists=assume
            )
            error = client._ClientError({"Error": {"Code": code}}, "CreateBucket")
            client._client = MagicMock()
            client._client.head_bucket.side_effect = error
            client._client.create_bucket.side_effect = error
            return client

        with patch.dict(os.environ, {"S3_USE_IAM_ROLE": "false"}):
            allowed = client_refused_with("AccessDenied", assume=True)
            allowed.put_object("records", "a.pdf", io.BytesIO(b"x"))
            allowed._client.put_object.assert_called_once()

            for code, assume in (("AccessDenied", False), ("InternalError", True)):
                refused = client_refused_with(code, assume=assume)
                with self.assertRaises(refused._ClientError):
                    refused.put_object("records", "a.pdf", io.BytesIO(b"x"))
                refused._client.put_object.assert_not_called()

    def test_s3_connects_to_the_address_that_was_checked(self):
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        asked_for = []

        class Answer(BaseHTTPRequestHandler):
            def do_HEAD(self):
                asked_for.append(self.headers["Host"])
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Answer)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            host = f"storage.invalid:{server.server_port}"  # a name that no lookup can find
            with patch.dict(os.environ, {"S3_USE_IAM_ROLE": "false"}):
                client = storage_mod.BotoS3StorageClient(
                    f"http://{host}", access_key="a", secret_key="b", pinned_ip="127.0.0.1"
                )
                self.assertTrue(client.bucket_exists("records"))
            self.assertEqual(asked_for, [host])
        finally:
            server.shutdown()
            server.server_close()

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
        from app.registry.tool_helpers import read_storage_object_limited

        class _FakeObj:
            def __init__(self, payload: bytes):
                self._buf = io.BytesIO(payload)

            def read(self, amt: int = -1) -> bytes:
                return self._buf.read(amt)

        self.assertEqual(read_storage_object_limited(_FakeObj(b"hello"), max_bytes=16), b"hello")
        self.assertEqual(read_storage_object_limited(_FakeObj(b"x" * 16), max_bytes=16), b"x" * 16)
        with self.assertRaises(ValueError):
            read_storage_object_limited(_FakeObj(b"x" * 17), max_bytes=16)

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


def test_asking_an_s3_file_for_no_bytes_gives_none():
    stored_file = storage_mod.S3ObjectResponse(io.BytesIO(b"abc"))
    assert (stored_file.read(0), stored_file.read()) == (b"", b"abc")


def test_an_s3_file_is_read_in_the_amounts_asked_for():
    stored_file = storage_mod.S3ObjectResponse(io.BytesIO(b"abc"))
    assert (stored_file.read(2), stored_file.read(None)) == (b"ab", b"c")


@pytest.mark.parametrize("manager", [None, SimpleNamespace()])
def test_a_client_that_cannot_be_held_to_a_checked_address_is_not_used(manager):
    from app.storage.s3 import _pin_botocore_client_to_ip

    client = SimpleNamespace(_endpoint=SimpleNamespace(http_session=SimpleNamespace(_manager=manager)))
    with pytest.raises(RuntimeError, match="checked address"):
        _pin_botocore_client_to_ip(client, "203.0.113.5")


class _UnsizedObject:
    """Storage that does not say how large a file is."""

    def read(self, amt):
        return b"a" * 4

    def stream(self, amt):
        yield b"b" * 4


@pytest.mark.parametrize("limit", [8, None])
def test_a_file_of_unsaid_size_is_sent_up_to_its_limit(limit):
    stored_file = storage_mod.StoredFile(_UnsizedObject(), limit, "too large")
    assert b"".join(stored_file.chunks()) == b"aaaabbbb"


def test_a_file_of_unsaid_size_is_cut_off_past_its_limit():
    stored_file = storage_mod.StoredFile(_UnsizedObject(), 7, "too large")
    with pytest.raises(RuntimeError):
        list(stored_file.chunks())


class _NoSuchKey(Exception):
    response = {"Error": {"Code": "NoSuchKey"}}


@pytest.mark.parametrize(("fault", "not_found"), [
    (_NoSuchKey("gone"), True), (RuntimeError("storage is down"), False),
])
def test_only_a_missing_file_is_reported_as_not_found(monkeypatch, fault, not_found):
    def fail(*_):
        raise fault

    monkeypatch.setattr(storage_mod, "get_storage_client", lambda: SimpleNamespace(get_object=fail))
    with pytest.raises(HTTPException if not_found else RuntimeError):
        storage_mod.get_object_or_404("records", "a.pdf")


def test_names_with_spaces_are_stored(tmp_path):
    local = LocalStorageClient(str(tmp_path))
    local.put_object("city records", "water bill.txt", io.BytesIO(b"abc"))
    assert local.get_object("city records", "water bill.txt").read() == b"abc"


def test_an_upload_of_no_length_stores_an_empty_file(tmp_path):
    local = LocalStorageClient(str(tmp_path))
    local.put_object("records", "a.txt", io.BytesIO(b"abc"), length=0)
    assert local.get_object("records", "a.txt").read() == b""


def test_a_file_needs_a_name():
    with pytest.raises(ValueError, match="required"):
        TenantStorage._scope_key("")


def test_failed_removal_queue_respects_backoff_and_scopes_each_key(api_client):
    from app.db import pool
    from app.storage import removals

    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO storage_removals (object_key, next_attempt_at) VALUES "
            "('default/a.pdf', now() - interval '1 minute'), "
            "('default/b.pdf', now() - interval '1 minute')"
        )
        removals.put_off(conn, "default/b.pdf", "OSError: busy")
        assert removals.due(conn, 10) == ["default/a.pdf"]
        a_row = conn.execute(
            "SELECT attempts, last_error FROM storage_removals WHERE object_key = 'default/a.pdf'"
        ).fetchone()
        b_row = conn.execute(
            "SELECT attempts, last_error FROM storage_removals WHERE object_key = 'default/b.pdf'"
        ).fetchone()
        assert (a_row["attempts"], a_row["last_error"]) == (0, "")
        assert (b_row["attempts"], b_row["last_error"]) == (1, "OSError: busy")

        removals.forget(conn, ["default/a.pdf"])
        remaining = [r["object_key"] for r in removals.waiting(conn, 10)]
        assert remaining == ["default/b.pdf"]
