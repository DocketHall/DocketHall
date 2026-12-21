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

"""Admin user management endpoints."""
import re
import secrets
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from psycopg.errors import UniqueViolation
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from .audit import record_audit
from .auth import (
    ROLE_PRESET_PERMISSIONS,
    effective_permissions,
    hash_password,
    is_reserved_platform_username,
    issue_email_verification_token,
    require_admin,
    require_admin_recent_reauth,
    require_not_demo_mode,
)
from .blog_utils import validate_optional_email
from .db import pool
from .registry import get_all_registered_modules


def _validate_permissions(perms: list[str]) -> list[str]:
    allowed: set[str] = set()
    for plist in ROLE_PRESET_PERMISSIONS.values():
        allowed.update(p for p in plist if p != "*")
    for mod in get_all_registered_modules():
        for perm in getattr(mod, "permissions", ()):
            perm_key = perm.get("key") if isinstance(perm, dict) else perm[0]
            if perm_key:
                allowed.add(perm_key)
    cleaned = sorted({str(p).strip() for p in perms if str(p).strip()})
    invalid = [p for p in cleaned if p not in allowed]
    if invalid:
        raise HTTPException(status_code=400, detail=f"Invalid permission(s): {', '.join(invalid)}")
    return cleaned

UserRole = Literal["council_member", "admin_staff", "non_admin_staff", "applicant", "read_only"]
_USERNAME_RE = re.compile(r"^[a-zA-Z0-9._-]{2,64}$")


def _validate_optional_email(raw_email: str) -> str:
    try:
        return validate_optional_email(raw_email)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid email address") from exc

_LOWER = "abcdefghjkmnpqrstuvwxyz"
_UPPER = "ABCDEFGHJKLMNPQRSTUVWXYZ"
_DIGITS = "23456789"
_SYMBOLS = "!@#$%&*"
_ALL_CHARS = _LOWER + _UPPER + _DIGITS + _SYMBOLS


def generate_password(length: int = 14) -> str:
    """Generate a random password with guaranteed character-class diversity."""
    chars = [
        secrets.choice(_LOWER),
        secrets.choice(_UPPER),
        secrets.choice(_DIGITS),
        secrets.choice(_SYMBOLS),
    ] + [secrets.choice(_ALL_CHARS) for _ in range(length - 4)]
    for i in range(len(chars) - 1, 0, -1):
        j = secrets.randbelow(i + 1)
        chars[i], chars[j] = chars[j], chars[i]
    return "".join(chars)


def _row_to_user(row) -> dict:
    explicit = list(row[6]) if len(row) > 6 and row[6] else []
    email = row[7] if len(row) > 7 and row[7] else ""
    title = row[8] if len(row) > 8 and row[8] else ""
    email_verified = bool(row[9]) if len(row) > 9 else False
    first_name = row[10] if len(row) > 10 and row[10] else ""
    last_name = row[11] if len(row) > 11 and row[11] else ""
    return {
        "id": row[0],
        "username": row[1],
        "role": row[2],
        "is_active": row[3],
        "created_at": row[4].isoformat() if row[4] else None,
        "last_login_at": row[5].isoformat() if row[5] else None,
        "permissions": explicit,
        "effective_permissions": effective_permissions(row[2], explicit),
        "email": email,
        "title": title,
        "email_verified": email_verified,
        "first_name": first_name,
        "last_name": last_name,
    }


router = APIRouter(prefix="/api/users", tags=["users"])


class CreateUserIn(BaseModel):
    username: str = Field("", max_length=254)
    role: UserRole
    email: str = Field("", max_length=254)
    first_name: str = Field("", max_length=100)
    last_name: str = Field("", max_length=100)
    title: str = Field("", max_length=120)
    permissions: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=list, max_length=100)


class UpdateUserIn(BaseModel):
    is_active: bool | None = None
    role: UserRole | None = None
    email: str | None = Field(None, max_length=254)
    first_name: str | None = Field(None, max_length=100)
    last_name: str | None = Field(None, max_length=100)
    title: str | None = Field(None, max_length=120)
    permissions: list[Annotated[str, Field(max_length=500)]] | None = Field(None, max_length=100)


@router.get("")
def list_users(_: dict = Depends(require_admin)):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, username, role, is_active, created_at, last_login_at, permissions, email, title, "
            "COALESCE(email_verified, FALSE), COALESCE(first_name, ''), COALESCE(last_name, '') "
            "FROM users ORDER BY id"
        ).fetchall()
    return [_row_to_user(r) for r in rows]


@router.post("", status_code=201)
def create_user(body: CreateUserIn, admin: dict = Depends(require_admin_recent_reauth), request: Request = None):
    require_not_demo_mode("Creating user accounts")
    clean_email = _validate_optional_email(body.email)
    username = body.username.strip() or clean_email
    if not username:
        raise HTTPException(status_code=400, detail="Username or email address is required")
    if "@" in username:
        username = _validate_optional_email(username)
        if not clean_email:
            clean_email = username
    elif not _USERNAME_RE.match(username):
        raise HTTPException(
            status_code=400,
            detail="Username must be 2-64 characters (letters, digits, ., _, -) or a valid email address.",
        )
    if is_reserved_platform_username(username):
        raise HTTPException(status_code=400, detail="Username is reserved")
    clean_perms = _validate_permissions(body.permissions)
    password = generate_password()
    from .integrations import get_app_base_url, send_direct_email

    base_url = get_app_base_url(request, require_configured=True) if clean_email else ""
    pending_verify_email: tuple[list[str], str, str] | None = None
    try:
        with pool.connection() as conn:
            if clean_email:
                dup = conn.execute(
                    "SELECT 1 FROM users WHERE LOWER(email) = LOWER(%s) AND email <> ''",
                    (clean_email,),
                ).fetchone()
                if dup:
                    raise HTTPException(status_code=409, detail="Email address is already registered")
            row = conn.execute(
                "INSERT INTO users (username, email, first_name, last_name, title, password_hash, role, permissions, email_verified) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, FALSE) "
                "RETURNING id, username, role, is_active, created_at, last_login_at, permissions, email, title, "
                "COALESCE(email_verified, FALSE), COALESCE(first_name, ''), COALESCE(last_name, '')",
                (
                    username,
                    clean_email,
                    body.first_name.strip(),
                    body.last_name.strip(),
                    body.title.strip(),
                    hash_password(password),
                    body.role,
                    Jsonb(clean_perms),
                ),
            ).fetchone()
            if clean_email and base_url:
                pending_verify_email = issue_email_verification_token(conn, row[0], username, clean_email, base_url)
    except UniqueViolation as exc:
        constraint = getattr(getattr(exc, "diag", None), "constraint_name", "") or ""
        if "email" in constraint.lower() or "email" in str(exc).lower():
            raise HTTPException(status_code=409, detail="Email address is already registered") from exc
        raise HTTPException(status_code=409, detail="Username already exists") from exc

    if pending_verify_email:
        try:
            send_direct_email(*pending_verify_email)
        except Exception:
            pass

    user = _row_to_user(row)
    user["generated_password"] = password
    record_audit(admin["username"], "user.created", "users", user["id"], f"Created user '{username}' (role={body.role})")
    return user


@router.patch("/{user_id}")
def update_user(user_id: int, body: UpdateUserIn, admin: dict = Depends(require_admin_recent_reauth)):
    require_not_demo_mode("Updating user accounts")
    if body.is_active is None and body.role is None and body.email is None and body.first_name is None and body.last_name is None and body.title is None and body.permissions is None:
        raise HTTPException(status_code=400, detail="No fields to update")
    if user_id == admin["id"]:
        if body.is_active is False:
            raise HTTPException(status_code=400, detail="Cannot disable your own account")
        if body.role is not None:
            raise HTTPException(status_code=400, detail="Cannot change your own role")

    try:
        with pool.connection() as conn, conn.transaction():
            existing = conn.execute(
                "SELECT id, role, email FROM users WHERE id = %s FOR UPDATE", (user_id,)
            ).fetchone()
            if not existing:
                raise HTTPException(status_code=404, detail="User not found")
            if existing[1] == "admin" and body.role is not None:
                raise HTTPException(status_code=400, detail="Cannot change admin role")
            if existing[1] == "admin" and body.is_active is False:
                active_admins = conn.execute(
                    "SELECT id FROM users WHERE role = 'admin' AND is_active = TRUE ORDER BY id FOR UPDATE"
                ).fetchall()
                if not any(r[0] != user_id for r in active_admins):
                    raise HTTPException(status_code=400, detail="Cannot disable the last active administrator")

            new_email = _validate_optional_email(body.email) if body.email is not None else None
            email_changed = False
            if new_email is not None:
                if new_email:
                    dup = conn.execute(
                        "SELECT 1 FROM users WHERE LOWER(email) = LOWER(%s) AND email <> '' AND id <> %s",
                        (new_email, user_id),
                    ).fetchone()
                    if dup:
                        raise HTTPException(status_code=409, detail="Email address is already registered")
                if new_email.lower() != (existing[2] or "").strip().lower():
                    email_changed = True

            if body.permissions is not None:
                perms_param = Jsonb(_validate_permissions(body.permissions))
            elif body.role is not None and body.role != existing[1]:
                perms_param = Jsonb([])
            else:
                perms_param = None
            row = conn.execute(
                "UPDATE users SET "
                "is_active = COALESCE(%s, is_active), "
                "role = COALESCE(%s, role), "
                "email = COALESCE(%s, email), "
                "email_verified = CASE WHEN %s THEN FALSE ELSE email_verified END, "
                "title = COALESCE(%s, title), "
                "permissions = COALESCE(%s, permissions), "
                "first_name = COALESCE(%s, first_name), "
                "last_name = COALESCE(%s, last_name) "
                "WHERE id = %s "
                "RETURNING id, username, role, is_active, created_at, last_login_at, permissions, email, title, "
                "COALESCE(email_verified, FALSE), COALESCE(first_name, ''), COALESCE(last_name, '')",
                (
                    body.is_active,
                    body.role,
                    new_email,
                    email_changed,
                    body.title.strip() if body.title is not None else None,
                    perms_param,
                    body.first_name.strip() if body.first_name is not None else None,
                    body.last_name.strip() if body.last_name is not None else None,
                    user_id,
                ),
            ).fetchone()
            if email_changed or body.is_active is False:
                conn.execute("DELETE FROM email_verification_tokens WHERE user_id = %s AND used_at IS NULL", (user_id,))
            if body.is_active is False:
                conn.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))
                conn.execute("DELETE FROM password_reset_tokens WHERE user_id = %s AND used_at IS NULL", (user_id,))
    except UniqueViolation as exc:
        constraint = getattr(getattr(exc, "diag", None), "constraint_name", "") or ""
        if "email" in constraint.lower() or "email" in str(exc).lower():
            raise HTTPException(status_code=409, detail="Email address is already registered") from exc
        raise HTTPException(status_code=409, detail="Username already exists") from exc
    updated = _row_to_user(row)
    record_audit(admin["username"], "user.updated", "users", user_id, f"Updated user '{updated['username']}' (role={updated['role']}, active={updated['is_active']})")
    return updated


def _require_admin_reauth(request: Request) -> None:
    from datetime import datetime, timezone
    from .auth import REAUTH_TTL_SECONDS, SESSION_COOKIE, SESSION_TTL, _token_hash, _verify_platform_token

    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    if token.startswith("ps."):
        if not _verify_platform_token(token):
            raise HTTPException(status_code=401, detail="Not authenticated")
        try:
            exp = int(token.split(".")[2])
            issued_at = exp - int(SESSION_TTL.total_seconds())
            if int(datetime.now(timezone.utc).timestamp()) - issued_at > REAUTH_TTL_SECONDS:
                raise HTTPException(
                    status_code=403,
                    detail="Recent password confirmation required. Please re-authenticate and retry.",
                )
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(status_code=403, detail="Recent password confirmation required.")
        return
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT reauthenticated_at FROM sessions WHERE token_hash = %s AND expires_at > now()",
            (_token_hash(token),),
        ).fetchone()
    if not row or not row[0]:
        raise HTTPException(
            status_code=403,
            detail="Recent password confirmation required. Please re-authenticate and retry.",
        )
    if (datetime.now(timezone.utc) - row[0]).total_seconds() > REAUTH_TTL_SECONDS:
        raise HTTPException(
            status_code=403,
            detail="Recent password confirmation required. Please re-authenticate and retry.",
        )


@router.post("/{user_id}/reset-password")
def reset_password(user_id: int, request: Request, admin: dict = Depends(require_admin)):
    require_not_demo_mode("Resetting user passwords")
    if user_id == admin["id"]:
        raise HTTPException(status_code=400, detail="Cannot reset your own password; use change-password instead")
    _require_admin_reauth(request)
    password = generate_password()
    with pool.connection() as conn, conn.transaction():
        target = conn.execute(
            "SELECT id, username, role FROM users WHERE id = %s FOR UPDATE",
            (user_id,),
        ).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="User not found")
        if target[2] == "admin":
            raise HTTPException(status_code=403, detail="Cannot reset an administrator account's password")
        conn.execute(
            "UPDATE users SET password_hash = %s, is_default_password = FALSE WHERE id = %s",
            (hash_password(password), user_id),
        )
        conn.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))
        conn.execute("DELETE FROM password_reset_tokens WHERE user_id = %s AND used_at IS NULL", (user_id,))
    record_audit(admin["username"], "user.password_reset", "users", target[0], f"Reset password for '{target[1]}'")
    return {"id": target[0], "username": target[1], "generated_password": password}


@router.post("/{user_id}/send-verification-email")
def admin_send_verification_email(
    user_id: int,
    request: Request,
    admin: dict = Depends(require_admin_recent_reauth),
):
    require_not_demo_mode("Sending email verification links")
    from .integrations import get_app_base_url, send_direct_email
    from .rate_limit import rate_limiter
    from .tenancy import get_current_tenant_slug

    base_url = get_app_base_url(request, require_configured=True)
    if not base_url:
        raise HTTPException(status_code=400, detail="APP_BASE_URL must be configured before sending verification emails")

    with pool.connection() as conn, conn.transaction():
        target = conn.execute(
            "SELECT id, username, email, is_active, COALESCE(email_verified, FALSE) FROM users WHERE id = %s FOR UPDATE",
            (user_id,),
        ).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="User not found")
        if not target[3]:
            raise HTTPException(status_code=400, detail="Cannot verify email for a disabled user")
        target_email = (target[2] or "").strip()
        if not target_email:
            raise HTTPException(status_code=400, detail="User has no email address configured")
        if bool(target[4]):
            return {"ok": True, "already_verified": True, "message": "Email address is already verified."}
        tenant_slug = (get_current_tenant_slug() or "default").lower().strip()
        allowed_acct, _, retry_after = rate_limiter.check("email_verify_account", f"{tenant_slug}:{target[0]}", 3, 3600)
        if not allowed_acct:
            raise HTTPException(
                status_code=429,
                detail="Too many verification emails sent for this user. Please try again later.",
                headers={"Retry-After": str(retry_after)},
            )
        email_msg = issue_email_verification_token(conn, target[0], target[1], target_email, base_url)
        record_audit(
            admin["username"],
            "user.email_verification_sent",
            "users",
            str(target[0]),
            f"Sent email verification link to '{target[1]}' ({target_email})",
            conn=conn,
        )
    send_direct_email(*email_msg)
    return {"ok": True, "already_verified": False, "message": f"Verification link sent to {target_email}."}


@router.delete("/{user_id}")
def delete_user(user_id: int, admin: dict = Depends(require_admin_recent_reauth)):
    require_not_demo_mode("Deleting user accounts")
    if user_id == admin["id"]:
        raise HTTPException(status_code=400, detail="Cannot remove your own account")
    with pool.connection() as conn, conn.transaction():
        target = conn.execute(
            "SELECT id, username, role FROM users WHERE id = %s FOR UPDATE", (user_id,)
        ).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="User not found")
        if target[2] == "admin":
            raise HTTPException(status_code=400, detail="Cannot delete an administrator account")
        conn.execute("DELETE FROM users WHERE id = %s", (user_id,))
    record_audit(admin["username"], "user.deleted", "users", user_id, f"Deleted user '{target[1]}'")
    return {"deleted": True, "id": user_id}
