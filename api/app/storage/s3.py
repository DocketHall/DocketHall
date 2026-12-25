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

"""Files in S3-compatible storage."""
from __future__ import annotations

from contextlib import suppress
import socket
from types import SimpleNamespace

from ..env import settings as env_settings


class S3ObjectResponse:
    """File-like wrapper around boto3's StreamingBody."""

    def __init__(self, body, size: int | None = None):
        self._body = body
        self.size = size

    def read(self, amt: int = -1) -> bytes:
        return self._body.read() if amt is None or amt < 0 else self._body.read(amt)

    def stream(self, amt: int = 32 * 1024):
        yield from self._body.iter_chunks(chunk_size=amt)

    def close(self) -> None:
        self._body.close()

    def release_conn(self) -> None:
        pass


def _pin_botocore_client_to_ip(boto_client, pinned_ip: str) -> None:
    """Pin a boto3 S3 client's urllib3 PoolManager sockets to a pre-validated IP (prevents DNS rebinding)."""
    # Imported here: slow to load.
    from urllib3 import connection as u3_conn
    from urllib3 import connectionpool as u3_pool

    manager = getattr(getattr(getattr(boto_client, "_endpoint", None), "http_session", None), "_manager", None)
    if manager is None or not hasattr(manager, "pool_classes_by_scheme"):
        # Connecting anyway would skip the address check this exists for.
        raise RuntimeError("This botocore version does not support connecting to a checked address")

    class _PinnedHTTPConnection(u3_conn.HTTPConnection):
        def _new_conn(self):
            return socket.create_connection((pinned_ip, self.port), self.timeout, self.source_address)

    class _PinnedHTTPSConnection(u3_conn.HTTPSConnection):
        def _new_conn(self):
            return socket.create_connection((pinned_ip, self.port), self.timeout, self.source_address)

    class _PinnedHTTPConnectionPool(u3_pool.HTTPConnectionPool):
        ConnectionCls = _PinnedHTTPConnection

    class _PinnedHTTPSConnectionPool(u3_pool.HTTPSConnectionPool):
        ConnectionCls = _PinnedHTTPSConnection

    manager.pool_classes_by_scheme = {
        "http": _PinnedHTTPConnectionPool,
        "https": _PinnedHTTPSConnectionPool,
    }


class BotoS3StorageClient:
    """S3-compatible storage client backed by boto3 (SeaweedFS, AWS S3, R2, B2, etc.)."""

    def __init__(
        self,
        endpoint: str,
        *,
        access_key: str = "",
        secret_key: str = "",
        secure: bool = False,
        assume_bucket_exists: bool = False,
        pinned_ip: str | None = None,
    ):
        # Imported here: slow to load.
        import boto3  # type: ignore[import-untyped]  # ships no type information
        from botocore.client import Config  # type: ignore[import-untyped]  # ships no type information
        from botocore.exceptions import ClientError  # type: ignore[import-untyped]  # ships no type information

        self._ClientError = ClientError
        self._assume_bucket_exists = assume_bucket_exists
        ep = endpoint.strip()
        if not ep.startswith(("http://", "https://")):
            ep = f"{'https' if secure else 'http'}://{ep}"
        use_iam_role = env_settings.s3_use_iam_role
        client_kwargs = {
            "endpoint_url": ep,
            "region_name": env_settings.s3_region,
            "config": Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
            ),
        }
        if not use_iam_role:
            if not access_key or not secret_key:
                raise RuntimeError(
                    "S3_ACCESS_KEY and S3_SECRET_KEY must be configured when S3_USE_IAM_ROLE is not enabled"
                )
            client_kwargs["aws_access_key_id"] = access_key
            client_kwargs["aws_secret_access_key"] = secret_key
        self._client = boto3.client("s3", **client_kwargs)
        if pinned_ip:
            _pin_botocore_client_to_ip(self._client, pinned_ip)
        self._ensured_buckets: set[str] = set()

    def bucket_exists(self, bucket_name: str) -> bool:
        try:
            self._client.head_bucket(Bucket=bucket_name)
            return True
        except self._ClientError:
            return False

    def make_bucket(self, bucket_name: str) -> None:
        try:
            self._client.create_bucket(Bucket=bucket_name)
        except self._ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code not in ("BucketAlreadyOwnedByYou", "BucketAlreadyExists"):
                raise
        self._ensured_buckets.add(bucket_name)

    def _ensure_bucket(self, bucket_name: str) -> None:
        if bucket_name not in self._ensured_buckets:
            if not self.bucket_exists(bucket_name):
                try:
                    self.make_bucket(bucket_name)
                except self._ClientError as exc:
                    code = exc.response.get("Error", {}).get("Code", "")
                    if not self._assume_bucket_exists or code not in ("AccessDenied", "Forbidden", "403"):
                        raise
            self._ensured_buckets.add(bucket_name)

    def list_objects(self, bucket_name: str, prefix: str = "", recursive: bool = True):
        paginator = self._client.get_paginator("list_objects_v2")
        kwargs = {"Bucket": bucket_name, "Prefix": prefix or ""}
        if not recursive:
            kwargs["Delimiter"] = "/"
        out = []
        for page in paginator.paginate(**kwargs):
            for obj in page.get("Contents", []) or []:
                out.append(SimpleNamespace(
                    object_name=obj["Key"],
                    size=obj.get("Size", 0),
                    last_modified=obj.get("LastModified"),
                ))
        return out

    def put_object(self, bucket_name: str, object_name: str, data, length: int = -1, content_type: str = "application/octet-stream"):  # noqa: ARG002 - the storage interface passes length; boto3 reads to the end
        self._ensure_bucket(bucket_name)
        if hasattr(data, "seek"):
            with suppress(OSError, ValueError):
                data.seek(0)
        self._client.put_object(
            Bucket=bucket_name,
            Key=object_name,
            Body=data,
            ContentType=content_type or "application/octet-stream",
        )

    def get_object(self, bucket_name: str, object_name: str) -> S3ObjectResponse:
        resp = self._client.get_object(Bucket=bucket_name, Key=object_name)
        return S3ObjectResponse(resp["Body"], resp.get("ContentLength"))

    def remove_object(self, bucket_name: str, object_name: str) -> None:
        self._client.delete_object(Bucket=bucket_name, Key=object_name)

    def copy_object(self, bucket_name: str, object_name: str, source) -> None:
        self._ensure_bucket(bucket_name)
        src_bucket = getattr(source, "bucket_name", bucket_name)
        src_key = getattr(source, "object_name", "")
        self._client.copy_object(
            Bucket=bucket_name,
            Key=object_name,
            CopySource={"Bucket": src_bucket, "Key": src_key},
        )
