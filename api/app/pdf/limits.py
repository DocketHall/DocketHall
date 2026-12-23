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

"""How much PDF checking and OCR may run at once, shared by every module that does either."""
import threading


class _TenantConcurrencyLimiter:
    """Thread-safe per-tenant concurrency limiter to prevent single-tenant starvation."""

    def __init__(self, limit: int) -> None:
        self._limit = limit
        self._lock = threading.Lock()
        self._semaphores: dict[str, threading.Semaphore] = {}

    def _get(self, tenant_slug: str) -> threading.Semaphore:
        slug = (tenant_slug or "default").strip().lower() or "default"
        with self._lock:
            sem = self._semaphores.get(slug)
            if sem is None:
                sem = threading.Semaphore(self._limit)
                self._semaphores[slug] = sem
            return sem

    def acquire(self, tenant_slug: str) -> bool:
        return self._get(tenant_slug).acquire(blocking=False)

    def release(self, tenant_slug: str) -> None:
        self._get(tenant_slug).release()


_PDF_CHECK_SEMAPHORE = threading.Semaphore(4)
_TENANT_CHECK_LIMITER = _TenantConcurrencyLimiter(2)
_PDF_OCR_SEMAPHORE = threading.Semaphore(2)
_TENANT_OCR_LIMITER = _TenantConcurrencyLimiter(1)
