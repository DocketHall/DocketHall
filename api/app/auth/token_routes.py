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

"""Self-service Personal Access Token routes (gated by ENABLE_EXPERIMENTAL_FEATURES)."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .. import audit
from ..saving.ask_first import ask_first
from ..values.bounded_types import RequiredText
from ..db import pool
from ..text.words import counted
from .config import require_not_demo_mode
from .sessions import require_session_admin, require_session_authenticated, verify_recent_reauth_for_user
from .tokens import (
    DEFAULT_EXPIRY_DAYS,
    MAX_ACTIVE_TOKENS_PER_USER,
    MAX_EXPIRY_DAYS,
    AccessMode,
    admin_revoke_token,
    available_scopes_for,
    count_active_tokens,
    create_token,
    find_active_token_for_user,
    find_token_with_user,
    list_all_tokens,
    list_tokens,
    revoke_all_tokens,
    revoke_token,
    tokens_enabled,
    user_may_use_tokens,
    validate_token_scopes,
)
from ..answers import OkOut
from .answers import NewAccessTokenOut, TokensRevokedOut, AdminTokensOut, MyTokensOut

router = APIRouter(prefix="/api/my-account/tokens", tags=["personal-access-tokens"])
admin_router = APIRouter(prefix="/api/admin/tokens", tags=["personal-access-tokens"])


def _require_tokens_enabled() -> None:
    if not tokens_enabled():
        raise HTTPException(status_code=404, detail="Personal access tokens are disabled on this server.")


def _own_local_account(user: dict) -> int:
    if user.get("is_platform_support"):
        raise HTTPException(status_code=400, detail="Platform support sessions cannot manage personal access tokens.")
    return user["id"]


class TokenCreateIn(BaseModel):
    name: RequiredText = Field(..., max_length=80)
    scopes: list[Annotated[str, Field(max_length=64)]] = Field(..., min_length=1, max_length=50)
    access_mode: AccessMode = "read"
    expires_in_days: int = Field(DEFAULT_EXPIRY_DAYS, ge=1, le=MAX_EXPIRY_DAYS)


def _require_token_permission(user: dict) -> None:
    if not user_may_use_tokens(user):
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to create or use personal access tokens.",
        )


@router.get("", response_model=MyTokensOut, response_model_exclude_unset=True)
def get_my_tokens(user: dict = Depends(require_session_authenticated)):
    _require_token_permission(user)
    _require_tokens_enabled()
    user_id = _own_local_account(user)
    with pool.reading() as conn:
        tokens = list_tokens(conn, user_id)
    return {
        "tokens": tokens,
        "available_scopes": available_scopes_for(user),
        "max_tokens": MAX_ACTIVE_TOKENS_PER_USER,
        "default_expiry_days": DEFAULT_EXPIRY_DAYS,
        "max_expiry_days": MAX_EXPIRY_DAYS,
    }


@router.post("", status_code=201, response_model=NewAccessTokenOut, response_model_exclude_unset=True)
def create_my_token(body: TokenCreateIn, request: Request, user: dict = Depends(require_session_authenticated)):
    require_not_demo_mode("Creating personal access tokens")
    _require_token_permission(user)
    verify_recent_reauth_for_user(request, user)
    _require_tokens_enabled()
    _own_local_account(user)
    scopes = validate_token_scopes(user, body.scopes)
    with pool.connection() as conn, conn.transaction():
        token_info, raw_token = create_token(
            conn,
            user,
            name=body.name,
            scopes=scopes,
            access_mode=body.access_mode,
            expires_in_days=body.expires_in_days,
        )
        audit.record_audit(
            user["username"],
            "token.created",
            "personal_access_tokens",
            str(token_info["id"]),
            f"Created token '{body.name}' ({body.access_mode}, {', '.join(scopes)})",
            conn=conn,
        )
    return {
        "token": token_info,
        "secret": raw_token,
    }


@router.delete("/{token_id}", response_model=OkOut, response_model_exclude_unset=True)
def revoke_my_token(token_id: int, user: dict = Depends(require_session_authenticated)):
    require_not_demo_mode("Revoking personal access tokens")
    _require_tokens_enabled()
    user_id = _own_local_account(user)
    with pool.connection() as conn, conn.transaction():
        existing = find_active_token_for_user(conn, user_id, token_id)
        if not existing:
            raise HTTPException(status_code=404, detail="Token not found")
        if existing["revoked_at"] is None:
            ask_first(
                "revoke_token",
                f"Revoke token {existing['name']}?",
                because=[
                    f"Any app or script using {existing['token_prefix']}… will stop working immediately.",
                    "This cannot be undone.",
                ],
                button="Revoke Token",
                danger=True,
            )
        revoked = revoke_token(conn, user_id, token_id)
        if revoked:
            audit.record_audit(
                user["username"],
                "token.revoked",
                "personal_access_tokens",
                str(token_id),
                f"Revoked token '{revoked['name']}'",
                conn=conn,
            )
    return {"ok": True}


@router.post("/revoke-all", response_model=TokensRevokedOut, response_model_exclude_unset=True)
def revoke_all_my_tokens(user: dict = Depends(require_session_authenticated)):
    require_not_demo_mode("Revoking personal access tokens")
    _require_tokens_enabled()
    user_id = _own_local_account(user)
    with pool.connection() as conn, conn.transaction():
        active_count = count_active_tokens(conn, user_id)
        if active_count == 0:
            return {"ok": True, "revoked": 0}
        ask_first(
            "revoke_all_tokens",
            f"Revoke all {counted(active_count, 'active token')}?",
            because=[
                "Every app or script using your personal access tokens will stop working immediately.",
                "This cannot be undone.",
            ],
            button="Revoke All Tokens",
            danger=True,
        )
        revoked = revoke_all_tokens(conn, user_id)
        if revoked:
            audit.record_audit(
                user["username"],
                "token.revoked_all",
                "personal_access_tokens",
                str(user_id),
                f"Revoked {counted(revoked, 'personal access token')}",
                conn=conn,
            )
    return {"ok": True, "revoked": revoked}


@admin_router.get("", response_model=AdminTokensOut, response_model_exclude_unset=True)
def admin_list_tokens(user: dict = Depends(require_session_admin)):
    _ = user
    _require_tokens_enabled()
    with pool.reading() as conn:
        return {"tokens": list_all_tokens(conn)}


@admin_router.delete("/{token_id}", response_model=OkOut, response_model_exclude_unset=True)
def admin_revoke_user_token(token_id: int, user: dict = Depends(require_session_admin)):
    require_not_demo_mode("Revoking personal access tokens")
    _require_tokens_enabled()
    with pool.connection() as conn, conn.transaction():
        existing = find_token_with_user(conn, token_id)
        if not existing:
            raise HTTPException(status_code=404, detail="Token not found")
        if existing["revoked_at"] is None:
            ask_first(
                "admin_revoke_token",
                f"Revoke {existing['username']}'s token {existing['name']}?",
                because=[
                    f"Any app or script using {existing['token_prefix']}… will stop working immediately.",
                    "This cannot be undone.",
                ],
                button="Revoke Token",
                danger=True,
            )
        revoked = admin_revoke_token(conn, token_id)
        if revoked:
            audit.record_audit(
                user["username"],
                "token.admin_revoked",
                "personal_access_tokens",
                str(token_id),
                f"Revoked {existing['username']}'s token '{revoked['name']}'",
                conn=conn,
            )
    return {"ok": True}
