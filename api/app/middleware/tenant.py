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

"""Work in the database schema of the city the request is for."""

from fastapi import Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from .. import tenancy
from ..db.request_memory import one_request


async def tenant_middleware(request: Request, call_next):
    path = request.scope["path"]
    if path == "/api/health" or path.startswith("/api/platform/"):
        return await call_next(request)
    resolved = await run_in_threadpool(
        tenancy.resolve_tenant_for_request,
        request.headers.get("host", ""),
        request.headers.get("x-tenant-slug", ""),
    )
    if resolved is None:
        return JSONResponse(status_code=404, content={"detail": "Unknown tenant"})
    slug, schema = resolved
    with tenancy.tenant_context(slug, schema), one_request():
        return await call_next(request)
