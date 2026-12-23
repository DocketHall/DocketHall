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
from typing import Annotated, Literal, get_args

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from psycopg.errors import UniqueViolation
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from .audit import record_audit
from .auth.roles import ROLE_PRESET_PERMISSIONS, effective_permissions
from .auth.sessions import (
    verify_recent_reauth_for_user,
    issue_email_verification_token,
    require_admin,
    require_admin_recent_reauth,
)
from .auth.passwords import hash_password
from .auth.platform_support import is_reserved_platform_username
from .auth.config import require_not_demo_mode
from .blog_utils import checked_email
from .db import pool
from .positions import positions_for
from .registry import all_permissions_catalog, get_all_registered_modules
from .mail import get_app_base_url
from . import mail, rate_limit, tenancy
from .paging import PAGE_SIZE, Limit, Offset, cut_page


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
    explicit = list(row["permissions"]) if row["permissions"] else []
    email = row["email"] if row["email"] else ""
    title = row["title"] if row["title"] else ""
    email_verified = bool(row["email_verified"])
    first_name = row["first_name"] if row["first_name"] else ""
    last_name = row["last_name"] if row["last_name"] else ""
    return {
        "id": row["id"],
        "username": row["username"],
        "role": row["role"],
        "is_active": row["is_active"],
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "last_login_at": row["last_login_at"].isoformat() if row["last_login_at"] else None,
        "permissions": explicit,
        "effective_permissions": effective_permissions(row["role"], explicit),
        "email": email,
        "title": title,
        "email_verified": email_verified,
        "first_name": first_name,
        "last_name": last_name,
        **({"totp_enabled": bool(row["totp_enabled"])} if "totp_enabled" in row.keys() else {}),  # noqa: SIM118  # a Row is a tuple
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
def list_users(response: Response, _: dict = Depends(require_admin), limit: Limit = PAGE_SIZE, offset: Offset = 0):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, username, role, is_active, created_at, last_login_at, permissions, email, title, "
            "COALESCE(email_verified, FALSE) AS email_verified, COALESCE(first_name, '') AS first_name, "
            "COALESCE(last_name, '') AS last_name, COALESCE(totp_enabled, FALSE) AS totp_enabled "
            "FROM users ORDER BY id LIMIT %s OFFSET %s",
            (limit + 1, offset),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
    return [_row_to_user(r) for r in rows]


@router.get("/positions")
def list_positions(_: dict = Depends(require_admin)):
    """Suggested access by job, and what each user type already allows."""
    return {
        "positions": positions_for({p["key"] for p in all_permissions_catalog()}),
        "type_permissions": {role: effective_permissions(role) for role in get_args(UserRole)},
    }


@router.post("", status_code=201)
def create_user(body: CreateUserIn, admin: dict = Depends(require_admin_recent_reauth), request: Request = None):  # noqa: C901
    require_not_demo_mode("Creating user accounts")
    clean_email = checked_email(body.email)
    username = body.username.strip() or clean_email
    if not username:
        raise HTTPException(status_code=400, detail="Username or email address is required")
    if "@" in username:
        username = checked_email(username)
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

    base_url = get_app_base_url(request, require_configured=True) if clean_email else ""
    pending_verify_email: tuple[list[str], str, str] | None = None
    try:
        with pool.connection() as conn, conn.transaction():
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
                "COALESCE(email_verified, FALSE) AS email_verified, COALESCE(first_name, '') AS first_name, COALESCE(last_name, '') AS last_name",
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
                pending_verify_email = issue_email_verification_token(conn, row["id"], username, clean_email, base_url)
            if pending_verify_email:
                mail.send_direct_email(*pending_verify_email, conn=conn)
    except UniqueViolation as exc:
        constraint = getattr(getattr(exc, "diag", None), "constraint_name", "") or ""
        if "email" in constraint.lower() or "email" in str(exc).lower():
            raise HTTPException(status_code=409, detail="Email address is already registered") from exc
        raise HTTPException(status_code=409, detail="Username already exists") from exc

    user = _row_to_user(row)
    user["generated_password"] = password
    record_audit(admin["username"], "user.created", "users", user["id"], f"Created user '{username}' (role={body.role})")
    return user


@router.patch("/{user_id}")
def update_user(user_id: int, body: UpdateUserIn, admin: dict = Depends(require_admin_recent_reauth)):  # noqa: C901, PLR0912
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
            # Lock every administrator before the target, so two of them disabling each other wait in line.
            active_admins = conn.execute(
                "SELECT id FROM users WHERE role = 'admin' AND is_active = TRUE ORDER BY id FOR UPDATE"
            ).fetchall() if body.is_active is False else []
            existing = conn.execute(
                "SELECT id, role, email FROM users WHERE id = %s FOR UPDATE", (user_id,)
            ).fetchone()
            if not existing:
                raise HTTPException(status_code=404, detail="User not found")
            if existing["role"] == "admin" and body.role is not None:
                raise HTTPException(status_code=400, detail="Cannot change admin role")
            if existing["role"] == "admin" and body.is_active is False and not any(r[0] != user_id for r in active_admins):
                raise HTTPException(status_code=400, detail="Cannot disable the last active administrator")

            new_email = checked_email(body.email) if body.email is not None else None
            email_changed = False
            if new_email is not None:
                if new_email:
                    dup = conn.execute(
                        "SELECT 1 FROM users WHERE LOWER(email) = LOWER(%s) AND email <> '' AND id <> %s",
                        (new_email, user_id),
                    ).fetchone()
                    if dup:
                        raise HTTPException(status_code=409, detail="Email address is already registered")
                if new_email.lower() != (existing["email"] or "").strip().lower():
                    email_changed = True
                    if existing["role"] == "admin" and user_id != admin["id"]:
                        # A new address could be used to reset the password, which reset_password() refuses.
                        raise HTTPException(
                            status_code=403, detail="Only the administrator can change their own email address"
                        )

            if body.permissions is not None:
                perms_param = Jsonb(_validate_permissions(body.permissions))
            elif body.role is not None and body.role != existing["role"]:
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
                "COALESCE(email_verified, FALSE) AS email_verified, COALESCE(first_name, '') AS first_name, COALESCE(last_name, '') AS last_name",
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
                conn.execute("DELETE FROM password_reset_tokens WHERE user_id = %s AND used_at IS NULL", (user_id,))
            if body.is_active is False:
                conn.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))
    except UniqueViolation as exc:
        constraint = getattr(getattr(exc, "diag", None), "constraint_name", "") or ""
        if "email" in constraint.lower() or "email" in str(exc).lower():
            raise HTTPException(status_code=409, detail="Email address is already registered") from exc
        raise HTTPException(status_code=409, detail="Username already exists") from exc
    updated = _row_to_user(row)
    record_audit(admin["username"], "user.updated", "users", user_id, f"Updated user '{updated['username']}' (role={updated['role']}, active={updated['is_active']})")
    return updated


def _require_admin_reauth(request: Request) -> None:
    verify_recent_reauth_for_user(request, {})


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
        if target["role"] == "admin":
            raise HTTPException(status_code=403, detail="Cannot reset an administrator account's password")
        conn.execute(
            "UPDATE users SET password_hash = %s, is_default_password = FALSE WHERE id = %s",
            (hash_password(password), user_id),
        )
        conn.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))
        conn.execute("DELETE FROM password_reset_tokens WHERE user_id = %s AND used_at IS NULL", (user_id,))
    record_audit(admin["username"], "user.password_reset", "users", target["id"], f"Reset password for '{target['username']}'")
    return {"id": target["id"], "username": target["username"], "generated_password": password}


@router.post("/{user_id}/send-verification-email")
def admin_send_verification_email(
    user_id: int,
    request: Request,
    admin: dict = Depends(require_admin_recent_reauth),
):
    require_not_demo_mode("Sending email verification links")

    base_url = get_app_base_url(request, require_configured=True)
    if not base_url:
        raise HTTPException(status_code=400, detail="APP_BASE_URL must be configured before sending verification emails")

    with pool.connection() as conn, conn.transaction():
        target = conn.execute(
            "SELECT id, username, email, is_active, COALESCE(email_verified, FALSE) AS email_verified FROM users WHERE id = %s FOR UPDATE",
            (user_id,),
        ).fetchone()
        if not target:
            raise HTTPException(status_code=404, detail="User not found")
        if not target["is_active"]:
            raise HTTPException(status_code=400, detail="Cannot verify email for a disabled user")
        target_email = (target["email"] or "").strip()
        if not target_email:
            raise HTTPException(status_code=400, detail="User has no email address configured")
        if bool(target["email_verified"]):
            return {"ok": True, "already_verified": True, "message": "Email address is already verified."}
        tenant_slug = (tenancy.get_current_tenant_slug() or "default").lower().strip()
        allowed_acct, _, retry_after = rate_limit.rate_limiter.check("email_verify_account", f"{tenant_slug}:{target['id']}", 3, 3600)
        if not allowed_acct:
            raise HTTPException(
                status_code=429,
                detail="Too many verification emails sent for this user. Please try again later.",
                headers={"Retry-After": str(retry_after)},
            )
        email_msg = issue_email_verification_token(conn, target["id"], target["username"], target_email, base_url)
        record_audit(
            admin["username"],
            "user.email_verification_sent",
            "users",
            str(target["id"]),
            f"Sent email verification link to '{target['username']}' ({target_email})",
            conn=conn,
        )
        mail.send_direct_email(*email_msg, conn=conn)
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
        if target["role"] == "admin":
            raise HTTPException(status_code=400, detail="Cannot delete an administrator account")
        conn.execute("DELETE FROM users WHERE id = %s", (user_id,))
    record_audit(admin["username"], "user.deleted", "users", user_id, f"Deleted user '{target['username']}'")
    return {"deleted": True, "id": user_id}
