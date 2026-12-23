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


"""How many questions one visitor may ask the public assistant."""

from fastapi import HTTPException, Request

from .. import tenancy
from ..rate_limit import get_client_ip, rate_limiter


def check_public_ai_rate_limit(request: Request, limit: int = 20, window_sec: int = 300) -> None:
    ip = get_client_ip(request)
    slug = tenancy.get_current_tenant_slug() or "default"
    allowed, _, retry_after = rate_limiter.check(f"{slug}:ai_public", ip, limit, window_sec)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please wait a few minutes and try again.",
            headers={"Retry-After": str(retry_after)},
        )
