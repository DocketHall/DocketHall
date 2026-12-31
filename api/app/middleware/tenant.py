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
from psycopg_pool import PoolTimeout

from .. import tenancy
from ..answers.refused import answer_busy
from ..db import tenant_state
from ..db.request_memory import one_request


async def tenant_middleware(request: Request, call_next):
    path = request.scope["path"]
    if path == "/api/health" or path.startswith("/api/platform/"):
        return await call_next(request)
    try:
        resolved = await run_in_threadpool(
            tenancy.resolve_tenant_for_request,
            request.headers.get("host", ""),
            request.headers.get("x-tenant-slug", ""),
        )
    except PoolTimeout:
        return answer_busy()
    if resolved is None:
        return JSONResponse(status_code=404, content={"detail": "Unknown tenant"})
    slug, schema = resolved
    if tenant_state.is_set_aside(slug):
        return JSONResponse(status_code=503, content={"detail": "This site is being updated. Please try again later."}, headers={"Retry-After": "600"})
    with tenancy.tenant_context(slug, schema), one_request():
        try:
            return await call_next(request)
        except PoolTimeout:  # in another middleware; a route's is answered by the app
            return answer_busy()
