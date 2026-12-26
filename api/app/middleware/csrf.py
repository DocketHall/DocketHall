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

"""Refuse a state-changing request that another site sent."""

from urllib.parse import urlparse

from fastapi import Request
from fastapi.responses import JSONResponse

from .. import tenancy
from ..auth import config as auth_config
from ..env import settings as env_settings


def _starts_a_session(path: str) -> bool:
    """Signing in, registering and resetting a password, which another site could do in a visitor's browser.

    Nobody is signed in yet, so there is no session cookie to go by.
    """
    return path in ("/api/login", "/api/demo-login", "/api/register") or path.startswith("/api/password-reset/")


def _allowed_origin_hosts(request: Request) -> tuple[set[str], bool]:
    """The hosts a change may be sent from, and whether it must come over HTTPS."""
    req_host = (request.headers.get("host") or "").lower()
    app_url = env_settings.app_base_url.strip()
    parsed_app = urlparse(app_url) if app_url else None
    app_host = (parsed_app.netloc or "").lower() if parsed_app else ""
    require_https = bool((parsed_app and (parsed_app.scheme or "").lower() == "https") or auth_config.COOKIE_SECURE)
    if app_host and not tenancy.is_multi_tenant():
        allowed = {app_host}
    elif tenancy.is_multi_tenant():
        allowed = {req_host} if req_host else set()
    else:
        allowed = {h for h in (req_host, app_host) if h}
    return allowed, require_https


def _is_allowed_source(url: str, allowed: set[str], require_https: bool) -> bool:
    parsed = urlparse(url)
    host = (parsed.netloc or "").lower()
    scheme = (parsed.scheme or "").lower()
    return bool(host and allowed and host in allowed and not (require_https and scheme != "https"))


def _asks_for_a_reset_link(request: Request, origin: str) -> bool:
    """Asking for a password reset from a page this server gave out, under whatever address it was opened.

    It changes nothing for the visitor's browser, and the link goes by email to the configured address.
    """
    host = (request.headers.get("host") or "").strip().lower()
    return request.scope["path"] == "/api/password-reset/request" and _is_allowed_source(origin, {host}, False)


def _why_refused(request: Request) -> str | None:
    """Why a state-changing request looks like it came from another site, or None."""
    rejected = "Cross-origin state-changing request rejected"
    allowed, require_https = _allowed_origin_hosts(request)
    origin = (request.headers.get("origin") or "").strip()
    if _asks_for_a_reset_link(request, origin):
        return None
    if origin:
        if origin.lower() != "null" and _is_allowed_source(origin, allowed, require_https):
            return None
        return rejected
    sec_fetch_site = (request.headers.get("sec-fetch-site") or "").strip().lower()
    if sec_fetch_site == "cross-site":
        return rejected
    referer = (request.headers.get("referer") or "").strip()
    if referer:
        return None if _is_allowed_source(referer, allowed, require_https) else rejected
    if auth_config.SESSION_COOKIE in request.cookies or _starts_a_session(request.scope["path"]):
        has_custom_hdr = bool((request.headers.get("x-requested-with") or "").strip())
        if sec_fetch_site != "same-origin" and not has_custom_hdr:
            return "Missing Origin or CSRF header"
    return None


async def origin_csrf_middleware(request: Request, call_next):
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.scope["path"] not in ("/api/payments/webhook", "/api/utilities/mail-webhook"):
        problem = _why_refused(request)
        if problem:
            return JSONResponse(status_code=403, content={"detail": problem})
    return await call_next(request)
