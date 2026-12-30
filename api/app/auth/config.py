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

"""Cookie and session settings, demo mode and token hashing."""
import hashlib
from datetime import timedelta
from fastapi import HTTPException

from ..env import settings as env_settings

SESSION_TTL = timedelta(hours=env_settings.session_ttl_hours)
# However often it is extended, a session ends this long after sign-in.
SESSION_MAX_LIFETIME = max(SESSION_TTL, timedelta(hours=env_settings.session_max_hours))
DEVICE_COOKIE = "cg_device"  # signed for one city, and sent to /api only, so it cannot have the prefix below
DEVICE_COOKIE_TTL = timedelta(days=180)
_env_cookie_secure = env_settings.cookie_secure
if _env_cookie_secure is not None:
    COOKIE_SECURE = _env_cookie_secure
else:
    COOKIE_SECURE = env_settings.app_base_url.strip().lower().startswith("https://")


def host_cookie(name: str) -> str:
    """The name of a cookie that a page on another subdomain, such as another city's, cannot set for this one.

    Browsers keep such a cookie only if it is set, and cleared, with Secure, with the path "/" and without a domain.
    """
    return f"__Host-{name}" if COOKIE_SECURE else name


SESSION_COOKIE = host_cookie("cg_session")


def is_demo_mode() -> bool:
    """Return True when the server is running in public demo mode."""
    return env_settings.demo_mode


def require_not_demo_mode(action: str = "This action") -> None:
    """Raise 403 when DEMO_MODE is active for destructive or external actions."""
    if is_demo_mode():
        raise HTTPException(status_code=403, detail=f"{action} is disabled in the public demo.")


def session_token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _must_change_password(username: str, is_default_password: bool) -> bool:
    """Whether to refuse everything else until a first or temporary password is replaced.

    A server may let the built-in `admin` account keep its password. A temporary one that an administrator was shown for
    somebody else is always replaced.
    """
    may_keep = username == "admin" and (
        env_settings.allow_default_admin_password or env_settings.dockethall_test_pg.strip() == "1"
    )
    return is_default_password and not (may_keep or is_demo_mode())
