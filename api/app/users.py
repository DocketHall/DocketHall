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
import secrets
from datetime import timedelta
from typing import Annotated, Literal, get_args

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from psycopg.errors import UniqueViolation
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from .auth.usernames import require_plain_username
from .bounded_types import Email
from .audit import record_audit
from .auth.roles import ROLE_PRESET_PERMISSIONS, effective_permissions
from .auth.sessions import (
    verify_recent_reauth_for_user,
    issue_email_verification_token,
    require_admin,
    require_admin_recent_reauth,
)
from .auth.passwords import hash_password
from .auth import session_queries
from .auth.session_queries import drop_verification_tokens
from .auth.platform_support import is_reserved_platform_username
from .auth.config import require_not_demo_mode
from .sign_in import account_writes
from .email_addresses import checked_email
from .db import pool
from . import user_queries
from .positions import positions_for
from .registry import all_permissions_catalog, get_all_registered_modules
from .mail import email_base_url
from .storage import remove_storage_objects
from . import mail, rate_limit, residency, tenancy
from .paging import PAGE_SIZE, Limit, Offset, cut_page
from .rows import Conn, Row, require_row, returned_row


def _validate_permissions(perms: list[str]) -> list[str]:
    allowed: set[str] = set()
    for plist in ROLE_PRESET_PERMISSIONS.values():
        allowed.update(p for p in plist if p != "*")
    for mod in get_all_registered_modules():
        allowed.update(p["key"] for p in mod.permissions)
    cleaned = sorted({str(p).strip() for p in perms if str(p).strip()})
    invalid = [p for p in cleaned if p not in allowed]
    if invalid:
        raise HTTPException(status_code=400, detail=f"Not a permission: {', '.join(invalid)}")
    return cleaned

UserRole = Literal["council_member", "admin_staff", "non_admin_staff", "applicant", "read_only"]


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


def _row_to_user(row: Row) -> dict:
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
        **({"totp_enabled": bool(row["totp_enabled"])} if "totp_enabled" in row.keys() else {}),  # noqa: SIM118 - a Row is a tuple, so `in row` searches the values
    }


router = APIRouter(prefix="/api/users", tags=["users"])


class CreateUserIn(BaseModel):
    username: str = Field("", max_length=254)
    role: UserRole
    email: Email = ""
    first_name: str = Field("", max_length=100)
    last_name: str = Field("", max_length=100)
    title: str = Field("", max_length=120)
    permissions: list[Annotated[str, Field(max_length=500)]] = Field(default_factory=list, max_length=100)


class UpdateUserIn(BaseModel):
    is_active: bool | None = None
    role: UserRole | None = None
    email: Email | None = None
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


def _name_conflict(exc: UniqueViolation) -> HTTPException:
    """The answer when the database finds the username or email address taken."""
    constraint = getattr(getattr(exc, "diag", None), "constraint_name", "") or ""
    if "email" in constraint.lower() or "email" in str(exc).lower():
        return HTTPException(status_code=409, detail="Email address is already registered")
    return HTTPException(status_code=409, detail="Username already exists")


def _new_account_names(body: CreateUserIn) -> tuple[str, str]:
    """The username and email address of an account that an administrator adds."""
    clean_email = body.email
    username = body.username.strip() or clean_email
    if not username:
        raise HTTPException(status_code=400, detail="Username or email address is required")
    if "@" in username:
        username = checked_email(username)
        if not clean_email:
            clean_email = username
    else:
        require_plain_username(username)
    if is_reserved_platform_username(username):
        raise HTTPException(status_code=400, detail="Username is reserved")
    return username, clean_email


def _insert_user(conn: Conn, body: CreateUserIn, username: str, email: str, permissions: list[str], password: str) -> Row:
    return returned_row(conn.execute(
        "INSERT INTO users (username, email, first_name, last_name, title, password_hash, role, permissions, email_verified, "
        "is_default_password) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, FALSE, TRUE) "
        "RETURNING id, username, role, is_active, created_at, last_login_at, permissions, email, title, "
        "COALESCE(email_verified, FALSE) AS email_verified, COALESCE(first_name, '') AS first_name, COALESCE(last_name, '') AS last_name",
        (
            username,
            email,
            body.first_name.strip(),
            body.last_name.strip(),
            body.title.strip(),
            hash_password(password),
            body.role,
            Jsonb(permissions),
        ),
    ))


INVITATION_TTL = timedelta(days=3)


def _invitation(conn: Conn, user: Row, base_url: str) -> tuple[list[str], str, str]:
    """The message that lets someone choose a password for the account an administrator made for them.

    Its link is a password reset link that works longer. Using it also confirms their email address.
    """
    token = session_queries.new_reset_token(conn, user["id"], user["email"], INVITATION_TTL)
    first_name = user["first_name"]
    return (
        [user["email"]],
        "[DocketHall] Your new account",
        (
            f"Hello{' ' + first_name if first_name else ''},\n\n"
            f"The city made a DocketHall account for you. Your username is {user['username']}.\n"
            f"Open this link within {INVITATION_TTL.days} days to choose a password:\n{base_url}/#reset={token}\n\n"
            "If the link no longer works, choose “Forgot password?” on the sign-in page.\n"
            "If you did not expect this, you can safely ignore this email."
        ),
    )


@router.post("", status_code=201)
def create_user(body: CreateUserIn, admin: dict = Depends(require_admin_recent_reauth)):
    require_not_demo_mode("Creating user accounts")
    username, clean_email = _new_account_names(body)
    clean_perms = _validate_permissions(body.permissions)
    password = generate_password()

    base_url = email_base_url() if clean_email else ""
    invited = False
    try:
        with pool.connection() as conn, conn.transaction():
            if clean_email:
                dup = conn.execute(
                    "SELECT 1 FROM users WHERE LOWER(email) = LOWER(%s) AND email <> ''",
                    (clean_email,),
                ).fetchone()
                if dup:
                    raise HTTPException(status_code=409, detail="Email address is already registered")
            row = _insert_user(conn, body, username, clean_email, clean_perms, password)
            if base_url:
                invitation = _invitation(conn, row, base_url)
                invited = bool(mail.send_direct_email(*invitation, conn=conn, expires_in=INVITATION_TTL))
    except UniqueViolation as exc:
        raise _name_conflict(exc) from exc

    user = _row_to_user(row)
    user["generated_password"] = password
    user["invited"] = invited
    record_audit(admin["username"], "user.created", "users", user["id"], f"Created user '{username}' (role={body.role})")
    return user


def _require_possible_change(user_id: int, body: UpdateUserIn, admin: dict) -> None:
    sent = (body.is_active, body.role, body.email, body.first_name, body.last_name, body.title, body.permissions)
    if all(value is None for value in sent):
        raise HTTPException(status_code=400, detail="No fields to update")
    if user_id != admin["id"]:
        return
    if body.is_active is False:
        raise HTTPException(status_code=400, detail="Cannot disable your own account")
    if body.role is not None:
        raise HTTPException(status_code=400, detail="Cannot change your own role")


def _lock_account_to_change(conn: Conn, user_id: int, body: UpdateUserIn) -> Row:
    """The account, locked. Refuses a change that an administrator's account may not have."""
    # Lock every administrator before the target, so two of them disabling each other wait in line.
    active_admins = conn.execute(
        "SELECT id FROM users WHERE role = 'admin' AND is_active = TRUE ORDER BY id FOR UPDATE"
    ).fetchall() if body.is_active is False else []
    existing = conn.execute(
        "SELECT id, role, username, email, email_verified FROM users WHERE id = %s FOR UPDATE", (user_id,)
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="User not found")
    if existing["role"] == "admin" and body.role is not None:
        raise HTTPException(status_code=400, detail="Cannot change admin role")
    if existing["role"] == "admin" and body.is_active is False and not any(r[0] != user_id for r in active_admins):
        raise HTTPException(status_code=400, detail="Cannot disable the last active administrator")
    return existing


def _takes_new_address(conn: Conn, existing: Row, user_id: int, admin_id: int, new_email: str) -> bool:
    """Whether the address changes. Refuses one that is taken or that this administrator may not set."""
    if new_email:
        dup = conn.execute(
            "SELECT 1 FROM users WHERE LOWER(email) = LOWER(%s) AND email <> '' AND id <> %s",
            (new_email, user_id),
        ).fetchone()
        if dup:
            raise HTTPException(status_code=409, detail="Email address is already registered")
    if new_email.lower() == (existing["email"] or "").strip().lower():
        return False
    if existing["role"] == "admin" and user_id != admin_id:
        # A new address could be used to reset the password, which reset_password() refuses.
        raise HTTPException(
            status_code=403, detail="Only the administrator can change their own email address"
        )
    return True


def _new_permissions(body: UpdateUserIn, current_role: str) -> Jsonb | None:
    """What to save, or None to keep them. A new role starts without extra permissions."""
    if body.permissions is not None:
        return Jsonb(_validate_permissions(body.permissions))
    if body.role is not None and body.role != current_role:
        return Jsonb([])
    return None


def _account_changes(body: UpdateUserIn, current_role: str, new_email: str | None) -> dict:
    """The columns that were sent."""
    permissions = _new_permissions(body, current_role)
    sent = {
        "is_active": body.is_active,
        "role": body.role,
        "email": new_email,
        "title": body.title.strip() if body.title is not None else None,
        "permissions": permissions,
        "first_name": body.first_name.strip() if body.first_name is not None else None,
        "last_name": body.last_name.strip() if body.last_name is not None else None,
    }
    return {name: value for name, value in sent.items() if value is not None}


@router.patch("/{user_id}")
def update_user(user_id: int, body: UpdateUserIn, admin: dict = Depends(require_admin_recent_reauth)):
    # audit-exempt: change_account calls record_audit()
    return change_account(user_id, body, admin)


def change_account(user_id: int, body: UpdateUserIn, admin: dict) -> dict:
    """Change somebody's account, for the screen and the assistant alike. Whoever calls it checked the password again."""
    require_not_demo_mode("Updating user accounts")
    _require_possible_change(user_id, body, admin)

    try:
        with pool.connection() as conn, conn.transaction():
            existing = _lock_account_to_change(conn, user_id, body)
            new_email = body.email
            email_changed = new_email is not None and _takes_new_address(conn, existing, user_id, admin["id"], new_email)
            changes = _account_changes(body, existing["role"], new_email)
            if email_changed:
                changes["email_verified"] = False
            row = user_queries.update_user(
                conn, user_id, changes,
                "id, username, role, is_active, created_at, last_login_at, permissions, email, title, "
                "COALESCE(email_verified, FALSE) AS email_verified, COALESCE(first_name, '') AS first_name, "
                "COALESCE(last_name, '') AS last_name",
            )
            if email_changed:
                account_writes.tell_email_changed(conn, existing)
            if email_changed or body.is_active is False:
                drop_verification_tokens(conn, user_id)
                user_queries.drop_reset_tokens(conn, user_id)
            if body.is_active is False:
                user_queries.end_sessions(conn, user_id)
    except UniqueViolation as exc:
        raise _name_conflict(exc) from exc
    updated = _row_to_user(require_row(row))  # locked above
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
            "UPDATE users SET password_hash = %s, is_default_password = TRUE WHERE id = %s",
            (hash_password(password), user_id),
        )
        user_queries.end_sessions(conn, user_id)
        user_queries.drop_reset_tokens(conn, user_id)
        account_writes.tell_password_changed(conn, user_id, by_staff=True)
    record_audit(admin["username"], "user.password_reset", "users", target["id"], f"Reset password for '{target['username']}'")
    return {"id": target["id"], "username": target["username"], "generated_password": password}


@router.post("/{user_id}/send-verification-email")
def admin_send_verification_email(
    user_id: int,
    admin: dict = Depends(require_admin_recent_reauth),
):
    require_not_demo_mode("Sending email verification links")

    base_url = email_base_url()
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
        proofs = residency.proof_files_of(conn, user_id)
        conn.execute("DELETE FROM users WHERE id = %s", (user_id,))
    remove_storage_objects(proofs)
    record_audit(admin["username"], "user.deleted", "users", user_id, f"Deleted user '{target['username']}'")
    return {"deleted": True, "id": user_id}
