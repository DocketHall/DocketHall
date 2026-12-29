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

"""Personal access tokens: creation, hashing, scoping and Bearer authentication."""
from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
import secrets
from typing import Literal

from fastapi import HTTPException, Request
from psycopg.types.json import Jsonb

from ..audit import mark_request_auth_note
from ..db import pool
from ..env import settings as env_settings
from ..rows import Conn, Row, returned_row
from .config import _must_change_password, session_token_hash
from .roles import ROLE_PRESET_PERMISSIONS, effective_permissions, has_permission

TOKEN_PREFIX = "dh_pat_"  # noqa: S105 - token format prefix, not a secret
TOKEN_USE_PERMISSION = "tokens.use"  # noqa: S105 - permission key, not a secret
MCP_USE_PERMISSION = "mcp.use"  # noqa: S105 - permission key, not a secret
TOKEN_DISPLAY_PREFIX_LEN = 14
MAX_ACTIVE_TOKENS_PER_USER = 10
DEFAULT_EXPIRY_DAYS = 90
MAX_EXPIRY_DAYS = 365
READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
AccessMode = Literal["read", "read_write"]


def tokens_enabled() -> bool:
    """Personal access tokens are gated behind ENABLE_EXPERIMENTAL_FEATURES."""
    return env_settings.enable_experimental_features


def user_may_use_tokens(user: dict) -> bool:
    """Whether this user holds the permission required to create and use personal access tokens."""
    return has_permission(user, TOKEN_USE_PERMISSION)


def user_may_use_mcp(user: dict) -> bool:
    """Whether this user holds the permission required to use the MCP server."""
    return has_permission(user, MCP_USE_PERMISSION)


def extract_bearer_token(request: Request) -> str | None:
    """Return the raw PAT if Authorization carries ``Bearer dh_pat_...``, else None."""
    header = (request.headers.get("authorization") or "").strip()
    if not header:
        return None
    scheme, sep, value = header.partition(" ")
    if not sep or scheme.lower() != "bearer":
        return None
    token = value.strip()
    if not token.startswith(TOKEN_PREFIX):
        return None
    return token


def generate_token() -> tuple[str, str, str]:
    """Return ``(raw_token, display_prefix, sha256_hash)``. The raw token is shown once."""
    raw = f"{TOKEN_PREFIX}{secrets.token_urlsafe(32)}"
    return raw, raw[:TOKEN_DISPLAY_PREFIX_LEN], session_token_hash(raw)


_permissions_catalog_provider: Callable[[], list[dict]] | None = None
_client_ip_provider: Callable[[Request], str] | None = None


def set_permissions_catalog_provider(provider: Callable[[], list[dict]]) -> None:
    """Inject the registry's permission catalog without making auth import registry."""
    global _permissions_catalog_provider
    _permissions_catalog_provider = provider


def set_client_ip_provider(provider: Callable[[Request], str]) -> None:
    """Inject rate_limit.get_client_ip without making auth import rate_limit."""
    global _client_ip_provider
    _client_ip_provider = provider


def _all_known_permission_labels() -> dict[str, str]:
    labels: dict[str, str] = {}
    catalog = _permissions_catalog_provider() if _permissions_catalog_provider is not None else []
    for entry in catalog:
        key = str(entry.get("key") or "").strip()
        if key and key != "*":
            labels[key] = str(entry.get("label") or key)
    for plist in ROLE_PRESET_PERMISSIONS.values():
        for key in plist:
            if key != "*" and key not in labels:
                labels[key] = key
    return labels


def available_scopes_for(user: dict) -> list[dict[str, str]]:
    """Concrete permissions the user currently holds and may grant to a token."""
    user_perms = set(user.get("permissions") or [])
    labels = _all_known_permission_labels()
    labels.pop(TOKEN_USE_PERMISSION, None)
    labels.pop(MCP_USE_PERMISSION, None)
    keys = sorted(labels) if "*" in user_perms else sorted(p for p in user_perms if p != "*" and p in labels)
    return [{"key": key, "label": labels[key]} for key in keys]


def validate_token_scopes(user: dict, requested_scopes: list[str]) -> list[str]:
    """Require at least one valid, concrete permission the user currently holds."""
    cleaned = sorted({str(s).strip() for s in requested_scopes if str(s).strip()})
    if not cleaned:
        raise HTTPException(status_code=400, detail="Choose at least one permission scope for this token.")
    if "*" in cleaned:
        raise HTTPException(status_code=400, detail="Wildcard (*) scope is not allowed on personal access tokens.")
    allowed = {entry["key"] for entry in available_scopes_for(user)}
    invalid = [s for s in cleaned if s not in allowed]
    if invalid:
        label = "scope" if len(invalid) == 1 else "scopes"
        raise HTTPException(
            status_code=400,
            detail=f"You do not hold the requested permission {label}: {', '.join(invalid)}",
        )
    return cleaned


def intersect_permissions(user_effective: list[str], token_scopes: list[str]) -> list[str]:
    """Effective permissions for a PAT request: never more than the user currently holds."""
    granted = {str(s).strip() for s in token_scopes if str(s).strip() and str(s).strip() != "*"}
    if "*" in user_effective:
        return sorted(granted)
    return sorted(granted.intersection(user_effective))


def token_status(row: Row, now: datetime | None = None) -> str:
    if row["revoked_at"] is not None:
        return "revoked"
    ref = now or datetime.now(UTC)
    if row["expires_at"] <= ref:
        return "expired"
    return "active"


def _serialize_token(row: Row, now: datetime | None = None) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "token_prefix": row["token_prefix"],
        "scopes": list(row["scopes"]) if row["scopes"] else [],
        "access_mode": row["access_mode"],
        "status": token_status(row, now),
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "expires_at": row["expires_at"].isoformat() if row["expires_at"] else None,
        "last_used_at": row["last_used_at"].isoformat() if row["last_used_at"] else None,
        "last_used_ip": row["last_used_ip"] or "",
        "revoked_at": row["revoked_at"].isoformat() if row["revoked_at"] else None,
    }


def list_tokens(conn: Conn, user_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT id, name, token_prefix, scopes, access_mode, created_at, expires_at, "
        "last_used_at, last_used_ip, revoked_at "
        "FROM personal_access_tokens WHERE user_id = %s ORDER BY created_at DESC, id DESC",
        (user_id,),
    ).fetchall()
    now = datetime.now(UTC)
    return [_serialize_token(row, now) for row in rows]


def list_all_tokens(conn: Conn) -> list[dict]:
    """List every personal access token across all accounts for admin review."""
    rows = conn.execute(
        "SELECT t.id, t.user_id, t.name, t.token_prefix, t.scopes, t.access_mode, "
        "t.created_at, t.expires_at, t.last_used_at, t.last_used_ip, t.revoked_at, "
        "u.username, u.email AS user_email, u.role AS user_role, u.is_active AS user_active "
        "FROM personal_access_tokens t JOIN users u ON u.id = t.user_id "
        "ORDER BY (t.revoked_at IS NULL AND t.expires_at > now()) DESC, t.created_at DESC, t.id DESC"
    ).fetchall()
    now = datetime.now(UTC)
    return [
        {
            **_serialize_token(row, now),
            "user_id": row["user_id"],
            "username": row["username"],
            "user_email": row["user_email"] or "",
            "user_role": row["user_role"],
            "user_active": bool(row["user_active"]),
        }
        for row in rows
    ]


def find_token_with_user(conn: Conn, token_id: int) -> Row | None:
    return conn.execute(
        "SELECT t.id, t.user_id, t.name, t.token_prefix, t.revoked_at, t.expires_at, u.username "
        "FROM personal_access_tokens t JOIN users u ON u.id = t.user_id "
        "WHERE t.id = %s",
        (token_id,),
    ).fetchone()


def admin_revoke_token(conn: Conn, token_id: int) -> Row | None:
    return conn.execute(
        "UPDATE personal_access_tokens SET revoked_at = now() "
        "WHERE id = %s AND revoked_at IS NULL "
        "RETURNING id, user_id, name, token_prefix",
        (token_id,),
    ).fetchone()


def count_active_tokens(conn: Conn, user_id: int) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM personal_access_tokens "
        "WHERE user_id = %s AND revoked_at IS NULL AND expires_at > now()",
        (user_id,),
    ).fetchone()
    return int(row[0]) if row else 0


def find_active_token_for_user(conn: Conn, user_id: int, token_id: int) -> Row | None:
    return conn.execute(
        "SELECT id, name, token_prefix, revoked_at, expires_at "
        "FROM personal_access_tokens WHERE id = %s AND user_id = %s",
        (token_id, user_id),
    ).fetchone()


def create_token(
    conn: Conn,
    user: dict,
    *,
    name: str,
    scopes: list[str],
    access_mode: AccessMode,
    expires_in_days: int,
) -> tuple[dict, str]:
    """Insert a new PAT and return ``(serialized_token, raw_token)``."""
    user_id = user["id"]
    if count_active_tokens(conn, user_id) >= MAX_ACTIVE_TOKENS_PER_USER:
        raise HTTPException(
            status_code=409,
            detail=f"You can have up to {MAX_ACTIVE_TOKENS_PER_USER} active personal access tokens. Revoke one to create another.",
        )
    raw_token, display_prefix, token_hash = generate_token()
    expires_at = datetime.now(UTC) + timedelta(days=expires_in_days)
    row = returned_row(conn.execute(
        "INSERT INTO personal_access_tokens "
        "(user_id, name, token_prefix, token_hash, scopes, access_mode, expires_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s) "
        "RETURNING id, name, token_prefix, scopes, access_mode, created_at, expires_at, "
        "last_used_at, last_used_ip, revoked_at",
        (user_id, name, display_prefix, token_hash, Jsonb(scopes), access_mode, expires_at),
    ))
    return _serialize_token(row), raw_token


def revoke_token(conn: Conn, user_id: int, token_id: int) -> Row | None:
    return conn.execute(
        "UPDATE personal_access_tokens SET revoked_at = now() "
        "WHERE id = %s AND user_id = %s AND revoked_at IS NULL "
        "RETURNING id, name, token_prefix",
        (token_id, user_id),
    ).fetchone()


def revoke_all_tokens(conn: Conn, user_id: int) -> int:
    cur = conn.execute(
        "UPDATE personal_access_tokens SET revoked_at = now() "
        "WHERE user_id = %s AND revoked_at IS NULL AND expires_at > now()",
        (user_id,),
    )
    return cur.rowcount or 0


def _touch_last_used(token_id: int, client_ip: str) -> None:
    """Update last_used_at at most once per minute to avoid write contention."""
    with pool.connection() as conn:
        conn.execute(
            "UPDATE personal_access_tokens SET last_used_at = now(), last_used_ip = %s "
            "WHERE id = %s AND (last_used_at IS NULL OR last_used_at < now() - interval '1 minute')",
            (client_ip[:64], token_id),
        )


def authenticate_token(
    request: Request,
    raw_token: str,
    *,
    enforce_http_method: bool = True,
) -> dict | None:
    """Validate a Bearer PAT and return a scoped user dict, or None when invalid/disabled."""
    if not tokens_enabled():
        return None
    with pool.reading() as conn:
        row = conn.execute(
            "SELECT t.id AS token_id, t.name AS token_name, t.token_prefix, t.scopes, "
            "t.access_mode, t.expires_at, t.last_used_at, "
            "u.id, u.username, u.role, u.permissions, u.email, u.is_default_password, u.email_verified, "
            "COALESCE(u.first_name, '') AS first_name, COALESCE(u.last_name, '') AS last_name "
            "FROM personal_access_tokens t JOIN users u ON u.id = t.user_id "
            "WHERE t.token_hash = %s AND t.revoked_at IS NULL AND t.expires_at > now() AND u.is_active",
            (session_token_hash(raw_token),),
        ).fetchone()
    if not row:
        return None
    if _must_change_password(row["username"], bool(row["is_default_password"])):
        raise HTTPException(status_code=403, detail="Choose your own password before using a personal access token.")
    if enforce_http_method and row["access_mode"] == "read" and request.method not in READ_METHODS:
        raise HTTPException(status_code=403, detail="This personal access token is read-only.")
    explicit = list(row["permissions"]) if row["permissions"] else []
    user_effective = effective_permissions(row["role"], explicit)
    if not has_permission({"permissions": user_effective}, TOKEN_USE_PERMISSION):
        return None
    scoped_perms = intersect_permissions(user_effective, list(row["scopes"]) if row["scopes"] else [])
    last_used = row["last_used_at"]
    if last_used is None or last_used < datetime.now(UTC) - timedelta(minutes=1):
        if _client_ip_provider is not None:
            resolved_ip = _client_ip_provider(request)
            client_ip = "" if resolved_ip == "unknown" else resolved_ip
        else:
            client_ip = request.client.host if request.client is not None and request.client.host else ""
        _touch_last_used(row["token_id"], client_ip)
    mark_request_auth_note(f"PAT {row['token_prefix']}…")
    exp_at = row["expires_at"]
    return {
        "id": row["id"],
        "username": row["username"],
        "role": row["role"],
        "email": row["email"] or "",
        "first_name": row["first_name"] or "",
        "last_name": row["last_name"] or "",
        "is_default_password": bool(row["is_default_password"]),
        "must_change_password": False,
        "email_verified": bool(row["email_verified"]),
        "is_platform_support": False,
        "auth_method": "pat",
        "token_id": row["token_id"],
        "token_name": row["token_name"],
        "token_prefix": row["token_prefix"],
        "token_access_mode": row["access_mode"],
        "token_scopes": list(row["scopes"]) if row["scopes"] else [],
        "mcp_allowed": user_may_use_mcp({"permissions": user_effective}),
        "permissions": scoped_perms,
        "session_expires_at": exp_at.isoformat() if hasattr(exp_at, "isoformat") else None,
    }
