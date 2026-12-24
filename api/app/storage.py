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

"""Object storage client: SeaweedFS/S3 via boto3 (default) or local filesystem (STORAGE_BACKEND=local)."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager, suppress
from datetime import datetime, UTC
import logging
import os
import shutil
import tempfile
from types import SimpleNamespace
import socket
from .env import settings as env_settings
from . import tenancy
from .tenancy import tenant_object_key
from .db import read_secret
from fastapi import HTTPException, UploadFile
from fastapi.responses import StreamingResponse

logger = logging.getLogger(__name__)


class LocalObjectResponse:
    """File-like wrapper matching the S3 streaming response interface (.read/.stream/.close/.release_conn)."""

    def __init__(self, file_obj):
        self._f = file_obj
        self.size = os.fstat(file_obj.fileno()).st_size

    def read(self, amt: int = -1) -> bytes:
        return self._f.read(amt)

    def stream(self, amt: int = 32 * 1024):
        while True:
            chunk = self._f.read(amt)
            if not chunk:
                break
            yield chunk

    def close(self) -> None:
        self._f.close()

    def release_conn(self) -> None:
        pass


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


def _validate_safe_object_path(raw: str, *, allow_empty: bool = False) -> str:
    s = raw or ""
    if any(ord(c) < 32 for c in s) or "\\" in s:
        raise ValueError(f"Unsafe storage path: {raw!r}")
    clean = s.lstrip("/")
    if not clean:
        if allow_empty:
            return ""
        raise ValueError("object_name is required")
    if any(part == ".." for part in clean.split("/")):
        raise ValueError(f"Unsafe storage path: {raw!r}")
    return clean


class LocalStorageClient:
    """Drop-in local filesystem replacement for S3 when external object storage is disabled."""

    def __init__(self, base_dir: str):
        self.base_dir = os.path.realpath(base_dir)
        os.makedirs(self.base_dir, exist_ok=True)

    def _resolve_bucket(self, bucket: str) -> str:
        clean_bucket = (bucket or "records").strip().strip("/")
        if (
            not clean_bucket
            or "/" in clean_bucket
            or "\\" in clean_bucket
            or clean_bucket in (".", "..")
            or any(ord(c) < 32 or c == "\x7f" for c in clean_bucket)
        ):
            raise ValueError(f"Unsafe storage bucket: {bucket!r}")
        bucket_root = os.path.realpath(os.path.join(self.base_dir, clean_bucket))
        base_prefix = self.base_dir.rstrip(os.sep) + os.sep
        if not bucket_root.startswith(base_prefix):
            raise ValueError(f"Unsafe storage bucket: {bucket!r}")
        return bucket_root

    def _resolve(self, bucket: str, object_name: str) -> str:
        bucket_root = self._resolve_bucket(bucket)
        clean_key = _validate_safe_object_path(object_name)
        target = os.path.realpath(os.path.join(bucket_root, clean_key))
        bucket_prefix = bucket_root.rstrip(os.sep) + os.sep
        if not target.startswith(bucket_prefix):
            raise ValueError(f"Unsafe storage path: {object_name!r}")
        return target

    def bucket_exists(self, bucket_name: str) -> bool:
        root = self._resolve_bucket(bucket_name)
        return os.path.isdir(root)

    def make_bucket(self, bucket_name: str) -> None:
        root = self._resolve_bucket(bucket_name)
        os.makedirs(root, exist_ok=True)

    def list_objects(self, bucket_name: str, prefix: str = "", recursive: bool = True):
        root = self._resolve_bucket(bucket_name)
        if not os.path.isdir(root):
            return []
        norm_prefix = _validate_safe_object_path(prefix, allow_empty=True)
        out = []
        for dirpath, _, filenames in os.walk(root):
            for fname in filenames:
                if fname.startswith(".tmp-"):
                    continue
                full = os.path.join(dirpath, fname)
                rel = os.path.relpath(full, root).replace(os.sep, "/")
                if norm_prefix and not rel.startswith(norm_prefix):
                    continue
                try:
                    st = os.stat(full)
                except FileNotFoundError:
                    continue
                out.append(SimpleNamespace(
                    object_name=rel,
                    size=st.st_size,
                    last_modified=datetime.fromtimestamp(st.st_mtime, tz=UTC),
                ))
            if not recursive:
                break
        return out

    def put_object(self, bucket_name: str, object_name: str, data, length: int = -1, content_type: str = "application/octet-stream"):  # noqa: ARG002
        path = self._resolve(bucket_name, object_name)
        parent_dir = os.path.dirname(path)
        os.makedirs(parent_dir, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(prefix=".tmp-", dir=parent_dir)
        try:
            with os.fdopen(fd, "wb") as out:
                if length is not None and length >= 0:
                    remaining = int(length)
                    while remaining > 0:
                        chunk = data.read(min(65536, remaining))
                        if not chunk:
                            break
                        out.write(chunk)
                        remaining -= len(chunk)
                else:
                    shutil.copyfileobj(data, out)
                out.flush()
            os.replace(tmp_path, path)
        except Exception:
            with suppress(OSError):
                os.unlink(tmp_path)
            raise

    def get_object(self, bucket_name: str, object_name: str) -> LocalObjectResponse:
        path = self._resolve(bucket_name, object_name)
        return LocalObjectResponse(open(path, "rb"))

    def remove_object(self, bucket_name: str, object_name: str) -> None:
        path = self._resolve(bucket_name, object_name)
        with suppress(FileNotFoundError):
            os.unlink(path)

    def copy_object(self, bucket_name: str, object_name: str, source) -> None:
        src_bucket = getattr(source, "bucket_name", bucket_name)
        src_key = getattr(source, "object_name", "")
        src_path = self._resolve(src_bucket, src_key)
        dst_path = self._resolve(bucket_name, object_name)
        os.makedirs(os.path.dirname(dst_path), exist_ok=True)
        shutil.copyfile(src_path, dst_path)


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
        # boto3 and botocore ship no type information.
        import boto3  # type: ignore[import-untyped]
        from botocore.client import Config  # type: ignore[import-untyped]
        from botocore.exceptions import ClientError  # type: ignore[import-untyped]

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

    def put_object(self, bucket_name: str, object_name: str, data, length: int = -1, content_type: str = "application/octet-stream"):  # noqa: ARG002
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


class TenantStorage:
    """Tenant-isolating wrapper around an object storage client.

    Automatically prefixes object keys and listing prefixes with
    ``tenants/<slug>/`` for non-default tenants (idempotently) and blocks
    cross-tenant key/prefix access across ``put_object``, ``get_object``,
    ``remove_object``, ``list_objects``, and ``copy_object``.
    """

    def __init__(self, inner):
        self._inner = inner

    @property
    def raw(self):
        return self._inner

    @staticmethod
    def _scope_key(object_name: str) -> str:
        clean = _validate_safe_object_path(object_name)

        slug = tenancy.get_current_tenant_slug()
        if clean.startswith("tenants/"):
            parts = clean.split("/", 2)
            target_slug = parts[1] if len(parts) > 1 else ""
            if slug == "default" or target_slug != slug:
                raise PermissionError(
                    f"Cross-tenant storage access denied for key {object_name!r} in tenant {slug!r}"
                )
        return tenant_object_key(clean)

    @staticmethod
    def _scope_prefix(prefix: str) -> str:
        clean = _validate_safe_object_path(prefix, allow_empty=True)
        slug = tenancy.get_current_tenant_slug()
        if slug == "default":
            if clean.startswith("tenants/"):
                raise PermissionError(
                    f"Cross-tenant storage listing denied for prefix {prefix!r} in tenant 'default'"
                )
            return clean
        expected = f"tenants/{slug}/"
        if clean.startswith("tenants/"):
            if not clean.startswith(expected):
                raise PermissionError(
                    f"Cross-tenant storage listing denied for prefix {prefix!r} in tenant {slug!r}"
                )
            return clean
        return f"{expected}{clean}"

    def bucket_exists(self, bucket_name: str) -> bool:
        return self._inner.bucket_exists(bucket_name)

    def make_bucket(self, bucket_name: str) -> None:
        self._inner.make_bucket(bucket_name)

    def list_objects(self, bucket_name: str, prefix: str = "", recursive: bool = True):
        scoped_prefix = self._scope_prefix(prefix)
        items = self._inner.list_objects(bucket_name, prefix=scoped_prefix, recursive=recursive)
        if tenancy.get_current_tenant_slug() == "default":
            return [
                obj for obj in items
                if not (getattr(obj, "object_name", "") or "").lstrip("/").startswith("tenants/")
            ]
        return items

    def put_object(
        self,
        bucket_name: str,
        object_name: str,
        data,
        length: int = -1,
        content_type: str = "application/octet-stream",
    ):
        scoped_key = self._scope_key(object_name)
        return self._inner.put_object(
            bucket_name, scoped_key, data, length=length, content_type=content_type
        )

    def get_object(self, bucket_name: str, object_name: str):
        scoped_key = self._scope_key(object_name)
        return self._inner.get_object(bucket_name, scoped_key)

    def remove_object(self, bucket_name: str, object_name: str) -> None:
        scoped_key = self._scope_key(object_name)
        return self._inner.remove_object(bucket_name, scoped_key)

    def copy_object(self, bucket_name: str, object_name: str, source) -> None:
        src_bucket = getattr(source, "bucket_name", bucket_name)
        src_key = self._scope_key(getattr(source, "object_name", ""))
        dst_key = self._scope_key(object_name)
        scoped_source = SimpleNamespace(bucket_name=src_bucket, object_name=src_key)
        return self._inner.copy_object(bucket_name, dst_key, scoped_source)


_storage_client: LocalStorageClient | BotoS3StorageClient | None = None


def get_raw_storage_client():
    """Return the underlying unwrapped storage backend client."""
    global _storage_client
    if _storage_client is None:
        backend = env_settings.storage_backend.strip().lower()
        endpoint = (env_settings.s3_endpoint or "seaweedfs:8333").strip()
        if backend == "local" or not endpoint:
            _storage_client = LocalStorageClient(
                "/data/records" if env_settings.local_records_dir is None else env_settings.local_records_dir
            )
        else:
            secure = env_settings.s3_secure
            access_key = read_secret("S3_ACCESS_KEY_FILE", "S3_ACCESS_KEY")
            secret_key = read_secret("S3_SECRET_KEY_FILE", "S3_SECRET_KEY")
            _storage_client = BotoS3StorageClient(
                endpoint,
                access_key=access_key,
                secret_key=secret_key,
                secure=secure,
            )
    return _storage_client


def get_storage_client() -> TenantStorage:
    """Return a tenant-scoped object storage client."""
    return TenantStorage(get_raw_storage_client())


def document_storage():
    return get_storage_client()


def document_bucket() -> str:
    return env_settings.s3_bucket or "records"


def remove_storage_objects(keys: list[str]) -> None:
    if not keys:
        return
    client = document_storage()
    bucket = document_bucket()
    for key in keys:
        if not key:
            continue
        try:
            client.remove_object(bucket, key)
        except Exception:
            logger.warning("Failed removing storage object", exc_info=True)


async def read_upload_limited(file: UploadFile, max_bytes: int, limit_label: str) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"Uploaded file exceeds {limit_label} limit",
            )
        chunks.append(chunk)
    return b"".join(chunks)


DEFAULT_MAX_OBJECT_READ_BYTES = 100 * 1024 * 1024


def read_object_limited(
    obj,
    max_bytes: int = DEFAULT_MAX_OBJECT_READ_BYTES,
    *,
    detail: str = "Stored file exceeds maximum readable size",
) -> bytes:
    """Read at most max_bytes from a storage object response or raise HTTP 413."""

    data = obj.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail=detail)
    return data


def get_object_or_404(bucket_name: str, object_name: str, *, detail: str = "File not found in storage"):
    """Fetch an object from storage or raise HTTP 404 if the key is missing."""

    try:
        return get_storage_client().get_object(bucket_name, object_name)
    except (PermissionError, ValueError) as exc:
        raise HTTPException(status_code=404, detail=detail) from exc
    except Exception as exc:
        resp = getattr(exc, "response", None)
        err_code = ((resp or {}).get("Error") or {}).get("Code") if isinstance(resp, dict) else ""
        if (
            isinstance(exc, FileNotFoundError)
            or err_code in ("NoSuchKey", "404", "NotFound")
            or "NoSuchKey" in type(exc).__name__
            or "NoSuchKey" in str(exc)
        ):
            raise HTTPException(status_code=404, detail=detail) from exc
        raise


class StoredFile:
    """A stored file that is open for sending. ``head`` is its start, enough to tell what kind of file it is."""

    def __init__(self, obj, max_bytes: int | None, too_large: str):
        self._obj = obj
        self._max_bytes = max_bytes
        self.size: int | None = getattr(obj, "size", None)
        try:
            if max_bytes is not None and self.size is not None and self.size > max_bytes:
                raise HTTPException(status_code=413, detail=too_large)
            self.head: bytes = obj.read(4096)
        except BaseException:
            self.close()
            raise

    def chunks(self) -> Iterator[bytes]:
        sent = len(self.head)
        yield self.head
        for chunk in self._obj.stream(65536):
            sent += len(chunk)
            if self._max_bytes is not None and sent > self._max_bytes:
                raise RuntimeError("Stored file is larger than its limit")  # Only when storage did not say its size.
            yield chunk

    def close(self) -> None:
        self._obj.close()
        self._obj.release_conn()


def open_stored_file(
    object_name: str,
    max_bytes: int | None = DEFAULT_MAX_OBJECT_READ_BYTES,
    *,
    missing: str = "File not found in storage",
    too_large: str = "Stored file exceeds maximum readable size",
) -> StoredFile:
    """Open a stored file to send with ``StoredFileResponse``. Answers 404 if it is missing and 413 if it is too large."""
    return StoredFile(get_object_or_404(document_bucket(), object_name, detail=missing), max_bytes, too_large)


class StoredFileResponse(StreamingResponse):
    """Sends a stored file in pieces, so that slow downloads of large files do not fill the memory.

    The file is closed when it has been sent, and when the reader leaves before that.
    """

    def __init__(self, stored: StoredFile, *, media_type: str, headers: dict[str, str]):
        length = {} if stored.size is None else {"Content-Length": str(stored.size)}
        super().__init__(stored.chunks(), media_type=media_type, headers={**headers, **length})
        self._stored = stored

    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._stored.close()


_ACTIVE_TEXT_MARKERS = (
    b"<html",
    b"<!doctype",
    b"<script",
    b"<svg",
    b"<?xml",
    b"<iframe",
    b"<object",
    b"<embed",
    b"<body",
)


def safe_inline_media_type(data: bytes, declared_ctype: str) -> tuple[str, str]:
    """Verify magic bytes before allowing inline rendering of uploaded files.

    Returns ``(media_type, content_disposition)`` where ``content_disposition``
    is ``"inline"`` only when the leading bytes match the declared safe type,
    and falls back to ``("application/octet-stream", "attachment")`` otherwise.
    """
    raw_ctype = (declared_ctype or "application/octet-stream").split(";")[0].strip().lower()
    if raw_ctype == "application/pdf" and data.startswith(b"%PDF-"):
        return ("application/pdf", "inline")
    if raw_ctype == "image/png" and data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ("image/png", "inline")
    if raw_ctype == "image/jpeg" and data.startswith(b"\xff\xd8\xff"):
        return ("image/jpeg", "inline")
    if raw_ctype == "image/gif" and data.startswith((b"GIF87a", b"GIF89a")):
        return ("image/gif", "inline")
    if raw_ctype == "image/webp" and len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ("image/webp", "inline")
    if raw_ctype == "text/plain":
        head = data[:4096]
        if b"\x00" not in head:
            low = head.lower()
            if not any(m in low for m in _ACTIVE_TEXT_MARKERS):
                return ("text/plain; charset=utf-8", "inline")
    return ("application/octet-stream", "attachment")


ALLOWED_DOCUMENT_EXTS: frozenset[str] = frozenset({
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".txt",
    ".csv",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".heic",
})

ALLOWED_PERMIT_DOCUMENT_EXTS: frozenset[str] = ALLOWED_DOCUMENT_EXTS | frozenset({
    ".dwg",
    ".dxf",
})

ALLOWED_RECORDS_DOCUMENT_EXTS: frozenset[str] = ALLOWED_DOCUMENT_EXTS | frozenset({
    ".zip",
})

_CANONICAL_EXT_MIME: dict[str, str] = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".txt": "text/plain",
    ".csv": "text/csv",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".heic": "image/heic",
    ".dwg": "application/acad",
    ".dxf": "application/dxf",
    ".zip": "application/zip",
}


def validate_document_upload(  # noqa: C901, PLR0912
    filename: str,
    raw: bytes,
    *,
    allowed_exts: frozenset[str] | set[str] | None = None,
) -> str:
    """Validate uploaded document extension and leading magic bytes.

    Returns a canonical MIME type derived from the verified extension, or raises
    HTTP 400 if the file extension is disallowed or magic bytes do not match.
    """

    exts = allowed_exts if allowed_exts is not None else ALLOWED_DOCUMENT_EXTS
    ext = os.path.splitext(os.path.basename(filename or ""))[1].lower()
    if not ext or ext not in exts:
        raise HTTPException(status_code=400, detail="Unsupported document file type")
    if ext == ".pdf" and not raw.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="File is not a valid PDF")
    if ext == ".png" and not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(status_code=400, detail="File is not a valid PNG")
    if ext in (".jpg", ".jpeg") and not raw.startswith(b"\xff\xd8\xff"):
        raise HTTPException(status_code=400, detail="File is not a valid JPEG")
    if ext == ".gif" and not raw.startswith((b"GIF87a", b"GIF89a")):
        raise HTTPException(status_code=400, detail="File is not a valid GIF")
    if ext == ".webp" and not (len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"):
        raise HTTPException(status_code=400, detail="File is not a valid WebP image")
    if ext == ".heic" and not (len(raw) >= 12 and raw[4:8] == b"ftyp"):
        raise HTTPException(status_code=400, detail="File is not a valid HEIC image")
    if ext in (".docx", ".xlsx") and not raw.startswith(b"PK\x03\x04"):
        raise HTTPException(status_code=400, detail=f"File is not a valid {ext.upper()[1:]}")
    if ext == ".zip" and not raw.startswith((b"PK\x03\x04", b"PK\x05\x06")):
        raise HTTPException(status_code=400, detail="File is not a valid ZIP archive")
    if ext in (".doc", ".xls") and not raw.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        raise HTTPException(status_code=400, detail=f"File is not a valid {ext.upper()[1:]}")
    if ext in (".txt", ".csv"):
        head = raw[:4096]
        if b"\x00" in head or any(m in head.lower() for m in _ACTIVE_TEXT_MARKERS):
            raise HTTPException(status_code=400, detail="File is not valid plain text")
    if ext == ".dwg" and not raw.startswith(b"AC10"):
        raise HTTPException(status_code=400, detail="File is not a valid DWG drawing")
    if ext == ".dxf" and b"\x00" in raw[:4096]:
        raise HTTPException(status_code=400, detail="File is not a valid DXF drawing")
    return _CANONICAL_EXT_MIME.get(ext, "application/octet-stream")


@contextmanager
def staged_object(
    storage,
    bucket_name: str,
    object_name: str,
    data,
    *,
    length: int = -1,
    content_type: str = "application/octet-stream",
):
    """Upload an object and remove it automatically if an exception occurs before exit."""
    storage.put_object(
        bucket_name,
        object_name,
        data,
        length=length,
        content_type=content_type,
    )
    try:
        yield object_name
    except BaseException:
        try:
            storage.remove_object(bucket_name, object_name)
        except Exception:
            logger.exception("Failed to clean up staged object %s/%s", bucket_name, object_name)
        raise
