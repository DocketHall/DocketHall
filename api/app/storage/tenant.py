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

"""Keeps each city's files apart."""
from __future__ import annotations

from types import SimpleNamespace

from .. import tenancy
from ..tenancy import tenant_object_key
from .paths import _validate_safe_object_path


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
