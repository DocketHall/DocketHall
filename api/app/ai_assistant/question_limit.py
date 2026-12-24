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


"""How many questions one person may ask the assistant."""

from fastapi import HTTPException, Request

from .. import tenancy
from ..rate_limit import get_client_ip, is_rate_limiting_enabled, rate_limiter


def _refuse_above(rule: str, who: str, limit: int, window_sec: int) -> None:
    slug = tenancy.get_current_tenant_slug() or "default"
    allowed, _, retry_after = rate_limiter.check(f"{slug}:{rule}", who, limit, window_sec)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please wait a few minutes and try again.",
            headers={"Retry-After": str(retry_after)},
        )


def check_staff_question_limit(user: dict, limit: int = 60, window_sec: int = 300) -> None:
    """Counted for each person, because everybody in City Hall may share one address."""
    if is_rate_limiting_enabled():
        _refuse_above("ai_staff", f"user:{user['username']}", limit, window_sec)


def check_public_ai_rate_limit(request: Request, limit: int = 20, window_sec: int = 300) -> None:
    _refuse_above("ai_public", get_client_ip(request), limit, window_sec)
