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

"""Sign-in, registration, two-factor, password and email-verification routes."""
import base64
import re
import secrets
from datetime import UTC, datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from psycopg.errors import UniqueViolation
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from .. import audit, tenancy
from ..blog_utils import validate_optional_email
from ..crypto import encrypt_secret
from ..db import pool
from ..env import constant_time_equal, is_managed_hosting
from ..auth.config import (
    COOKIE_SECURE,
    SESSION_COOKIE,
    SESSION_MAX_LIFETIME,
    SESSION_TTL,
    session_token_hash,
    is_demo_mode,
    require_not_demo_mode,
)
from ..auth.passwords import _DUMMY_HASH, hash_password, validate_password_strength, verify_password
from ..auth.platform_support import (
    check_platform_password,
    issue_platform_token,
    platform_support_creds,
    platform_token_auth_time,
    raise_platform_totp,
    revoke_platform_token,
    verify_platform_totp,
    is_reserved_platform_username,
)
from .models import LoginOut, OkOut, PasswordResetConfirmOut, PasswordResetRequestOut, SignedInOut
from ..auth.sessions import (
    REAUTH_TTL_SECONDS,
    is_known_device,
    remember_device,
    can_manage_infra,
    current_user,
    issue_email_verification_token,
    require_admin,
    require_authenticated,
)
from ..auth.two_factor import qr_svg, build_otpauth_uri, verify_totp_step
from ..permits.loading import link_counter_applications
from .. import mail
from .. import rate_limit
from ..rows import returned_row

router = APIRouter(prefix="/api")


class LoginIn(BaseModel):
    username: str = Field(..., max_length=254)
    password: str = Field(..., max_length=1024)
    totp_code: str = Field(default="", max_length=16)


class TotpVerifyIn(BaseModel):
    code: str = Field(..., max_length=16)
    password: str = Field(..., max_length=1024)


class RegisterIn(BaseModel):
    email: str = Field(default="", max_length=254)
    username: str = Field(default="", max_length=254)
    password: str = Field(..., max_length=1024)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(..., max_length=1024)
    new_password: str = Field(..., max_length=1024)


@router.post("/login", response_model=LoginOut, response_model_exclude_unset=True)
def login(body: LoginIn, request: Request, response: Response):  # noqa: C901, PLR0912, PLR0915

    client_ip = rate_limit.get_client_ip(request)
    rl_on = rate_limit.is_rate_limiting_enabled()
    # Count failures against the account, whether it was named by username or by email.
    account = body.username.strip()
    if not is_reserved_platform_username(account):
        with pool.connection() as conn:
            named = conn.execute(
                "SELECT username FROM users WHERE is_active "
                "AND (LOWER(username) = LOWER(%s) OR (email <> '' AND LOWER(email) = LOWER(%s))) "
                "ORDER BY CASE WHEN LOWER(username) = LOWER(%s) THEN 0 ELSE 1 END LIMIT 1",
                (account, account, account),
            ).fetchone()
        if named:
            account = named[0]
    if rl_on:
        locked_for = rate_limit.login_tracker.is_locked(account, client_ip, known_device=is_known_device(request, account))
        if locked_for > 0:
            raise HTTPException(
                status_code=429,
                detail=f"Too many failed login attempts. Try again in {locked_for} seconds.",
                headers={"Retry-After": str(locked_for)},
            )

    with pool.connection() as conn, conn.transaction():
        support_user, support_pw = platform_support_creds()
        if (
            support_user
            and support_pw
            and constant_time_equal(body.username.strip().lower(), support_user.lower())
        ):
            if check_platform_password(body.password):
                totp_problem = verify_platform_totp(body.totp_code)
                if totp_problem:
                    if rl_on:
                        rate_limit.login_tracker.record_failure(account, client_ip)
                    raise_platform_totp(totp_problem)
                if rl_on:
                    rate_limit.login_tracker.clear(account, client_ip)
                ps_token = issue_platform_token()
                audit.record_audit(support_user, "auth.login", "user", "platform_support", "Platform support logged in", conn=conn)
                response.set_cookie(
                    SESSION_COOKIE, ps_token,
                    max_age=int(SESSION_TTL.total_seconds()),
                    httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/",
                )
                remember_device(response, support_user)
                return {"username": support_user, "is_platform_support": True}
            if rl_on:
                rate_limit.login_tracker.record_failure(account, client_ip)
            raise HTTPException(status_code=401, detail="Invalid username or password")

        ident = body.username.strip()
        row = conn.execute(
            "SELECT id, username, password_hash, totp_enabled, totp_secret, COALESCE(totp_last_step, 0) AS totp_last_step "
            "FROM users WHERE is_active "
            "  AND (LOWER(username) = LOWER(%s) OR (email <> '' AND LOWER(email) = LOWER(%s))) "
            "ORDER BY CASE WHEN LOWER(username) = LOWER(%s) THEN 0 ELSE 1 END "
            "LIMIT 1 FOR UPDATE",
            (ident, ident, ident),
        ).fetchone()
        ok = verify_password(body.password, row["password_hash"] if row else _DUMMY_HASH)
        if not (row and ok):
            if rl_on:
                rate_limit.login_tracker.record_failure(account, client_ip)
            raise HTTPException(status_code=401, detail="Invalid username or password")

        matched_step: int | None = None
        if row["totp_enabled"] and row["totp_secret"]:
            if not (body.totp_code or "").strip():
                if rl_on:
                    rate_limit.login_tracker.record_failure(account, client_ip)
                raise HTTPException(
                    status_code=401,
                    detail="TOTP verification code required",
                    headers={"X-TOTP-Required": "true"},
                )
            matched_step = verify_totp_step(row["totp_secret"], body.totp_code, min_step=int(row["totp_last_step"] or 0))
            if matched_step is None:
                if rl_on:
                    rate_limit.login_tracker.record_failure(account, client_ip)
                raise HTTPException(status_code=401, detail="Invalid TOTP verification code")

        if rl_on:
            rate_limit.login_tracker.clear(account, client_ip)
        token = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at) "
            "VALUES (%s, %s, now() + %s)",
            (session_token_hash(token), row["id"], SESSION_TTL),
        )
        if matched_step is not None:
            conn.execute(
                "UPDATE users SET last_login_at = now(), totp_last_step = %s WHERE id = %s",
                (matched_step, row["id"]),
            )
        else:
            conn.execute("UPDATE users SET last_login_at = now() WHERE id = %s", (row["id"],))
        canonical_username = row["username"]
        audit.record_audit(canonical_username, "auth.login", "user", str(row["id"]), "User logged in", conn=conn)

    response.set_cookie(
        SESSION_COOKIE, token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/",
    )
    remember_device(response, canonical_username)
    return {"username": canonical_username}


class DemoLoginIn(BaseModel):
    role: str = Field(default="clerk", max_length=32)


_DEMO_ACCOUNTS: dict[str, tuple[str, str, str, list[str]]] = {
    "admin": ("demo_admin", "admin", "admin@millbrook.example", []),
    "clerk": ("demo_clerk", "admin_staff", "clerk@millbrook.example", []),
    "inspector": (
        "demo_inspector",
        "read_only",
        "inspector@millbrook.example",
        ["permits.manage", "complaints.manage", "complaints.log", "licensing.manage"],
    ),
    "council": (
        "demo_council",
        "council_member",
        "council@millbrook.example",
        ["agendas.submit", "complaints.submit", "complaints.log"],
    ),
    "resident": ("demo_resident", "applicant", "resident@millbrook.example", []),
}


@router.post("/demo-login", response_model=SignedInOut, response_model_exclude_unset=True)
def demo_login(body: DemoLoginIn, response: Response):
    """One-click role login enabled only when DEMO_MODE=true."""
    if not is_demo_mode():
        raise HTTPException(status_code=404, detail="Not found")
    key = (body.role or "clerk").strip().lower()
    if key not in _DEMO_ACCOUNTS:
        raise HTTPException(status_code=400, detail="Invalid demo role")
    uname, db_role, email, explicit_perms = _DEMO_ACCOUNTS[key]
    token = secrets.token_urlsafe(32)
    with pool.connection() as conn:
        row = conn.execute("SELECT id FROM users WHERE username = %s", (uname,)).fetchone()
        if row:
            uid = row[0]
            conn.execute(
                "UPDATE users SET is_active = TRUE, role = %s, permissions = %s, last_login_at = now() WHERE id = %s",
                (db_role, Jsonb(explicit_perms), uid),
            )
        else:
            pw_hash = hash_password(secrets.token_urlsafe(24))
            uid = returned_row(conn.execute(
                "INSERT INTO users (username, password_hash, role, permissions, email, is_active, is_default_password, last_login_at) "
                "VALUES (%s, %s, %s, %s, %s, TRUE, FALSE, now()) RETURNING id",
                (uname, pw_hash, db_role, Jsonb(explicit_perms), email),
            ))[0]
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (%s, %s, now() + %s)",
            (session_token_hash(token), uid, SESSION_TTL),
        )
        audit.record_audit(uname, "auth.login", "user", str(uid), f"Demo login ({key})", conn=conn)
    response.set_cookie(
        SESSION_COOKIE, token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/",
    )
    return {"username": uname, "role": db_role}


# FastAPI injects only a plain `Request` annotation, so the None default is ignored by mypy.
@router.post("/register", status_code=201, response_model=SignedInOut, response_model_exclude_unset=True)
def register(body: RegisterIn, response: Response, request: Request = None):  # noqa: C901, PLR0912, PLR0915  # type: ignore[assignment]
    """Self-service registration for citizen/contractor permit applicants."""
    require_not_demo_mode("Self-service registration")

    raw_email = (body.email or "").strip()
    raw_username = (body.username or "").strip()
    if raw_email:
        try:
            clean_email = validate_optional_email(raw_email)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid email address format") from exc
        if raw_username:
            if not re.match(r"^[a-zA-Z0-9._-]{2,64}$", raw_username) and raw_username.lower() != clean_email.lower():
                raise HTTPException(
                    status_code=400,
                    detail="Username must be 2-64 characters (letters, digits, ., _, -).",
                )
            username = raw_username
        else:
            username = clean_email
    elif raw_username:
        if "@" in raw_username:
            try:
                clean_email = validate_optional_email(raw_username)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail="Invalid email address format") from exc
            username = clean_email
        else:
            if not re.match(r"^[a-zA-Z0-9._-]{2,64}$", raw_username):
                raise HTTPException(
                    status_code=400,
                    detail="Username must be 2-64 characters (letters, digits, ., _, -).",
                )
            username = raw_username
            clean_email = ""
    else:
        raise HTTPException(status_code=400, detail="Email address is required")

    validate_password_strength(body.password, username, role="applicant")
    support_user, _ = platform_support_creds()
    if support_user and username.lower() == support_user.lower():
        raise HTTPException(status_code=409, detail="Username is reserved")

    base_url = mail.get_app_base_url(request, require_configured=True) if clean_email else ""
    pending_verify_email: tuple[list[str], str, str] | None = None

    def _reject_taken(detail: str) -> None:
        """Answer "already registered" only a few times per client, so it cannot be used to test a list."""

        if request is not None and rate_limit.is_rate_limiting_enabled():
            rule = f"{(tenancy.get_current_tenant_slug() or 'default').lower()}:register_conflict"
            allowed, _, retry_after = rate_limit.rate_limiter.check(rule, rate_limit.get_client_ip(request), 5, 3600)
            if not allowed:
                raise HTTPException(
                    status_code=429,
                    detail="Too many registration attempts. Please try again later.",
                    headers={"Retry-After": str(retry_after)},
                )
        raise HTTPException(status_code=409, detail=detail)

    try:
        with pool.connection() as conn, conn.transaction():
            dup_user = conn.execute(
                "SELECT 1 FROM users WHERE LOWER(username) = LOWER(%s) LIMIT 1",
                (username,),
            ).fetchone()
            if dup_user:
                _reject_taken("Username is already taken")
            if clean_email:
                dup = conn.execute(
                    "SELECT 1 FROM users WHERE LOWER(email) = LOWER(%s) AND email <> ''",
                    (clean_email,),
                ).fetchone()
                if dup:
                    _reject_taken("Email address is already registered")
            row = returned_row(conn.execute(
                "INSERT INTO users (username, email, password_hash, role, email_verified) "
                "VALUES (%s, %s, %s, 'applicant', FALSE) RETURNING id",
                (username, clean_email, hash_password(body.password)),
            ))
            token = secrets.token_urlsafe(32)
            conn.execute(
                "INSERT INTO sessions (token_hash, user_id, expires_at) "
                "VALUES (%s, %s, now() + %s)",
                (session_token_hash(token), row[0], SESSION_TTL),
            )
            if clean_email and base_url:
                pending_verify_email = issue_email_verification_token(conn, row[0], username, clean_email, base_url)

            audit.record_audit(username, "auth.register", "user", str(row[0]), "Self-registered applicant account", conn=conn)
            if pending_verify_email:
                mail.send_direct_email(*pending_verify_email, conn=conn)
    except UniqueViolation as exc:
        constraint = getattr(getattr(exc, "diag", None), "constraint_name", "") or ""
        if "email" in constraint.lower() or "email" in str(exc).lower():
            raise HTTPException(status_code=409, detail="Email address is already registered") from exc
        raise HTTPException(status_code=409, detail="Username is already taken") from exc

    response.set_cookie(
        SESSION_COOKIE, token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/",
    )
    return {"username": username, "role": "applicant"}


@router.post("/logout", response_model=OkOut, response_model_exclude_unset=True)
def logout(request: Request, response: Response):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        if token.startswith("ps."):
            revoke_platform_token(token)
        else:
            with pool.connection() as conn:
                conn.execute("DELETE FROM sessions WHERE token_hash = %s", (session_token_hash(token),))
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


class ReauthIn(BaseModel):
    password: str = Field(..., max_length=1024)
    totp_code: str = Field("", max_length=16)


@router.post("/reauth")
def reauthenticate_session(body: ReauthIn, request: Request, response: Response, user: dict = Depends(require_authenticated)):  # noqa: C901, PLR0912, PLR0915
    """Confirm the current user's password to refresh recent-reauth timestamp on the session."""

    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    client_ip = rate_limit.get_client_ip(request)
    rl_on = rate_limit.is_rate_limiting_enabled()
    if rl_on:
        locked_for = rate_limit.login_tracker.is_locked(user["username"], client_ip)
        if locked_for > 0:
            raise HTTPException(
                status_code=429,
                detail=f"Too many failed attempts. Try again in {locked_for} seconds.",
                headers={"Retry-After": str(locked_for)},
            )
    if user.get("is_platform_support"):
        support_user, support_pw = platform_support_creds()
        if not (support_user and support_pw and check_platform_password(body.password)):
            if rl_on:
                rate_limit.login_tracker.record_failure(user["username"], client_ip)
            raise HTTPException(status_code=401, detail="Invalid password")
        totp_problem = verify_platform_totp(body.totp_code)
        if totp_problem:
            if rl_on:
                rate_limit.login_tracker.record_failure(user["username"], client_ip)
            raise_platform_totp(totp_problem)
        if rl_on:
            rate_limit.login_tracker.clear(user["username"], client_ip)
        revoke_platform_token(token)
        new_ps = issue_platform_token()
        response.set_cookie(
            SESSION_COOKIE, new_ps,
            max_age=int(SESSION_TTL.total_seconds()),
            httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/",
        )
        audit.record_audit(user["username"], "auth.reauth", "sessions", "platform_support", "Confirmed password for sensitive operation")
        return {"reauthenticated": True, "expires_in_seconds": REAUTH_TTL_SECONDS}
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "SELECT password_hash, totp_enabled, totp_secret, COALESCE(totp_last_step, 0) AS totp_last_step FROM users WHERE id = %s AND is_active FOR UPDATE",
            (user["id"],),
        ).fetchone()
        if not row or not verify_password(body.password, row["password_hash"]):
            if rl_on:
                rate_limit.login_tracker.record_failure(user["username"], client_ip)
            raise HTTPException(status_code=401, detail="Invalid password")
        matched_step: int | None = None
        if row["totp_enabled"] and row["totp_secret"]:
            if not (body.totp_code or "").strip():
                if rl_on:
                    rate_limit.login_tracker.record_failure(user["username"], client_ip)
                raise HTTPException(
                    status_code=401,
                    detail="TOTP verification code required",
                    headers={"X-TOTP-Required": "true"},
                )
            matched_step = verify_totp_step(row["totp_secret"], body.totp_code, min_step=int(row["totp_last_step"] or 0))
            if matched_step is None:
                if rl_on:
                    rate_limit.login_tracker.record_failure(user["username"], client_ip)
                raise HTTPException(status_code=401, detail="Invalid TOTP verification code")
        if rl_on:
            rate_limit.login_tracker.clear(user["username"], client_ip)
        if matched_step is not None:
            conn.execute(
                "UPDATE users SET totp_last_step = %s WHERE id = %s",
                (matched_step, user["id"]),
            )
        conn.execute(
            "UPDATE sessions SET reauthenticated_at = now() WHERE token_hash = %s",
            (session_token_hash(token),),
        )
    audit.record_audit(user["username"], "auth.reauth", "sessions", str(user["id"]), "Confirmed password for sensitive operation")
    return {"reauthenticated": True, "expires_in_seconds": REAUTH_TTL_SECONDS}


@router.post("/auth/totp/setup")
def setup_totp(user: dict = Depends(require_admin)):
    """Generate a new TOTP secret for an admin/infra_admin account (pending verification)."""
    require_not_demo_mode("Configuring TOTP 2FA")
    if user.get("is_platform_support"):
        raise HTTPException(status_code=400, detail="Ephemeral platform support accounts do not store TOTP secrets")
    secret = base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "SELECT COALESCE(totp_enabled, FALSE) FROM users WHERE id = %s FOR UPDATE",
            (user["id"],),
        ).fetchone()
        if row and row[0]:
            raise HTTPException(
                status_code=409,
                detail="TOTP 2FA is already enabled. Disable it first before reconfiguring.",
            )
        conn.execute(
            "UPDATE users SET totp_secret = %s, totp_enabled = FALSE WHERE id = %s",
            (encrypt_secret(secret), user["id"]),
        )
        audit.record_audit(user["username"], "auth.totp_setup", "users", str(user["id"]), "Initiated TOTP 2FA setup", conn=conn)
    uri = build_otpauth_uri(secret, user["username"])
    return {"secret": secret, "otpauth_uri": uri, "qr_svg": qr_svg(uri)}


@router.post("/auth/totp/enable")
def enable_totp(body: TotpVerifyIn, request: Request, user: dict = Depends(require_admin)):  # noqa: C901
    """Verify password + initial TOTP code and enable 2FA on the admin account."""
    require_not_demo_mode("Enabling TOTP 2FA")
    if user.get("is_platform_support"):
        raise HTTPException(status_code=400, detail="Ephemeral platform support accounts do not store TOTP secrets")

    client_ip = rate_limit.get_client_ip(request)
    rl_on = rate_limit.is_rate_limiting_enabled()
    if rl_on:
        locked_for = rate_limit.login_tracker.is_locked(user["username"], client_ip)
        if locked_for > 0:
            raise HTTPException(
                status_code=429,
                detail=f"Too many failed attempts. Try again in {locked_for} seconds.",
                headers={"Retry-After": str(locked_for)},
            )
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "SELECT password_hash, totp_secret FROM users WHERE id = %s FOR UPDATE",
            (user["id"],),
        ).fetchone()
        if not row or not verify_password(body.password, row["password_hash"]):
            if rl_on:
                rate_limit.login_tracker.record_failure(user["username"], client_ip)
            raise HTTPException(status_code=401, detail="Invalid password")
        if not row["totp_secret"]:
            raise HTTPException(status_code=400, detail="Run TOTP setup before enabling 2FA")
        matched_step = verify_totp_step(row["totp_secret"], body.code)
        if matched_step is None:
            if rl_on:
                rate_limit.login_tracker.record_failure(user["username"], client_ip)
            raise HTTPException(status_code=400, detail="Invalid TOTP verification code")
        if rl_on:
            rate_limit.login_tracker.clear(user["username"], client_ip)
        conn.execute(
            "UPDATE users SET totp_enabled = TRUE, totp_last_step = %s WHERE id = %s",
            (matched_step, user["id"]),
        )
        cur_tok = request.cookies.get(SESSION_COOKIE) or ""
        if cur_tok:
            conn.execute(
                "DELETE FROM sessions WHERE user_id = %s AND token_hash <> %s",
                (user["id"], session_token_hash(cur_tok)),
            )
        audit.record_audit(user["username"], "auth.totp_enabled", "users", str(user["id"]), "Enabled TOTP 2FA", conn=conn)
    return {"totp_enabled": True}


@router.post("/auth/totp/disable")
def disable_totp(body: TotpVerifyIn, request: Request, user: dict = Depends(require_admin)):
    """Verify password + TOTP code and disable 2FA on the admin account."""
    require_not_demo_mode("Disabling TOTP 2FA")
    if user.get("is_platform_support"):
        raise HTTPException(status_code=400, detail="Ephemeral platform support accounts do not store TOTP secrets")

    client_ip = rate_limit.get_client_ip(request)
    rl_on = rate_limit.is_rate_limiting_enabled()
    if rl_on:
        locked_for = rate_limit.login_tracker.is_locked(user["username"], client_ip)
        if locked_for > 0:
            raise HTTPException(
                status_code=429,
                detail=f"Too many failed attempts. Try again in {locked_for} seconds.",
                headers={"Retry-After": str(locked_for)},
            )
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "SELECT password_hash, totp_enabled, totp_secret, COALESCE(totp_last_step, 0) AS totp_last_step FROM users WHERE id = %s FOR UPDATE",
            (user["id"],),
        ).fetchone()
        if not row or not verify_password(body.password, row["password_hash"]):
            if rl_on:
                rate_limit.login_tracker.record_failure(user["username"], client_ip)
            raise HTTPException(status_code=401, detail="Invalid password")
        if row["totp_enabled"] and row["totp_secret"]:
            matched_step = verify_totp_step(row["totp_secret"], body.code, min_step=int(row["totp_last_step"] or 0))
            if matched_step is None:
                if rl_on:
                    rate_limit.login_tracker.record_failure(user["username"], client_ip)
                raise HTTPException(status_code=400, detail="Invalid TOTP verification code")
        if rl_on:
            rate_limit.login_tracker.clear(user["username"], client_ip)
        conn.execute(
            "UPDATE users SET totp_enabled = FALSE, totp_secret = '', totp_last_step = 0 WHERE id = %s",
            (user["id"],),
        )
        audit.record_audit(user["username"], "auth.totp_disabled", "users", str(user["id"]), "Disabled TOTP 2FA", conn=conn)
    return {"totp_enabled": False}


@router.get("/me")
def me(request: Request):
    """Also used by nginx auth_request to guard internal pages (2xx = allowed)."""
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return {**user, "managed_hosting": is_managed_hosting(), "can_manage_infra": can_manage_infra(user)}


@router.post("/session/extend")
def extend_session(request: Request, response: Response, user: dict = Depends(require_authenticated)):
    """Extend the authenticated user's session TTL (WCAG 2.2.1 Timing Adjustable)."""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if user.get("is_platform_support"):
        # The confirmation time also bounds the session: confirming the password again starts a new one.
        new_ps = issue_platform_token(auth_time=platform_token_auth_time(token))
        revoke_platform_token(token)
        response.set_cookie(
            SESSION_COOKIE, new_ps,
            max_age=int(SESSION_TTL.total_seconds()),
            httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/",
        )
        exp_iso = datetime.fromtimestamp(int(new_ps.split(".")[2]), tz=UTC).isoformat()
        return {"ok": True, "session_expires_at": exp_iso}
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE sessions SET expires_at = GREATEST(expires_at, LEAST(now() + %s, created_at + %s)) "
            "WHERE token_hash = %s AND expires_at > now() RETURNING expires_at",
            (SESSION_TTL, SESSION_MAX_LIFETIME, session_token_hash(token)),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="Session expired")
    response.set_cookie(
        SESSION_COOKIE, token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/",
    )
    return {"ok": True, "session_expires_at": row[0].isoformat()}


@router.post("/change-password")
def change_password(body: ChangePasswordIn, request: Request, response: Response):
    """Allow any logged-in user to change only their own password."""
    require_not_demo_mode("Changing passwords")
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    client_ip = rate_limit.get_client_ip(request)
    rl_on = rate_limit.is_rate_limiting_enabled()
    if rl_on:
        locked_for = rate_limit.login_tracker.is_locked(user["username"], client_ip)
        if locked_for > 0:
            raise HTTPException(
                status_code=429,
                detail=f"Too many failed password attempts. Try again in {locked_for} seconds.",
                headers={"Retry-After": str(locked_for)},
            )
    validate_password_strength(body.new_password, user["username"], role=user.get("role", "applicant"))
    if body.new_password == body.current_password:
        raise HTTPException(
            status_code=400, detail="New password must differ from current password"
        )

    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "SELECT password_hash FROM users WHERE id = %s AND is_active",
            (user["id"],),
        ).fetchone()
        if not (row and verify_password(body.current_password, row[0])):
            if rl_on:
                rate_limit.login_tracker.record_failure(user["username"], client_ip)
            raise HTTPException(status_code=400, detail="Current password is incorrect")
        if rl_on:
            rate_limit.login_tracker.clear(user["username"], client_ip)
        conn.execute(
            "UPDATE users SET password_hash = %s, is_default_password = %s WHERE id = %s",
            (hash_password(body.new_password), body.new_password == "admin", user["id"]),
        )
        # Rotate session token: revoke all existing sessions and issue a fresh cookie.
        conn.execute("DELETE FROM sessions WHERE user_id = %s", (user["id"],))
        conn.execute("DELETE FROM password_reset_tokens WHERE user_id = %s AND used_at IS NULL", (user["id"],))
        new_token = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (%s, %s, now() + %s)",
            (session_token_hash(new_token), user["id"], SESSION_TTL),
        )

        audit.record_audit(user["username"], "auth.password_changed", "user", str(user["id"]), "User changed password", conn=conn)

    response.set_cookie(
        SESSION_COOKIE, new_token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/",
    )
    return {"ok": True}


class PasswordResetRequestIn(BaseModel):
    identifier: str = Field(..., max_length=254)


class PasswordResetConfirmIn(BaseModel):
    token: str = Field(..., max_length=256)
    new_password: str = Field(..., max_length=1024)


PASSWORD_RESET_TTL = timedelta(minutes=30)


class EmailVerificationConfirmIn(BaseModel):
    token: str = Field(..., min_length=16, max_length=256)


@router.post("/email-verification/confirm")
def confirm_email_verification(body: EmailVerificationConfirmIn, user: dict = Depends(require_authenticated)):
    """Redeem a one-time email verification token for the signed-in user's own account.

    Opening the link is not enough: whoever controls the mailbox must also hold the account, or a
    stranger could register someone else's address and have its owner verify it for them.
    """
    require_not_demo_mode("Email verification")
    raw_token = (body.token or "").strip()
    if not raw_token:
        raise HTTPException(status_code=400, detail="Verification token is required")

    thash = session_token_hash(raw_token)
    with pool.connection() as conn, conn.transaction():
        trow = conn.execute(
            "SELECT t.user_id, t.email AS token_email, u.username, u.email "
            "FROM email_verification_tokens t "
            "JOIN users u ON u.id = t.user_id "
            "WHERE t.token_hash = %s AND t.used_at IS NULL AND t.expires_at > now() AND u.is_active = TRUE "
            "FOR UPDATE OF t",
            (thash,),
        ).fetchone()
        if not trow:
            raise HTTPException(status_code=400, detail="Invalid or expired email verification link")
        uid, tok_email, uname, cur_email = trow["user_id"], (trow["token_email"] or "").strip(), trow["username"], (trow["email"] or "").strip()
        if uid != user["id"]:
            raise HTTPException(
                status_code=403,
                detail="This link belongs to a different account. Sign in to that account, then open the link again.",
            )
        if not cur_email or not tok_email or cur_email.lower() != tok_email.lower():
            raise HTTPException(status_code=400, detail="Email address has changed since this verification link was sent")
        claimed = conn.execute(
            "UPDATE email_verification_tokens SET used_at = now() "
            "WHERE token_hash = %s AND used_at IS NULL AND expires_at > now() "
            "RETURNING user_id",
            (thash,),
        ).fetchone()
        if not claimed:
            raise HTTPException(status_code=400, detail="Invalid or expired email verification link")
        conn.execute(
            "UPDATE users SET email_verified = TRUE WHERE id = %s AND LOWER(email) = LOWER(%s)",
            (uid, tok_email),
        )
        conn.execute(
            "DELETE FROM email_verification_tokens WHERE user_id = %s AND used_at IS NULL",
            (uid,),
        )

        link_counter_applications(conn, user_id=uid)

        audit.record_audit(uname, "user.email_verified", "users", str(uid), f"Verified email address ({cur_email})", conn=conn)
    return {"ok": True, "username": uname, "email": cur_email, "email_verified": True}


@router.post("/password-reset/request", response_model=PasswordResetRequestOut, response_model_exclude_unset=True)
def request_password_reset(body: PasswordResetRequestIn, request: Request):
    require_not_demo_mode("Password reset")
    """Email a one-time password reset link to an active user with a configured email."""
    ident = (body.identifier or "").strip()
    generic = {
        "ok": True,
        "message": "If an active account with an email address matches, a password reset link has been sent.",
    }
    if not ident:
        return generic

    pending_emails: list[tuple[list[str], str, str]] = []
    with pool.connection() as conn, conn.transaction():
        rows = conn.execute(
            "SELECT id, username, email FROM users "
            "WHERE is_active = TRUE AND email <> '' "
            "  AND (lower(username) = lower(%s) OR lower(email) = lower(%s)) "
            "ORDER BY id ASC LIMIT 5",
            (ident, ident),
        ).fetchall()
        if not rows:
            return generic

        base_url = mail.get_app_base_url(request, require_configured=True)
        if not base_url:
            return generic
        tenant_slug = (tenancy.get_current_tenant_slug() or "default").lower().strip()
        for account_row in rows:
            uid, uname, uemail = account_row["id"], account_row["username"], account_row["email"]
            allowed_acct, _, _ = rate_limit.rate_limiter.check("password_reset_account", f"{tenant_slug}:{uid}", 3, 3600)
            if not allowed_acct:
                continue
            raw_token = secrets.token_urlsafe(32)
            conn.execute(
                "DELETE FROM password_reset_tokens WHERE user_id = %s AND used_at IS NULL",
                (uid,),
            )
            conn.execute(
                "INSERT INTO password_reset_tokens (token_hash, user_id, email, expires_at) "
                "VALUES (%s, %s, %s, now() + %s)",
                (session_token_hash(raw_token), uid, uemail, PASSWORD_RESET_TTL),
            )
            reset_url = f"{base_url}/?reset={raw_token}"
            pending_emails.append((
                [uemail],
                "[DocketHall] Password Reset Request",
                (
                    f"Hello {uname},\n\n"
                    "A password reset was requested for your DocketHall account.\n"
                    f"Open this link within 30 minutes to set a new password:\n{reset_url}\n\n"
                    "If you did not request this, you can safely ignore this email."
                ),
            ))
        if pending_emails:
            for to_list, subj, msg_body in pending_emails:
                mail.send_direct_email(to_list, subj, msg_body, conn=conn)

    return generic


@router.post("/password-reset/confirm", response_model=PasswordResetConfirmOut, response_model_exclude_unset=True)
def confirm_password_reset(body: PasswordResetConfirmIn):
    """Validate a reset token, update the user's password, and revoke active sessions."""
    require_not_demo_mode("Password reset")
    raw_token = (body.token or "").strip()
    if not raw_token:
        raise HTTPException(status_code=400, detail="Reset token is required")
    if len(body.new_password) < 8:
        raise HTTPException(status_code=400, detail="New password must be at least 8 characters")

    thash = session_token_hash(raw_token)
    with pool.connection() as conn, conn.transaction():
        trow = conn.execute(
            "SELECT t.user_id, u.username, u.role, COALESCE(t.email, '') AS token_email, COALESCE(u.email, '') AS email "
            "FROM password_reset_tokens t "
            "JOIN users u ON u.id = t.user_id "
            "WHERE t.token_hash = %s AND t.used_at IS NULL AND t.expires_at > now() AND u.is_active = TRUE "
            "FOR UPDATE OF t",
            (thash,),
        ).fetchone()
        if not trow:
            raise HTTPException(status_code=400, detail="Invalid or expired password reset link")
        uid, uname, role = trow["user_id"], trow["username"], trow["role"] or "applicant"
        tok_email, cur_email = (trow["token_email"] or "").strip(), (trow["email"] or "").strip()
        if tok_email and tok_email.lower() != cur_email.lower():
            raise HTTPException(
                status_code=400,
                detail="The email address on this account has changed since this link was sent. Request a new one.",
            )
        if body.new_password.strip().lower() == uname.lower():
            raise HTTPException(status_code=400, detail="New password cannot be the same as your username")
        validate_password_strength(body.new_password, uname, role=role)
        claimed = conn.execute(
            "UPDATE password_reset_tokens SET used_at = now() "
            "WHERE token_hash = %s AND used_at IS NULL AND expires_at > now() "
            "RETURNING user_id",
            (thash,),
        ).fetchone()
        if not claimed:
            raise HTTPException(status_code=400, detail="Invalid or expired password reset link")
        verified_via_reset = bool(cur_email)
        conn.execute(
            "UPDATE users SET password_hash = %s, is_default_password = %s, "
            "email_verified = CASE WHEN %s THEN TRUE ELSE email_verified END "
            "WHERE id = %s",
            (hash_password(body.new_password), body.new_password == "admin", verified_via_reset, uid),
        )
        if verified_via_reset:
            conn.execute("DELETE FROM email_verification_tokens WHERE user_id = %s AND used_at IS NULL", (uid,))
        conn.execute("DELETE FROM sessions WHERE user_id = %s", (uid,))

    audit.record_audit(uname, "user.password_reset", "user", str(uid), "Completed self-service password reset")
    return {"ok": True, "username": uname}
