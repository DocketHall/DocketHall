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

"""Files in a folder on this server, with the same methods as the S3 client."""
from __future__ import annotations

from contextlib import suppress
from datetime import datetime, UTC
import os
import shutil
import tempfile
from types import SimpleNamespace

from .paths import DEFAULT_BUCKET, _validate_safe_object_path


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


class LocalStorageClient:
    """Drop-in local filesystem replacement for S3 when external object storage is disabled."""

    def __init__(self, base_dir: str):
        self.base_dir = os.path.realpath(base_dir)
        os.makedirs(self.base_dir, exist_ok=True)

    def _resolve_bucket(self, bucket: str) -> str:
        clean_bucket = (bucket or DEFAULT_BUCKET).strip().strip("/")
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

    def put_object(self, bucket_name: str, object_name: str, data, length: int = -1, content_type: str = "application/octet-stream"):  # noqa: ARG002 - the storage interface; a file on disk keeps no content type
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
