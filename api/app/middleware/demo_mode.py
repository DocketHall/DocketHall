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

"""In the public demo, refuse changes to infrastructure."""

from fastapi import Request
from fastapi.responses import JSONResponse

from ..auth import config as auth_config


_DEMO_BLOCKED_MUTATION_PREFIXES = (
    "/api/users",
    "/api/branding",
    "/api/integrations",
    "/api/system",
    "/api/backup",
    "/api/modules/admin",
    "/api/ai/config",
    "/api/payments/admin",
)


async def demo_mode_infra_guard_middleware(request: Request, call_next):
    if (
        auth_config.is_demo_mode()
        and request.method in ("POST", "PUT", "PATCH", "DELETE")
        and any(request.scope["path"].startswith(prefix) for prefix in _DEMO_BLOCKED_MUTATION_PREFIXES)
    ):
        return JSONResponse(status_code=403, content={"detail": "This action is disabled in Demo Mode."})
    return await call_next(request)
