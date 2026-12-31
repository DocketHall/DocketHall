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

"""Signing in and out, confirming the password again, and the session that is running."""
import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .. import audit
from ..limits import rate_limit
from ..people import saved_contact
from ..auth import session_queries
from ..auth.config import COOKIE_SECURE, SESSION_COOKIE, is_demo_mode
from ..auth.passwords import _DUMMY_HASH, hash_password, verify_password
from ..auth.platform_support import (
    check_platform_password,
    has_second_factor,
    is_reserved_platform_username,
    is_second_factor_missing,
    issue_platform_token,
    platform_support_creds,
    platform_token_auth_time,
    raise_platform_totp,
    revoke_platform_token,
    verify_platform_token,
)
from ..auth.passwords import min_password_length
from ..auth.usernames import NAMED_ACCOUNT
from ..auth.roles import browses_as_resident, does_staff_work, has_workspace
from ..auth.sessions import (
    REAUTH_TTL_SECONDS,
    can_manage_infra,
    current_user,
    is_known_device,
    remember_device,
    require_session_authenticated,
)
from ..auth.tokens import tokens_enabled
from ..db import pool
from ..env import is_managed_hosting
from ..db.rows import Row
from . import account_writes
from .attempts import (
    WrongCode,
    check_support_code,
    confirm_password,
    count_failure,
    count_wrong_confirmation,
    forget_failures,
    forget_wrong_confirmations,
    refuse_confirming_if_locked,
    refuse_for_now,
    refuse_if_locked,
    used_code,
)
from .models import LoginOut, SignedOutOut, SignedInOut
from .session_cookie import set_session_cookie
from .answers import MeOut, ReauthenticatedOut, SessionExtendedOut


router = APIRouter(prefix="/api")


class LoginIn(BaseModel):
    username: str = Field(..., max_length=254)
    password: str = Field(..., max_length=1024)
    totp_code: str = Field(default="", max_length=16)


def _sign_in_support(body: LoginIn, request: Request, response: Response, client_ip: str) -> dict:
    support_user, _ = platform_support_creds()
    known = is_known_device(request, support_user)
    two_factor = has_second_factor()
    refuse_if_locked(support_user, client_ip, known_device=known or two_factor)
    # Failures from other addresses do not stop someone with the right password and code, or anybody who knows
    # the name could keep support out of every city. Meanwhile no answer says whether the password was right.
    held = 0
    if two_factor:
        held = rate_limit.login_tracker.is_locked(support_user, client_ip, known_device=known)
    if held and not body.totp_code.strip():
        raise_platform_totp("TOTP verification code required")
    try:
        if not check_platform_password(body.password):
            raise HTTPException(status_code=401, detail="Invalid username or password")
        if is_second_factor_missing():
            raise HTTPException(
                status_code=403,
                detail="Platform support sign-in is off on this server until PLATFORM_SUPPORT_TOTP_SECRET is set. "
                "See docs/SELF_HOSTING.md.",
            )
        check_support_code(body.totp_code)
    except HTTPException as exc:
        if exc.status_code == 401:
            count_failure(support_user, client_ip)
        if held:
            raise refuse_for_now(held) from exc
        raise
    forget_failures(support_user, client_ip)
    token = issue_platform_token()
    audit.record_event(support_user, "auth.login", "users", "platform_support", "Platform support logged in")
    set_session_cookie(response, token)
    remember_device(response, support_user)
    return {"username": support_user, "is_platform_support": True}


def _find_account(ident: str) -> Row | None:
    with pool.connection() as conn:
        return conn.execute(
            "SELECT id, username, password_hash FROM users WHERE is_active "
            f"AND {NAMED_ACCOUNT} "
            "ORDER BY CASE WHEN LOWER(username) = LOWER(%s) THEN 0 ELSE 1 END LIMIT 1",
            (ident, ident, ident),
        ).fetchone()


def _start_session_for(found: Row, totp_code: str) -> tuple[str, str]:
    """The session token and the username, for an account whose password was right."""
    with pool.connection() as conn, conn.transaction():
        row = conn.execute(
            "SELECT id, username, totp_enabled, totp_secret, COALESCE(totp_last_step, 0) AS totp_last_step "
            "FROM users WHERE id = %s AND is_active AND password_hash = %s FOR UPDATE",
            (found["id"], found["password_hash"]),
        ).fetchone()
        if not row:  # disabled, or given another password, since it was read above
            raise HTTPException(status_code=401, detail="Invalid username or password")
        step = used_code(row, totp_code)
        token = session_queries.start_session(conn, row["id"])
        account_writes.record_sign_in(conn, row["id"], step)
        canonical_username = row["username"]
        audit.record_audit(canonical_username, "auth.login", "users", str(row["id"]), "User logged in", conn=conn)
    return token, canonical_username


@router.post("/login", response_model=LoginOut, response_model_exclude_unset=True)
def login(body: LoginIn, request: Request, response: Response):
    client_ip = rate_limit.get_client_ip(request)
    ident = body.username.strip()
    if is_reserved_platform_username(ident) and all(platform_support_creds()):
        return _sign_in_support(body, request, response, client_ip)
    found = _find_account(ident)
    # Count failures against the account, whether it was named by username or by email.
    account = found["username"] if found else ident
    refuse_if_locked(account, client_ip, known_device=is_known_device(request, account))
    # Slow on purpose, so no database connection is held meanwhile.
    ok = verify_password(body.password, found["password_hash"] if found else _DUMMY_HASH)
    if not (found and ok):
        count_failure(account, client_ip)
        raise HTTPException(status_code=401, detail="Invalid username or password")
    try:
        token, canonical_username = _start_session_for(found, body.totp_code)
    except WrongCode:
        count_failure(account, client_ip)
        raise
    forget_failures(account, client_ip)

    set_session_cookie(response, token)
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
        ["permits.manage", "complaints.manage", "complaints.work_orders", "complaints.log", "licensing.manage"],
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
    with pool.connection() as conn:
        row = conn.execute("SELECT id FROM users WHERE username = %s", (uname,)).fetchone()
        if row:
            uid = row[0]
            account_writes.reuse_demo_account(conn, uid, db_role, explicit_perms)
        else:
            pw_hash = hash_password(secrets.token_urlsafe(24))
            uid = account_writes.create_demo_account(conn, uname, pw_hash, db_role, explicit_perms, email)
        token = session_queries.start_session(conn, uid)
        audit.record_audit(uname, "auth.login", "users", str(uid), f"Demo login ({key})", conn=conn)
    set_session_cookie(response, token)
    return {"username": uname, "role": db_role}


@router.post("/logout", response_model=SignedOutOut, response_model_exclude_unset=True)
def logout(request: Request, response: Response):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        if token.startswith("ps."):
            if verify_platform_token(token):  # anybody can send a made-up one, and each would be kept
                revoke_platform_token(token)
        else:
            with pool.connection() as conn:
                session_queries.end_session(conn, token)
    response.delete_cookie(SESSION_COOKIE, path="/", secure=COOKIE_SECURE)
    return {"ok": True}


class ReauthIn(BaseModel):
    password: str = Field(..., max_length=1024)
    totp_code: str = Field("", max_length=16)


def _reauthenticate_support(body: ReauthIn, response: Response, user: dict, token: str, client_ip: str) -> dict:
    # Holding a support session, this person is not kept waiting by failures from other addresses.
    refuse_if_locked(user["username"], client_ip, "password", known_device=has_second_factor())
    try:
        if not check_platform_password(body.password):
            raise HTTPException(status_code=401, detail="Invalid password")
        check_support_code(body.totp_code)
    except HTTPException as exc:
        if exc.status_code == 401:
            count_failure(user["username"], client_ip)
        raise
    forget_failures(user["username"], client_ip)
    revoke_platform_token(token)
    new_ps = issue_platform_token()
    set_session_cookie(response, new_ps)
    audit.record_event(user["username"], "auth.reauth", "sessions", "platform_support", "Confirmed password for sensitive operation")
    return {"reauthenticated": True, "expires_in_seconds": REAUTH_TTL_SECONDS}


@router.post("/reauth", response_model=ReauthenticatedOut, response_model_exclude_unset=True)
def reauthenticate_session(body: ReauthIn, request: Request, response: Response, user: dict = Depends(require_session_authenticated)):
    """Confirm the current user's password to refresh recent-reauth timestamp on the session."""

    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if user.get("is_platform_support"):
        return _reauthenticate_support(body, response, user, token, rate_limit.get_client_ip(request))
    refuse_confirming_if_locked(user, request)
    confirmed = confirm_password(user, body.password, request)
    try:
        with pool.connection() as conn, conn.transaction():
            row = conn.execute(
                "SELECT totp_enabled, totp_secret, COALESCE(totp_last_step, 0) AS totp_last_step FROM users "
                "WHERE id = %s AND is_active AND password_hash = %s FOR UPDATE",
                (user["id"], confirmed),
            ).fetchone()
            if not row:
                raise HTTPException(status_code=401, detail="Invalid password")
            step = used_code(row, body.totp_code)
            if step is not None:
                account_writes.remember_totp_step(conn, user["id"], step)
            session_queries.mark_reauthenticated(conn, token)
            audit.record_audit(user["username"], "auth.reauth", "sessions", user["id"], "Confirmed password for sensitive operation", conn=conn)
    except WrongCode:
        count_wrong_confirmation(user, request)
        raise
    forget_wrong_confirmations(user, request)
    return {"reauthenticated": True, "expires_in_seconds": REAUTH_TTL_SECONDS}


@router.get("/me", response_model=MeOut, response_model_exclude_unset=True)
def me(request: Request):
    """Also used by nginx auth_request to guard internal pages (2xx = allowed)."""
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if user.get("auth_method") == "pat":
        contact: dict = {}
    else:
        with pool.reading() as conn:
            contact = {
                **saved_contact.contact_details(conn, user["id"]), "totp_enabled": session_queries.has_two_factor(conn, user["id"]),
            }
    return {
        **user, **contact, "managed_hosting": is_managed_hosting(), "can_manage_infra": can_manage_infra(user),
        "does_staff_work": does_staff_work(user), "has_workspace": has_workspace(user), "browses_as_resident": browses_as_resident(user),
        "min_password_length": min_password_length(user["role"]),
        "personal_access_tokens_enabled": tokens_enabled() and not user.get("is_platform_support"),
    }


@router.post("/session/extend", response_model=SessionExtendedOut, response_model_exclude_unset=True)
def extend_session(request: Request, response: Response, user: dict = Depends(require_session_authenticated)):
    """Extend the authenticated user's session TTL (WCAG 2.2.1 Timing Adjustable)."""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if user.get("is_platform_support"):
        # The confirmation time also bounds the session: confirming the password again starts a new one.
        new_ps = issue_platform_token(auth_time=platform_token_auth_time(token))
        revoke_platform_token(token)
        set_session_cookie(response, new_ps)
        exp_iso = datetime.fromtimestamp(int(new_ps.split(".")[2]), tz=UTC).isoformat()
        return {"ok": True, "session_expires_at": exp_iso}
    with pool.connection() as conn:
        row = session_queries.extend_session(conn, token)
    if not row:
        raise HTTPException(status_code=401, detail="Session expired")
    set_session_cookie(response, token)
    return {"ok": True, "session_expires_at": row[0].isoformat()}
