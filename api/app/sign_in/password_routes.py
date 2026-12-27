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

"""Changing a password, and setting a new one with an emailed link."""
from datetime import timedelta
import logging

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .. import audit, mail, rate_limit, tenancy, user_queries
from ..auth import session_queries
from ..auth.config import require_not_demo_mode, session_token_hash
from ..auth.passwords import hash_password, min_password_length, validate_password_strength
from ..auth.sessions import current_user
from ..db import pool
from ..rows import Conn, Row
from . import account_writes
from .attempts import confirm_password, forget_wrong_confirmations, refuse_confirming_if_locked
from .models import PasswordResetCheckOut, PasswordResetConfirmOut, PasswordResetRequestOut
from .session_cookie import set_session_cookie


router = APIRouter(prefix="/api")
logger = logging.getLogger(__name__)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(..., max_length=1024)
    new_password: str = Field(..., max_length=1024)


class PasswordResetRequestIn(BaseModel):
    identifier: str = Field(..., max_length=254)


class PasswordResetCheckIn(BaseModel):
    token: str = Field(..., max_length=256)


class PasswordResetConfirmIn(BaseModel):
    token: str = Field(..., max_length=256)
    new_password: str = Field(..., max_length=1024)


PASSWORD_RESET_TTL = timedelta(minutes=30)


@router.post("/change-password")
def change_password(body: ChangePasswordIn, request: Request, response: Response):
    """Allow any logged-in user to change only their own password."""
    require_not_demo_mode("Changing passwords")
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    refuse_confirming_if_locked(user, request)
    validate_password_strength(body.new_password, user["username"], role=user.get("role", "applicant"))
    if body.new_password == body.current_password:
        raise HTTPException(
            status_code=400, detail="New password must differ from current password"
        )

    confirmed = confirm_password(
        user, body.current_password, request, wrong=400, detail="Current password is incorrect"
    )
    password_hash = hash_password(body.new_password)
    with pool.connection() as conn, conn.transaction():
        if not account_writes.change_password_hash(conn, user["id"], confirmed, password_hash, body.new_password):
            raise HTTPException(status_code=400, detail="Current password is incorrect")
        # Rotate session token: revoke all existing sessions and issue a fresh cookie.
        user_queries.end_sessions(conn, user["id"])
        user_queries.drop_reset_tokens(conn, user["id"])
        new_token = session_queries.start_session(conn, user["id"])

        audit.record_audit(user["username"], "auth.password_changed", "users", str(user["id"]), "User changed password", conn=conn)
    forget_wrong_confirmations(user, request)

    set_session_cookie(response, new_token)
    return {"ok": True}


def _reset_email(conn: Conn, base_url: str, account: Row) -> tuple[list[str], str, str]:
    """A new one-time link for an account, as the message that carries it."""
    uemail, first_name = account["email"], account["first_name"]
    raw_token = session_queries.new_reset_token(conn, account["id"], uemail, PASSWORD_RESET_TTL)
    reset_url = f"{base_url}/#reset={raw_token}"  # a browser does not send what follows the #
    return (
        [uemail],
        "[DocketHall] Password Reset Request",
        (
            f"Hello{' ' + first_name if first_name else ''},\n\n"
            "A password reset was requested for your account.\n"
            f"Open this link within 30 minutes to set a new password:\n{reset_url}\n\n"
            "If you did not request this, you can safely ignore this email."
        ),
    )


@router.post("/password-reset/request", response_model=PasswordResetRequestOut, response_model_exclude_unset=True)
def request_password_reset(body: PasswordResetRequestIn):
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
            "SELECT id, first_name, email FROM users "
            "WHERE is_active = TRUE AND email <> '' "
            "  AND (lower(username) = lower(%s) OR lower(email) = lower(%s)) "
            "ORDER BY id ASC LIMIT 5",
            (ident, ident),
        ).fetchall()
        if not rows:
            return generic

        base_url = mail.email_base_url()
        if not base_url:
            # The visitor gets the same answer as for an unknown account. Staff see an action item.
            logger.error("A password reset link could not be sent, because APP_BASE_URL is not set")
            return generic
        tenant_slug = (tenancy.get_current_tenant_slug() or "default").lower().strip()
        for account_row in rows:
            uid = account_row["id"]
            allowed_acct, _, _ = rate_limit.rate_limiter.check("password_reset_account", f"{tenant_slug}:{uid}", 3, 3600)
            if not allowed_acct:
                continue
            pending_emails.append(_reset_email(conn, base_url, account_row))
        if pending_emails:
            for to_list, subj, msg_body in pending_emails:
                if not mail.send_direct_email(to_list, subj, msg_body, conn=conn, expires_in=PASSWORD_RESET_TTL):
                    logger.error("A password reset link could not be sent, because outgoing email is not set up")

    return generic


def _lock_reset_link(conn: Conn, token_hash: str, new_password: str) -> Row:
    """The account a password reset link is for. Refuses a link that no longer works and a password it may not have."""
    trow = conn.execute(
        "SELECT t.user_id, u.username, u.role, COALESCE(t.email, '') AS token_email, COALESCE(u.email, '') AS email "
        "FROM password_reset_tokens t "
        "JOIN users u ON u.id = t.user_id "
        "WHERE t.token_hash = %s AND t.used_at IS NULL AND t.expires_at > now() AND u.is_active = TRUE "
        "FOR UPDATE OF t",
        (token_hash,),
    ).fetchone()
    if not trow:
        raise HTTPException(status_code=400, detail="Invalid or expired password reset link")
    tok_email, cur_email = trow["token_email"].strip(), trow["email"].strip()
    if tok_email and tok_email.lower() != cur_email.lower():
        raise HTTPException(
            status_code=400,
            detail="The email address on this account has changed since this link was sent. Request a new one.",
        )
    if new_password.strip().lower() == trow["username"].lower():
        raise HTTPException(status_code=400, detail="New password cannot be the same as your username")
    validate_password_strength(new_password, trow["username"], role=trow["role"] or "applicant")
    return trow


@router.post("/password-reset/check", response_model=PasswordResetCheckOut, response_model_exclude_unset=True)
def check_password_reset_link(body: PasswordResetCheckIn):
    """Say whether an emailed link still works, before anyone types a new password. It does not use up the link."""
    require_not_demo_mode("Password reset")
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT u.role, t.used_at IS NOT NULL AS used, t.expires_at > now() AND u.is_active "
            "AND (t.email = '' OR LOWER(BTRIM(t.email)) = LOWER(BTRIM(u.email))) AS works "
            "FROM password_reset_tokens t JOIN users u ON u.id = t.user_id WHERE t.token_hash = %s",
            (session_token_hash(body.token.strip()),),
        ).fetchone()
    if row and row["used"]:
        return {"problem": "This password reset link has already been used."}
    if not row or not row["works"]:
        return {"problem": "This password reset link has expired or no longer works."}
    return {"problem": "", "min_length": min_password_length(row["role"])}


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
        _lock_reset_link(conn, thash, body.new_password)
    # Slow on purpose, so no database connection or lock is held meanwhile. Then the link is checked again.
    password_hash = hash_password(body.new_password)
    with pool.connection() as conn, conn.transaction():
        trow = _lock_reset_link(conn, thash, body.new_password)
        uid, uname = trow["user_id"], trow["username"]
        if not session_queries.claim_reset_token(conn, thash):
            raise HTTPException(status_code=400, detail="Invalid or expired password reset link")
        verified_via_reset = bool(trow["email"].strip())
        account_writes.reset_password_hash(conn, uid, password_hash, body.new_password, verified_via_reset)
        if verified_via_reset:
            session_queries.drop_verification_tokens(conn, uid)
        user_queries.end_sessions(conn, uid)

    audit.record_audit(uname, "user.password_reset", "users", str(uid), "Completed self-service password reset")
    return {"ok": True, "username": uname}
