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


async def origin_csrf_middleware(request: Request, call_next):  # noqa: C901, PLR0912
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.scope["path"] not in ("/api/payments/webhook", "/api/utilities/mail-webhook"):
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

        origin = (request.headers.get("origin") or "").strip()
        if origin:
            if origin.lower() == "null":
                return JSONResponse(status_code=403, content={"detail": "Cross-origin state-changing request rejected"})
            parsed_orig = urlparse(origin)
            orig_host = (parsed_orig.netloc or "").lower()
            orig_scheme = (parsed_orig.scheme or "").lower()
            if not orig_host or not allowed or orig_host not in allowed or (require_https and orig_scheme != "https"):
                return JSONResponse(status_code=403, content={"detail": "Cross-origin state-changing request rejected"})
        else:
            sec_fetch_site = (request.headers.get("sec-fetch-site") or "").strip().lower()
            if sec_fetch_site == "cross-site":
                return JSONResponse(status_code=403, content={"detail": "Cross-origin state-changing request rejected"})
            referer = (request.headers.get("referer") or "").strip()
            if referer:
                parsed_ref = urlparse(referer)
                ref_host = (parsed_ref.netloc or "").lower()
                ref_scheme = (parsed_ref.scheme or "").lower()
                if not ref_host or not allowed or ref_host not in allowed or (require_https and ref_scheme != "https"):
                    return JSONResponse(status_code=403, content={"detail": "Cross-origin state-changing request rejected"})
            elif auth_config.SESSION_COOKIE in request.cookies or _starts_a_session(request.scope["path"]):
                has_custom_hdr = bool((request.headers.get("x-requested-with") or "").strip())
                if sec_fetch_site != "same-origin" and not has_custom_hdr:
                    return JSONResponse(status_code=403, content={"detail": "Missing Origin or CSRF header"})
    return await call_next(request)
