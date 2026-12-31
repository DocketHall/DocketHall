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

"""Turning two-factor sign-in on and off."""
import base64
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .. import audit
from ..auth import session_queries
from ..auth.config import SESSION_COOKIE, require_not_demo_mode
from ..auth.sessions import require_session_authenticated, require_staff_session
from ..auth.tokens import revoke_all_tokens
from ..auth.two_factor import build_otpauth_uri, qr_svg, verify_totp_step
from ..credentials.crypto import decrypt_secret, encrypt_secret
from ..db import pool
from . import account_writes
from .attempts import (
    WrongCode,
    confirm_password,
    count_wrong_confirmation,
    forget_wrong_confirmations,
    refuse_confirming_if_locked,
    used_code,
)
from .answers import TotpSetupOut, TotpStateOut


router = APIRouter(prefix="/api")


class TotpVerifyIn(BaseModel):
    code: str = Field(..., max_length=16)
    password: str = Field(..., max_length=1024)


@router.post("/auth/totp/setup", response_model=TotpSetupOut, response_model_exclude_unset=True)
def setup_totp(user: dict = Depends(require_staff_session)):
    """Generate a new TOTP secret for a staff account (pending verification)."""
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
        account_writes.save_totp_secret(conn, user["id"], encrypt_secret(secret))
        audit.record_audit(user["username"], "auth.totp_setup", "users", str(user["id"]), "Initiated TOTP 2FA setup", conn=conn)
    uri = build_otpauth_uri(secret, user["username"])
    return {"secret": secret, "otpauth_uri": uri, "qr_svg": qr_svg(uri)}


@router.post("/auth/totp/enable", response_model=TotpStateOut, response_model_exclude_unset=True)
def enable_totp(body: TotpVerifyIn, request: Request, user: dict = Depends(require_staff_session)):
    """Verify password + initial TOTP code and enable 2FA on the signed-in staff account."""
    require_not_demo_mode("Enabling TOTP 2FA")
    if user.get("is_platform_support"):
        raise HTTPException(status_code=400, detail="Ephemeral platform support accounts do not store TOTP secrets")

    refuse_confirming_if_locked(user, request)
    confirmed = confirm_password(user, body.password, request)
    try:
        with pool.connection() as conn, conn.transaction():
            row = conn.execute(
                "SELECT totp_secret FROM users WHERE id = %s AND password_hash = %s FOR UPDATE",
                (user["id"], confirmed),
            ).fetchone()
            if not row:
                raise HTTPException(status_code=401, detail="Invalid password")
            if not row["totp_secret"]:
                raise HTTPException(status_code=400, detail="Run TOTP setup before enabling 2FA")
            matched_step = verify_totp_step(decrypt_secret(row["totp_secret"]), body.code)
            if matched_step is None:
                raise WrongCode(status_code=400, detail="Invalid TOTP verification code")
            account_writes.turn_on_totp(conn, user["id"], matched_step)
            cur_tok = request.cookies.get(SESSION_COOKIE) or ""
            if cur_tok:
                session_queries.end_other_sessions(conn, user["id"], cur_tok)
            revoke_all_tokens(conn, user["id"])
            audit.record_audit(user["username"], "auth.totp_enabled", "users", str(user["id"]), "Enabled TOTP 2FA", conn=conn)
    except WrongCode:
        count_wrong_confirmation(user, request)
        raise
    forget_wrong_confirmations(user, request)
    return {"totp_enabled": True}


@router.post("/auth/totp/disable", response_model=TotpStateOut, response_model_exclude_unset=True)
def disable_totp(body: TotpVerifyIn, request: Request, user: dict = Depends(require_session_authenticated)):
    """Verify password + TOTP code and disable 2FA on the signed-in account, also one that is no longer staff."""
    require_not_demo_mode("Disabling TOTP 2FA")
    if user.get("is_platform_support"):
        raise HTTPException(status_code=400, detail="Ephemeral platform support accounts do not store TOTP secrets")

    refuse_confirming_if_locked(user, request)
    confirmed = confirm_password(user, body.password, request)
    try:
        with pool.connection() as conn, conn.transaction():
            row = conn.execute(
                "SELECT totp_enabled, totp_secret, COALESCE(totp_last_step, 0) AS totp_last_step FROM users "
                "WHERE id = %s AND password_hash = %s FOR UPDATE",
                (user["id"], confirmed),
            ).fetchone()
            if not row:
                raise HTTPException(status_code=401, detail="Invalid password")
            used_code(row, body.code, wrong=400)
            account_writes.turn_off_totp(conn, user["id"])
            audit.record_audit(user["username"], "auth.totp_disabled", "users", str(user["id"]), "Disabled TOTP 2FA", conn=conn)
    except WrongCode:
        count_wrong_confirmation(user, request)
        raise
    forget_wrong_confirmations(user, request)
    return {"totp_enabled": False}
