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

"""Offsite."""

from __future__ import annotations

import ast
import os
import unittest
from unittest import mock
from unittest.mock import MagicMock, patch

from app import storage as storage_mod
from app.backup import offsite_and_demo
from app.backup import offsite_and_demo as offsite_mod

from tests.support.paths import REPO

REPO_ROOT = REPO


class OffsiteTests(unittest.TestCase):
    def _read(self, rel_path: str) -> str:
        text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        if "include /etc/nginx/nginx_rate_limits.conf;" in text:
            text = text.replace(
                "include /etc/nginx/nginx_rate_limits.conf;",
                (REPO_ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8"),
            )
        return text

    def test_offsite_s3_client_revalidates_endpoint_at_connect_time(self):
        """_get_offsite_s3_client must call _resolve_s3_endpoint_target before instantiating the client."""
        src = self._read("api/app/backup/offsite_and_demo.py")
        tree = ast.parse(src)
        fn = next(
            n for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "_get_offsite_s3_client"
        )
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("_resolve_s3_endpoint_target(", fn_src)


class Offsite2Tests(unittest.TestCase):
    def test_s3_endpoint_validator_blocks_internal_hosts(self):
        from app.backup.offsite_and_demo import _validate_s3_endpoint

        with mock.patch.dict(os.environ, {"ALLOW_PRIVATE_S3_ENDPOINT": "false"}, clear=False):
            for bad in ("http://localhost:9000", "ftp://s3.example.com", "http://" + "10.0.0.5:9000"):
                with self.assertRaises(ValueError):
                    _validate_s3_endpoint(bad)

    def test_boto_s3_client_rejects_empty_credentials_without_iam_role(self):
        with patch.dict(os.environ, {"S3_USE_IAM_ROLE": ""}, clear=False):
            with self.assertRaises(RuntimeError):
                storage_mod.BotoS3StorageClient("http://seaweedfs:8333", access_key="", secret_key="secret")
            with self.assertRaises(RuntimeError):
                storage_mod.BotoS3StorageClient("http://seaweedfs:8333", access_key="key", secret_key="")

    def test_boto_s3_client_omits_static_keys_when_iam_role_enabled(self):
        with patch.dict(os.environ, {"S3_USE_IAM_ROLE": "true"}, clear=False):
            with patch("boto3.client", return_value=MagicMock()) as mock_client:
                storage_mod.BotoS3StorageClient("http://seaweedfs:8333", access_key="", secret_key="")
                mock_client.assert_called_once()
                _, kwargs = mock_client.call_args
                self.assertNotIn("aws_access_key_id", kwargs)
                self.assertNotIn("aws_secret_access_key", kwargs)

    def test_s3_endpoint_dns_failure_raises(self) -> None:
        with (
            patch.dict(os.environ, {"ALLOW_PRIVATE_S3_ENDPOINT": "true"}, clear=False),
            patch("socket.getaddrinfo", side_effect=OSError("dns failed")),
        ):
            with self.assertRaises(ValueError):
                offsite_mod._resolve_s3_endpoint_target("https://unresolvable.internal:9000")

    def test_offsite_s3_endpoint_requires_https_by_default(self) -> None:
        import socket

        from app.backup.offsite_and_demo import _validate_s3_endpoint

        public_addr = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        with (
            mock.patch.dict(os.environ, {"ALLOW_PRIVATE_S3_ENDPOINT": "false"}, clear=False),
            mock.patch("app.external_search.socket.getaddrinfo", return_value=public_addr),
        ):
            with self.assertRaises(ValueError):
                _validate_s3_endpoint("http://s3.example.com", require_https=True)

            res = _validate_s3_endpoint("https://s3.example.com", require_https=True)
            self.assertEqual(res, "https://s3.example.com")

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
