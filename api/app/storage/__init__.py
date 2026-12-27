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

from contextlib import contextmanager
import logging

from fastapi import HTTPException

from ..db import read_secret
from ..env import settings as env_settings
from . import removals
from .file_types import (
    ADDRESS_PROOF,
    AGENDA_FILE,
    AGENDA_PDF,
    BACKUP_ARCHIVE,
    CAPTIONS,
    CITY_BANNER,
    CITY_LOGO,
    CODE_IMPORT,
    CODE_PDF,
    COMPLAINT_EVIDENCE,
    COMPLAINT_FILE,
    CONTRACTOR_INSURANCE,
    NOTICE_FILE,
    PDF_TO_CHECK,
    PERMIT_DOCUMENT,
    RECORD_FILE,
    SPOT_APPLICATION,
    SPREADSHEET,
    WEB_PICTURE,
    WORK_ORDER_PHOTO,
    kinds_for_the_browser,
    safe_inline_media_type,
    validate_document_upload,
)
from .local import LocalObjectResponse, LocalStorageClient
from .paths import DEFAULT_BUCKET, _validate_safe_object_path
from .reading import DEFAULT_MAX_OBJECT_READ_BYTES, read_object_limited, read_upload, read_upload_now
from .responses import StoredFile, StoredFileResponse
from .s3 import BotoS3StorageClient, S3ObjectResponse
from .tenant import TenantStorage


logger = logging.getLogger(__name__)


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
    return env_settings.s3_bucket or DEFAULT_BUCKET


def remove_storage_objects(keys: list[str]) -> None:
    """Delete these files. One that cannot be deleted now is queued to be tried again (``removals.py``)."""
    if not keys:
        return
    client = document_storage()
    bucket = document_bucket()
    for key in keys:
        if not key:
            continue
        try:
            client.remove_object(bucket, key)
        except Exception as exc:
            logger.warning("Failed removing storage object", exc_info=True)
            removals.queue(key, exc)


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


def open_stored_file(
    object_name: str,
    max_bytes: int | None = DEFAULT_MAX_OBJECT_READ_BYTES,
    *,
    missing: str = "File not found in storage",
    too_large: str = "Stored file exceeds maximum readable size",
) -> StoredFile:
    """Open a stored file to send with ``StoredFileResponse``. Answers 404 if it is missing and 413 if it is too large."""
    return StoredFile(get_object_or_404(document_bucket(), object_name, detail=missing), max_bytes, too_large)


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
        except Exception as exc:
            logger.exception("Failed to clean up staged object %s/%s", bucket_name, object_name)
            removals.queue(object_name, exc)
        raise


__all__ = [
    "ADDRESS_PROOF",
    "AGENDA_FILE",
    "AGENDA_PDF",
    "BACKUP_ARCHIVE",
    "CAPTIONS",
    "CITY_BANNER",
    "CITY_LOGO",
    "CODE_IMPORT",
    "CODE_PDF",
    "COMPLAINT_EVIDENCE",
    "COMPLAINT_FILE",
    "CONTRACTOR_INSURANCE",
    "NOTICE_FILE",
    "PDF_TO_CHECK",
    "PERMIT_DOCUMENT",
    "RECORD_FILE",
    "SPOT_APPLICATION",
    "SPREADSHEET",
    "WEB_PICTURE",
    "WORK_ORDER_PHOTO",
    "DEFAULT_MAX_OBJECT_READ_BYTES",
    "BotoS3StorageClient",
    "LocalObjectResponse",
    "LocalStorageClient",
    "S3ObjectResponse",
    "StoredFile",
    "StoredFileResponse",
    "TenantStorage",
    "_validate_safe_object_path",
    "document_bucket",
    "document_storage",
    "get_object_or_404",
    "get_raw_storage_client",
    "get_storage_client",
    "kinds_for_the_browser",
    "open_stored_file",
    "read_object_limited",
    "read_upload",
    "read_upload_now",
    "remove_storage_objects",
    "safe_inline_media_type",
    "staged_object",
    "validate_document_upload",
]
