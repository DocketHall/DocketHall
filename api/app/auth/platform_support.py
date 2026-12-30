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

"""The hosting provider's support account and its signed tokens."""
import hashlib
import hmac
import logging
import secrets
import time as _time
from fastapi import HTTPException

from .. import tenancy
from ..db import raw_connection
from ..env import constant_time_equal, is_managed_hosting, read_env_or_file, settings as env_settings
from .config import SESSION_MAX_LIFETIME, SESSION_TTL, session_token_hash
from .passwords import _DUMMY_HASH, verify_password
from .two_factor import verify_totp_step

def platform_support_creds() -> tuple[str, str]:
    user = read_env_or_file("PLATFORM_SUPPORT_USERNAME")
    pw = read_env_or_file("PLATFORM_SUPPORT_PASSWORD")
    return user, pw


def has_second_factor() -> bool:
    return bool(read_env_or_file("PLATFORM_SUPPORT_TOTP_SECRET"))


def is_second_factor_missing() -> bool:
    """On managed hosting this account opens every city, so its password alone must not be enough."""
    return is_managed_hosting() and env_settings.dockethall_test_pg.strip() != "1" and not has_second_factor()


def log_missing_second_factor() -> None:
    if all(platform_support_creds()) and is_second_factor_missing():
        _logger.error(
            "Platform support cannot sign in: MANAGED_HOSTING=true needs PLATFORM_SUPPORT_TOTP_SECRET. "
            "See 'Platform support sign-in' in docs/SELF_HOSTING.md. The rest of the site is not affected."
        )


def verify_platform_totp(code: str) -> str:
    """Check the support account's second factor: "" when accepted or not configured, else the problem."""
    secret = read_env_or_file("PLATFORM_SUPPORT_TOTP_SECRET")
    if not secret:
        return ""
    if not (code or "").strip():
        return "TOTP verification code required"
    step = verify_totp_step(secret, code)
    if step is None:
        return "Invalid TOTP verification code"
    # Each code works once, on any tenant.
    with raw_connection() as rconn:
        fresh = rconn.execute(
            "INSERT INTO public.revoked_platform_tokens (token_hash, expires_at) "
            "VALUES (%s, now() + interval '10 minutes') ON CONFLICT (token_hash) DO NOTHING RETURNING token_hash",
            (session_token_hash(f"platform-totp:{step}"),),
        ).fetchone()
    return "" if fresh else "Invalid TOTP verification code"


def check_platform_password(password: str) -> bool:
    _, support_pw = platform_support_creds()
    # Spend the same time as a normal sign-in, so timing does not reveal the support username.
    verify_password(password, _DUMMY_HASH)
    return bool(support_pw) and constant_time_equal(password, support_pw)


def raise_platform_totp(problem: str) -> None:
    required = problem.endswith("required")
    raise HTTPException(status_code=401, detail=problem, headers={"X-TOTP-Required": "true"} if required else None)


_PROCESS_FALLBACK_SIGNING_SECRET = secrets.token_hex(32)
_FALLBACK_SIGNING_WARNED = False
_logger = logging.getLogger(__name__)


def platform_signing_key() -> bytes:
    global _FALLBACK_SIGNING_WARNED
    _, pw = platform_support_creds()
    secret = read_env_or_file("SESSION_SECRET") or read_env_or_file("PLATFORM_ADMIN_TOKEN") or ""
    if is_managed_hosting() and env_settings.dockethall_test_pg.strip() != "1" and len(secret) < 16:
        raise RuntimeError("SESSION_SECRET must be set to at least 16 characters when MANAGED_HOSTING=true")
    if not secret:
        if not _FALLBACK_SIGNING_WARNED:
            _FALLBACK_SIGNING_WARNED = True
            try:
                replicas = env_settings.api_replicas
            except ValueError:
                replicas = 1
            multi_tenant = env_settings.multi_tenant
            if replicas > 1 or multi_tenant:
                _logger.warning(
                    "Neither SESSION_SECRET nor PLATFORM_ADMIN_TOKEN is set while API_REPLICAS=%s "
                    "or MULTI_TENANT=%s; using an ephemeral per-process signing key that will break "
                    "across replicas and restarts.",
                    replicas,
                    multi_tenant,
                )
            else:
                _logger.warning(
                    "Neither SESSION_SECRET nor PLATFORM_ADMIN_TOKEN is set; using an ephemeral "
                    "per-process signing key. Set SESSION_SECRET for persistent signed tokens."
                )
        secret = _PROCESS_FALLBACK_SIGNING_SECRET
    return hashlib.sha256(f"dockethall-platform-support:{secret}:{pw}".encode()).digest()


def issue_platform_token(tenant_slug: str | None = None, auth_time: int | None = None) -> str:
    """Sign a platform-support token. `auth_time` is when the password was last confirmed."""
    slug = (tenant_slug or tenancy.get_current_tenant_slug() or "default").strip().lower()
    now = int(_time.time())
    started = now if auth_time is None else int(auth_time)
    exp = min(now + int(SESSION_TTL.total_seconds()), started + int(SESSION_MAX_LIFETIME.total_seconds()))
    nonce = secrets.token_urlsafe(16)
    payload = f"ps.{slug}.{exp}.{started}.{nonce}"
    sig = hmac.new(platform_signing_key(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def platform_token_auth_time(token: str) -> int:
    """When the password behind this (already verified) platform token was last confirmed."""
    return int(token.split(".")[3])


def revoke_platform_token(token: str) -> None:
    with raw_connection() as rconn:
        rconn.execute(
            "INSERT INTO public.revoked_platform_tokens (token_hash, expires_at) "
            "VALUES (%s, now() + %s) ON CONFLICT (token_hash) DO NOTHING",
            (session_token_hash(token), SESSION_TTL),
        )


def verify_platform_token(token: str, expected_tenant_slug: str | None = None) -> bool:
    user, pw = platform_support_creds()
    if not user or not pw:
        return False
    parts = token.split(".")
    if len(parts) != 6 or parts[0] != "ps":
        return False
    current_slug = (expected_tenant_slug or tenancy.get_current_tenant_slug() or "default").strip().lower()
    if not constant_time_equal(parts[1], current_slug):
        return False
    try:
        exp = int(parts[2])
        int(parts[3])
    except ValueError:
        return False
    if exp <= int(_time.time()):
        return False
    payload = ".".join(parts[:5])
    expected = hmac.new(platform_signing_key(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    if not constant_time_equal(parts[5], expected):
        return False
    try:
        with raw_connection() as conn:
            revoked = conn.execute(
                "SELECT 1 FROM public.revoked_platform_tokens WHERE token_hash = %s",
                (session_token_hash(token),),
            ).fetchone()
            if revoked:
                return False
    except Exception:
        _logger.warning("Could not check whether a platform token was revoked; refusing it", exc_info=True)
        return False
    return True


# Kept in the public schema for the whole server.
SHARED_SCHEMA = """
CREATE TABLE IF NOT EXISTS public.revoked_platform_tokens (
    token_hash  TEXT PRIMARY KEY,
    expires_at  TIMESTAMPTZ NOT NULL
);
"""


def ensure_shared_schema() -> None:
    """Make the table of revoked tokens, and forget those that have expired."""
    with raw_connection() as conn:
        conn.execute(SHARED_SCHEMA)
        conn.execute("DELETE FROM public.revoked_platform_tokens WHERE expires_at < now()")


def is_reserved_platform_username(username: str) -> bool:
    """Return True when username matches the configured platform-support account."""
    support_user, _ = platform_support_creds()
    return bool(support_user and username.strip().lower() == support_user.lower())
