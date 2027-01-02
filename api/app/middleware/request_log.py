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

"""Request ids, rate limits, security and cache headers, request logs and error alerts."""

import logging
import re
import time
import uuid

from fastapi import Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from .. import tenancy
from ..limits import rate_limit
from ..monitoring import metrics, observability
from ..auth import config as auth_config

logger = logging.getLogger(__name__)


_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def resolve_request_id(raw: str | None) -> str:
    val = (raw or "").strip()
    if val and _SAFE_REQUEST_ID_RE.match(val):
        return val
    return uuid.uuid4().hex[:12]


# Pages of the public site that a shared cache may keep for a short time.
_SHORT_CACHE_PATHS = frozenset({
    "/api/branding",
    "/api/modules/public",
    "/api/codification/public",
    "/api/agendas/public",
    "/api/calendar/public",
    "/api/calendar/programs/public",
    "/api/calendar/facilities/public",
    "/api/records/public",
    "/api/notices/public",
    "/api/forms/public",
    "/api/public/transparency",
    "/api/blog/public",
    "/api/gallery/public/albums",
    "/api/pages/public",
    "/api/fees/public",
    "/api/directory/public",
    "/api/docs/public",
    "/api/subscriptions/topics",
    "/api/ai/public/status",
    "/api/permits/public/catalog",
})


async def _refuse_over_limit(request: Request, req_id: str, started: float) -> JSONResponse | None:
    """The 429 answer when this client asked too often, else None."""
    if not rate_limit.is_rate_limiting_enabled():
        return None
    rule = rate_limit.match_rate_limit_rule(request.method, request.scope["path"])
    if not rule:
        return None
    rule_key, limit, window = rule
    tenant_slug = tenancy.tenant_slug_or_server()
    scoped_key = f"{tenant_slug}:{rule_key}"
    client_ip = rate_limit.get_client_ip(request)
    if rate_limit.is_shared_rate_limiting_enabled():
        allowed, _, retry_after = await run_in_threadpool(
            rate_limit.rate_limiter.check, scoped_key, client_ip, limit, window
        )
    else:
        allowed, _, retry_after = rate_limit.rate_limiter.check(scoped_key, client_ip, limit, window)
    if allowed:
        return None
    metrics.record_request(round((time.monotonic() - started) * 1000, 1), 429)
    return JSONResponse(
        status_code=429,
        content={"detail": "Rate limit exceeded. Please try again shortly."},
        headers={
            "Retry-After": str(retry_after),
            "X-RateLimit-Limit": str(limit),
            "X-RateLimit-Remaining": "0",
            "X-Request-ID": req_id,
        },
    )


def _log_fields(request: Request, req_id: str, status_code: int, duration_ms: float) -> dict:
    return {
        "request_id": req_id,
        "tenant": tenancy.tenant_slug_or_server(),
        "method": request.method,
        "path": request.scope["path"],
        "status_code": status_code,
        "duration_ms": duration_ms,
    }


def _add_security_headers(response: Response, req_id: str) -> None:
    response.headers["X-Request-ID"] = req_id
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if not (response.headers.get("content-type") or "").startswith("text/html"):
        response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
    if auth_config.COOKIE_SECURE:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")


def _add_cache_headers(request: Request, response: Response) -> None:
    """Say who may keep the answer, where the route has not."""
    if "cache-control" in response.headers:
        if "public" in response.headers["cache-control"].lower():
            vary_parts = [p.strip() for p in response.headers.get("vary", "").split(",") if p.strip()]
            if "host" not in {p.lower() for p in vary_parts}:
                vary_parts.append("Host")
                response.headers["Vary"] = ", ".join(vary_parts)
        return
    has_auth_hdr = bool(
        request.cookies.get(auth_config.SESSION_COOKIE)
        or (request.headers.get("authorization") or "").strip()
        or (request.headers.get("x-platform-token") or "").strip()
        or (request.headers.get("x-platform-admin-token") or "").strip()
    )
    if request.method != "GET" or response.status_code != 200:
        if has_auth_hdr:
            response.headers["Cache-Control"] = "private, no-store"
        return
    path = request.scope["path"]
    if path in ("/api/branding/logo", "/api/branding/hero"):
        response.headers["Cache-Control"] = "public, max-age=300, stale-while-revalidate=600"
        response.headers["Vary"] = "Host"
        return
    if not has_auth_hdr and path in _SHORT_CACHE_PATHS:
        response.headers["Cache-Control"] = "public, max-age=30, stale-while-revalidate=60"
    else:
        response.headers["Cache-Control"] = "private, no-store"
    response.headers["Vary"] = "Host, Cookie, Authorization"


async def observability_and_rate_limit_middleware(request: Request, call_next):
    req_id = resolve_request_id(request.headers.get("x-request-id"))
    t0 = time.monotonic()

    refusal = await _refuse_over_limit(request, req_id, t0)
    if refusal is not None:
        return refusal

    try:
        response = await call_next(request)
    except Exception as exc:
        dur_ms = round((time.monotonic() - t0) * 1000, 1)
        logger.exception("Unhandled API error", extra=_log_fields(request, req_id, 500, dur_ms))
        metrics.record_request(dur_ms, 500)
        await run_in_threadpool(
            observability.send_error_alert,
            type(exc).__name__,
            request.scope["path"],
            req_id,
        )
        raise

    dur_ms = round((time.monotonic() - t0) * 1000, 1)
    metrics.record_request(dur_ms, response.status_code)
    _add_security_headers(response, req_id)
    _add_cache_headers(request, response)
    if response.status_code >= 500:
        await run_in_threadpool(
            observability.send_error_alert,
            f"HTTP_{response.status_code}",
            request.scope["path"],
            req_id,
        )
    logger.info("api_request", extra=_log_fields(request, req_id, response.status_code, dur_ms))
    return response
