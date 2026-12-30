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

"""Who is signed in, and what a request requires of them."""
import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from fastapi import HTTPException, Request, Response

from .. import tenancy
from ..db import pool
from ..env import constant_time_equal, is_managed_hosting
from .config import (
    COOKIE_SECURE,
    DEVICE_COOKIE,
    DEVICE_COOKIE_TTL,
    SESSION_COOKIE,
    _must_change_password,
    session_token_hash,
)
from .platform_support import (
    platform_signing_key,
    platform_support_creds,
    platform_token_auth_time,
    verify_platform_token,
)
from .roles import does_staff_work, effective_permissions, has_permission
from .usernames import sign_in_name
from ..rows import Conn

def _device_signature(account: str, nonce: str) -> str:
    slug = (tenancy.get_current_tenant_slug() or "default").strip().lower()
    msg = f"device:{slug}:{account.strip().lower()}:{nonce}"
    return hmac.new(platform_signing_key(), msg.encode("utf-8", "surrogatepass"), hashlib.sha256).hexdigest()


def is_known_device(request: Request, account: str) -> bool:
    """Whether this browser has signed in to `account` before (see LoginAttemptTracker.is_locked)."""
    nonce, _, sig = (request.cookies.get(DEVICE_COOKIE) or "").partition(".")
    return bool(nonce and sig) and constant_time_equal(sig, _device_signature(account, nonce))


def remember_device(response: Response, account: str) -> None:
    nonce = secrets.token_hex(16)
    response.set_cookie(
        DEVICE_COOKIE, f"{nonce}.{_device_signature(account, nonce)}",
        max_age=int(DEVICE_COOKIE_TTL.total_seconds()),
        httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/api",
    )


# All that someone who still has a password somebody else chose can do.
_BEFORE_PASSWORD_CHANGE = {"/api/me", "/api/change-password", "/api/logout"}


def current_user(request: Request) -> dict | None:
    from .tokens import authenticate_token, extract_bearer_token

    pat = extract_bearer_token(request)
    if pat is not None:
        return authenticate_token(request, pat)
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    if token.startswith("ps.") and verify_platform_token(token):
        support_user, _ = platform_support_creds()
        try:
            exp_iso = datetime.fromtimestamp(int(token.split(".")[2]), tz=UTC).isoformat()
        except (IndexError, ValueError, OverflowError, OSError):
            exp_iso = None
        return {
            "id": 0,
            "username": support_user,
            "role": "admin",
            "email": support_user if "@" in support_user else "",
            "first_name": "",
            "last_name": "",
            "is_default_password": False,
            "must_change_password": False,
            "is_platform_support": True,
            "permissions": ["*"],
            "session_expires_at": exp_iso,
        }
    with pool.reading() as conn:
        row = conn.execute(
            "SELECT u.id, u.username, u.role, u.permissions, u.email, u.is_default_password, u.email_verified, s.expires_at, "
            "COALESCE(u.first_name, '') AS first_name, COALESCE(u.last_name, '') AS last_name "
            "FROM sessions s JOIN users u ON u.id = s.user_id "
            "WHERE s.token_hash = %s AND s.expires_at > now() AND u.is_active",
            (session_token_hash(token),),
        ).fetchone()
    if not row:
        return None
    must_change = _must_change_password(row["username"], bool(row["is_default_password"]))
    if must_change and request.scope["path"] not in _BEFORE_PASSWORD_CHANGE:
        raise HTTPException(status_code=403, detail="Choose your own password before you continue.")
    explicit = list(row["permissions"]) if row["permissions"] else []
    exp_at = row["expires_at"]
    return {
        "id": row["id"],
        "username": row["username"],
        "role": row["role"],
        "email": row["email"] or "",
        "first_name": row["first_name"] or "",
        "last_name": row["last_name"] or "",
        "is_default_password": bool(row["is_default_password"]),
        "must_change_password": must_change,
        "email_verified": bool(row["email_verified"]),
        "is_platform_support": False,
        "permissions": effective_permissions(row["role"], explicit),
        "session_expires_at": exp_at.isoformat() if hasattr(exp_at, "isoformat") else None,
    }


def require_authenticated(request: Request) -> dict:
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


def require_session_authenticated(request: Request) -> dict:
    """Require a cookie-backed session; refuse personal access tokens."""
    user = require_authenticated(request)
    if user.get("auth_method") == "pat":
        raise HTTPException(
            status_code=403,
            detail="This action requires a signed-in browser session, not a personal access token.",
        )
    return user


def require_staff_session(request: Request) -> dict:
    """Require a browser session of somebody who works for the city; refuse residents and personal access tokens."""
    user = require_session_authenticated(request)
    if not does_staff_work(user):
        raise HTTPException(status_code=403, detail="This is for city staff.")
    return user


def in_person(user: dict | None) -> dict | None:
    """This user when signed in themselves, or None for a personal access token.

    For what is allowed because of who somebody is, such as seeing their own bills: a token may do only what its
    permissions say, and no permission says this.
    """
    return None if user and user.get("auth_method") == "pat" else user


def is_full_admin(user: dict | None) -> bool:
    """Whether this caller is an administrator acting directly (not via a scoped PAT)."""
    return bool(user and user.get("role") == "admin" and user.get("auth_method") != "pat")


def require_admin(request: Request) -> dict:
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    if user.get("auth_method") == "pat":
        raise HTTPException(
            status_code=403,
            detail="Personal access tokens cannot access administrator-only endpoints.",
        )
    return user


def require_session_admin(request: Request) -> dict:
    """Require a cookie-backed admin session; refuse personal access tokens."""
    user = require_admin(request)
    if user.get("auth_method") == "pat":
        raise HTTPException(
            status_code=403,
            detail="This action requires a signed-in browser session, not a personal access token.",
        )
    return user


def can_manage_infra(user: dict | None) -> bool:
    """Whether this user passes require_infra_admin(). The UI hides controls the API would refuse."""
    if user is None or not is_full_admin(user):
        return False
    if user.get("is_platform_support"):
        return True
    return not is_managed_hosting() and not (
        tenancy.is_multi_tenant() and (tenancy.get_current_tenant_slug() or "default") != "default"
    )


def require_infra_admin(request: Request) -> dict:
    """Allow local admins in self-hosted mode; require platform support when MANAGED_HOSTING=true or non-default tenant."""
    user = require_admin(request)
    if user.get("auth_method") == "pat":
        raise HTTPException(
            status_code=403,
            detail="Personal access tokens cannot be used for infrastructure administration.",
        )
    if is_managed_hosting() and not user.get("is_platform_support"):
        raise HTTPException(status_code=403, detail="This setting is managed by your hosting provider.")
    if tenancy.is_multi_tenant() and (tenancy.get_current_tenant_slug() or "default") != "default" and not user.get("is_platform_support"):
        raise HTTPException(status_code=403, detail="This setting is managed by the platform administrator.")
    return user


REAUTH_TTL_SECONDS = 600


def db_user_id(user: dict | None) -> int | None:
    """Return the persisted users.id FK value, or None for anonymous/ephemeral support (id=0)."""
    if not user:
        return None
    uid = user.get("id")
    return uid if isinstance(uid, int) and uid > 0 else None


def _verify_platform_recent_reauth(token: str, max_age_seconds: int) -> None:
    # The confirmation time is signed into the token, so extending the session does not refresh it.
    if not verify_platform_token(token):
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        age = int(datetime.now(UTC).timestamp()) - platform_token_auth_time(token)
    except Exception as exc:
        raise HTTPException(status_code=403, detail="Recent password confirmation required.") from exc
    if age > max_age_seconds:
        raise HTTPException(
            status_code=403,
            detail="Recent password confirmation required. Please re-authenticate and retry.",
        )


def _fetch_session_reauthenticated_at(token_hash: str, conn: Conn | None) -> datetime | None:
    sql = "SELECT reauthenticated_at FROM sessions WHERE token_hash = %s AND expires_at > now()"
    if conn is not None:
        row = conn.execute(sql, (token_hash,)).fetchone()
    else:
        with pool.connection() as own_conn:
            row = own_conn.execute(sql, (token_hash,)).fetchone()
    return row[0] if row else None


def verify_recent_reauth_for_user(
    request: Request,
    user: dict,
    max_age_seconds: int = REAUTH_TTL_SECONDS,
    conn: Conn | None = None,
) -> dict:
    """Verify that the given authenticated session was recently password/TOTP-confirmed."""
    if user.get("auth_method") == "pat":
        raise HTTPException(
            status_code=403,
            detail="Personal access tokens cannot confirm sensitive actions. Sign in with a browser session.",
        )
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if token.startswith("ps."):
        _verify_platform_recent_reauth(token, max_age_seconds)
        return user
    reauth_at = _fetch_session_reauthenticated_at(session_token_hash(token), conn)
    if not reauth_at or (datetime.now(UTC) - reauth_at).total_seconds() > max_age_seconds:
        raise HTTPException(
            status_code=403,
            detail="Recent password confirmation required. Please re-authenticate and retry.",
        )
    return user


def require_recent_reauth(request: Request, max_age_seconds: int = REAUTH_TTL_SECONDS) -> dict:
    """Require that the current infra-admin session was recently password-confirmed."""
    user = require_infra_admin(request)
    return verify_recent_reauth_for_user(request, user, max_age_seconds=max_age_seconds)


def require_admin_recent_reauth(request: Request, max_age_seconds: int = REAUTH_TTL_SECONDS) -> dict:
    """Require that the current admin session was recently password-confirmed."""
    user = require_admin(request)
    return verify_recent_reauth_for_user(request, user, max_age_seconds=max_age_seconds)


def require_permission(*perms: str):
    """FastAPI dependency requiring at least one of the specified permissions."""
    def _dep(request: Request) -> dict:
        user = current_user(request)
        if not user:
            raise HTTPException(status_code=401, detail="Not authenticated")
        if not any(has_permission(user, p) for p in perms):
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user
    return _dep


def require_all_permissions(*perms: str):
    """FastAPI dependency requiring every one of the specified permissions."""
    def _dep(request: Request) -> dict:
        user = current_user(request)
        if not user:
            raise HTTPException(status_code=401, detail="Not authenticated")
        if not all(has_permission(user, p) for p in perms):
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user
    return _dep


EMAIL_VERIFICATION_TTL = timedelta(hours=24)


def _first_name(conn: Conn, user_id: int) -> str:
    row = conn.execute("SELECT first_name FROM users WHERE id = %s", (user_id,)).fetchone()
    return row["first_name"] if row else ""


def issue_email_verification_token(
    conn: Conn,
    user_id: int,
    username: str,
    email: str,
    base_url: str,
) -> tuple[list[str], str, str]:
    """Create a 24-hour one-time email verification token bound to `(user_id, email)` and return `(to, subject, body)`."""
    clean_email = email.strip()
    raw_token = secrets.token_urlsafe(32)
    # Links sent earlier keep working until they expire: people open whichever message they find first.
    # harmless: a used link that has expired is dead either way, so keeping or clearing it changes nothing
    conn.execute(
        "DELETE FROM email_verification_tokens WHERE user_id = %s AND used_at IS NULL AND expires_at <= now()",
        (user_id,),
    )
    conn.execute(
        "INSERT INTO email_verification_tokens (token_hash, user_id, email, expires_at) "
        "VALUES (%s, %s, %s, now() + %s)",
        (session_token_hash(raw_token), user_id, clean_email, EMAIL_VERIFICATION_TTL),
    )
    verify_url = f"{base_url.rstrip('/')}/#verify_email={raw_token}"  # a browser does not send what follows the #
    first_name = _first_name(conn, user_id)
    return (
        [clean_email],
        "Verify Your Email Address",
        (
            f"Hello{' ' + first_name if first_name else ''},\n\n"
            "Please confirm this email address for your account.\n"
            f"Open this link within 24 hours, sign in as {sign_in_name(username, clean_email)}, and choose Confirm:\n{verify_url}\n\n"
            "If you did not create this account, do not confirm it. You can safely ignore this email."
        ),
    )
