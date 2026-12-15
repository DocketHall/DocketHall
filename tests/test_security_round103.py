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

"""Regression tests for Round 103 security & reliability hardening."""
import io
import os
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "api"))

try:
    from app import storage as storage_mod
    from app import audit as audit_mod
    from app import db as db_mod

    HAS_DEPS = True
except ImportError:
    HAS_DEPS = False


@unittest.skipUnless(HAS_DEPS, "API dependencies not installed")
class Round103HardeningTest(unittest.TestCase):
    def test_boto_s3_client_rejects_empty_credentials_without_iam_role(self):
        with patch.dict(os.environ, {"S3_USE_IAM_ROLE": ""}, clear=False):
            with self.assertRaises(RuntimeError):
                storage_mod.BotoS3StorageClient("http://seaweedfs:8333", access_key="", secret_key="secret")
            with self.assertRaises(RuntimeError):
                storage_mod.BotoS3StorageClient("http://seaweedfs:8333", access_key="key", secret_key="")

    def test_boto_s3_client_omits_static_keys_when_iam_role_enabled(self):
        with patch.dict(os.environ, {"S3_USE_IAM_ROLE": "true"}, clear=False):
            with patch.object(storage_mod.boto3, "client", return_value=MagicMock()) as mock_client:
                storage_mod.BotoS3StorageClient("http://seaweedfs:8333", access_key="", secret_key="")
                mock_client.assert_called_once()
                _, kwargs = mock_client.call_args
                self.assertNotIn("aws_access_key_id", kwargs)
                self.assertNotIn("aws_secret_access_key", kwargs)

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

    def test_record_audit_logs_warning_on_failure(self):
        broken_conn = MagicMock()
        broken_conn.execute.side_effect = RuntimeError("db error")
        with patch.object(audit_mod.logger, "warning") as mock_warn:
            audit_mod.record_audit("admin", "test.action", "item", "1", "summary", conn=broken_conn)
            mock_warn.assert_called_once()
            self.assertIn("audit insert failed", mock_warn.call_args[0][0])

    def test_tenant_pool_closes_conn_when_search_path_reset_fails(self):
        fake_conn = MagicMock()
        fake_conn.autocommit = True

        def _exec(stmt, *args, **kwargs):
            if "SET search_path TO public" in str(stmt):
                raise RuntimeError("connection broken")

        fake_conn.execute.side_effect = _exec

        fake_cm = MagicMock()
        fake_cm.__enter__.return_value = fake_conn
        fake_cm.__exit__.return_value = False

        with patch.object(db_mod, "_raw_pool", return_value=MagicMock(connection=MagicMock(return_value=fake_cm))):
            with patch.object(db_mod, "get_current_tenant_schema", return_value="tenant_a"):
                with patch.object(db_mod.logger, "warning") as mock_warn:
                    with db_mod.pool.connection() as conn:
                        self.assertIs(conn, fake_conn)
                    fake_conn.close.assert_called_once()
                    mock_warn.assert_called_once()


if __name__ == "__main__":
    unittest.main()
