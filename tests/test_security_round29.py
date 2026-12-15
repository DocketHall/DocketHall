# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Round 29 security hardening regression tests."""

from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT / "api") not in sys.path:
    sys.path.insert(0, str(ROOT / "api"))


class TestRound29LocalStorageRuntime(unittest.TestCase):
    """Runtime tests for LocalStorageClient bucket path validation."""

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


class TestRound29SecurityStaticTests(unittest.TestCase):
    """Static guards verifying Round 29 fixes remain in place."""

    def test_sso_email_fallback_guards_existing_sso_subject(self) -> None:
        src = (ROOT / "api" / "app" / "sso.py").read_text(encoding="utf-8")
        self.assertIn("AND (sso_subject = '' OR sso_subject IS NULL)", src)
        self.assertGreaterEqual(src.count("AND (sso_subject = '' OR sso_subject IS NULL)"), 2)

    def test_stored_pdf_ocr_routes_are_sync_threadpool_and_semaphore_guarded(self) -> None:
        src = (ROOT / "api" / "app" / "pdf_remediate.py").read_text(encoding="utf-8")
        self.assertIn("def remediate_stored_pdf(", src)
        self.assertIn("def stored_pdf_accessible_html(", src)
        self.assertNotIn("async def remediate_stored_pdf(", src)
        self.assertNotIn("async def stored_pdf_accessible_html(", src)
        self.assertGreaterEqual(src.count("_PDF_OCR_SEMAPHORE.acquire(blocking=False)"), 4)

    def test_delete_subscriber_enforces_not_demo_mode(self) -> None:
        src = (ROOT / "api" / "app" / "subscriptions.py").read_text(encoding="utf-8")
        idx = src.index("def delete_subscriber(")
        block = src[idx : idx + 220]
        self.assertIn("require_not_demo_mode(", block)

    def test_notice_upload_validates_ole2_magic_bytes(self) -> None:
        notices_src = (ROOT / "api" / "app" / "notices.py").read_text(encoding="utf-8")
        self.assertIn("validate_document_upload(", notices_src)
        storage_src = (ROOT / "api" / "app" / "storage.py").read_text(encoding="utf-8")
        self.assertIn('(".doc", ".xls")', storage_src)
        self.assertIn("xd0", storage_src)

    def test_webhooks_require_https_and_emit_timestamped_signature_v2(self) -> None:
        src = (ROOT / "api" / "app" / "webhooks.py").read_text(encoding="utf-8")
        self.assertIn("ALLOW_INSECURE_HTTP_WEBHOOKS", src)
        self.assertIn("X-DocketHall-Timestamp", src)
        self.assertIn("X-DocketHall-Signature-V2", src)

    def test_print_mail_config_enforces_https_and_vendor_hosts(self) -> None:
        src = (ROOT / "api" / "app" / "integrations.py").read_text(encoding="utf-8")
        self.assertIn("Print & Mail API URL must use https://", src)
        self.assertIn("api.lob.com", src)
        self.assertIn("api.postgrid.com", src)


try:
    import fastapi  # noqa: F401
    import psycopg  # noqa: F401
    from fastapi import HTTPException

    _HAS_API_DEPS = True
except Exception:
    HTTPException = Exception  # type: ignore[assignment,misc]
    _HAS_API_DEPS = False


@unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
class TestRound29SecurityRuntimeTests(unittest.TestCase):
    def test_backup_s3_bucket_and_prefix_validators(self) -> None:
        from app.backup.offsite_and_demo import _validate_s3_bucket, _validate_s3_prefix

        parent = "." * 2
        self.assertEqual(_validate_s3_bucket(""), "")
        self.assertEqual(_validate_s3_bucket("city-backups-01"), "city-backups-01")
        for bad in (f"{parent}/sibling", "nested/bucket", f"bad{parent}bucket", "x"):
            with self.assertRaises(ValueError):
                _validate_s3_bucket(bad)

        self.assertEqual(_validate_s3_prefix("backups/prod/"), "backups/prod/")
        for bad in (f"{parent}/sibling", f"backups/{parent}/other"):
            with self.assertRaises(ValueError):
                _validate_s3_prefix(bad)

    def test_delete_subscriber_blocked_in_demo_mode(self) -> None:
        import os
        from unittest import mock
        from app.subscriptions import delete_subscriber

        with mock.patch.dict(os.environ, {"DEMO_MODE": "true"}, clear=False):
            with self.assertRaises(HTTPException) as ctx:
                delete_subscriber(1, user={"username": "admin"})
            self.assertEqual(ctx.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
