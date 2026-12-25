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

"""Making an account and verifying its email address."""
import re

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field, field_validator

from .. import audit, mail, rate_limit, tenancy
from ..auth import session_queries
from ..auth.config import require_not_demo_mode, session_token_hash
from ..auth.passwords import hash_password, validate_password_strength
from ..auth.platform_support import platform_support_creds
from ..auth.sessions import issue_email_verification_token, require_authenticated
from ..db import pool
from ..email_addresses import validate_optional_email
from ..registry import get_all_registered_modules
from ..rows import Conn
from . import account_writes
from .models import SignedInOut
from .session_cookie import set_session_cookie


router = APIRouter(prefix="/api")


class RegisterIn(BaseModel):
    email: str = Field(default="", max_length=254)
    username: str = Field(default="", max_length=254)
    password: str = Field(..., max_length=1024)
    first_name: str = Field(..., max_length=100)
    # Some people have one name.
    last_name: str = Field(default="", max_length=100)

    @field_validator("first_name")
    @classmethod
    def _has_a_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Enter your name")
        return value.strip()


class EmailVerificationConfirmIn(BaseModel):
    token: str = Field(..., min_length=16, max_length=256)


def _checked_address(value: str) -> str:
    try:
        return validate_optional_email(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid email address format") from exc


def _require_plain_username(username: str) -> None:
    if not re.match(r"^[a-zA-Z0-9._-]{2,64}$", username):
        raise HTTPException(
            status_code=400,
            detail="Username must be 2-64 characters (letters, digits, ., _, -).",
        )


def _new_account_names(raw_email: str, raw_username: str) -> tuple[str, str]:
    """The username and the email address of a new account, from what was typed."""
    if raw_email:
        clean_email = _checked_address(raw_email)
        if not raw_username:
            return clean_email, clean_email
        if raw_username.lower() != clean_email.lower():
            _require_plain_username(raw_username)
        return raw_username, clean_email
    if not raw_username:
        raise HTTPException(status_code=400, detail="Email address is required")
    if "@" in raw_username:
        clean_email = _checked_address(raw_username)
        return clean_email, clean_email
    _require_plain_username(raw_username)
    return raw_username, ""


def _reject_taken(request: Request | None, detail: str) -> None:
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


def _refuse_taken_names(conn: Conn, request: Request | None, username: str, clean_email: str) -> None:
        dup_user = conn.execute(
            "SELECT 1 FROM users WHERE LOWER(username) = LOWER(%s) LIMIT 1",
            (username,),
        ).fetchone()
        if dup_user:
            _reject_taken(request, "Username is already taken")
        if clean_email:
            dup = conn.execute(
                "SELECT 1 FROM users WHERE LOWER(email) = LOWER(%s) AND email <> ''",
                (clean_email,),
            ).fetchone()
            if dup:
                _reject_taken(request, "Email address is already registered")


def _create_applicant_account(
    request: Request | None, body: RegisterIn, username: str, clean_email: str, password_hash: str, base_url: str
) -> str:
    """Save the account and sign it in. Returns the session token."""
    pending_verify_email: tuple[list[str], str, str] | None = None
    try:
        with pool.connection() as conn, conn.transaction():
            _refuse_taken_names(conn, request, username, clean_email)
            user_id = account_writes.create_applicant(
                conn, username, clean_email, body.first_name, body.last_name.strip(), password_hash
            )
            token = session_queries.start_session(conn, user_id)
            if clean_email and base_url:
                pending_verify_email = issue_email_verification_token(conn, user_id, username, clean_email, base_url)

            audit.record_audit(username, "auth.register", "user", str(user_id), "Self-registered applicant account", conn=conn)
            if pending_verify_email:
                mail.send_direct_email(*pending_verify_email, conn=conn)
    except UniqueViolation as exc:
        constraint = getattr(getattr(exc, "diag", None), "constraint_name", "") or ""
        if "email" in constraint.lower() or "email" in str(exc).lower():
            raise HTTPException(status_code=409, detail="Email address is already registered") from exc
        raise HTTPException(status_code=409, detail="Username is already taken") from exc
    return token


# FastAPI injects only a plain `Request` annotation, so the None default is ignored by mypy.
# FastAPI injects only a plain `Request` annotation, so the None default is ignored by mypy.
@router.post("/register", status_code=201, response_model=SignedInOut, response_model_exclude_unset=True)
def register(body: RegisterIn, response: Response, request: Request = None):  # type: ignore[assignment]  # FastAPI needs a plain Request annotation
    """Self-service registration for citizen/contractor permit applicants."""
    """Self-service registration for citizen/contractor permit applicants."""
    require_not_demo_mode("Self-service registration")

    username, clean_email = _new_account_names((body.email or "").strip(), (body.username or "").strip())
    validate_password_strength(body.password, username, role="applicant")
    support_user, _ = platform_support_creds()
    if support_user and username.lower() == support_user.lower():
        raise HTTPException(status_code=409, detail="Username is reserved")

    base_url = mail.get_app_base_url(request, require_configured=True) if clean_email else ""
    # Slow on purpose, so it is done before a database connection is taken.
    password_hash = hash_password(body.password)
    token = _create_applicant_account(request, body, username, clean_email, password_hash, base_url)

    set_session_cookie(response, token)
    return {"username": username, "role": "applicant"}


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
        if not session_queries.claim_verification_token(conn, thash):
            raise HTTPException(status_code=400, detail="Invalid or expired email verification link")
        account_writes.mark_email_verified(conn, uid, tok_email)
        session_queries.drop_verification_tokens(conn, uid)

        for module in get_all_registered_modules():
            if module.account.email_verified:
                module.account.email_verified(conn, uid)

        audit.record_audit(uname, "user.email_verified", "users", str(uid), f"Verified email address ({cur_email})", conn=conn)
    return {"ok": True, "username": uname, "email": cur_email, "email_verified": True}
