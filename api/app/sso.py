# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Optional Microsoft 365 / Entra ID OpenID Connect (OIDC) SSO."""

import base64
import hashlib
import json
import logging
import re
import secrets
import threading
import time
from typing import Literal, NamedTuple
from urllib.parse import quote, urlencode, urlsplit
import urllib.request

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from . import http_client
from .audit import record_audit
from .auth.platform_support import is_reserved_platform_username
from .auth.config import COOKIE_SECURE, SESSION_COOKIE, SESSION_TTL, require_not_demo_mode
from .auth.sessions import REAUTH_TTL_SECONDS, require_admin, require_admin_recent_reauth, require_authenticated
from .auth.passwords import hash_password
from .auth.session_queries import drop_verification_tokens, save_oidc_state, start_session, take_oidc_state
from .integration_queries import delete_provider, save_provider
from .user_queries import drop_reset_tokens, end_sessions
from .crypto import decrypt_secret, encrypt_secret
from .db import pool
from .mail import get_app_base_url
from .sso_models import SsoProvidersOut
from .rows import Conn, Row, returned_row
from psycopg.errors import UniqueViolation
from psycopg.types.json import Jsonb

logger = logging.getLogger(__name__)
router = APIRouter(tags=["sso"])

_UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_TENANT_DOMAIN_RE = re.compile(r"^[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)+$")
_CONSUMERS_TENANT_ID = "9188040d-6c67-4c5b-b112-36a304b66dad"
_MAX_OIDC_RESP_BYTES = 1024 * 1024


def _validate_o365_tenant_id(tid: str) -> str:
    clean = (tid or "").strip()
    if not clean:
        return ""
    low = clean.lower()
    if low in ("common", "organizations", "consumers"):
        return low
    if _UUID_RE.match(clean) or _TENANT_DOMAIN_RE.match(clean):
        return clean
    raise ValueError("Invalid Microsoft 365 Tenant ID format")


def _subject_key(tenant_id: str, oid: str) -> str:
    return f"{tenant_id.strip().lower()}:{oid.strip()}"

_PROVIDER_KEY = "o365_sso"
_STATE_COOKIE = "dockethall_oidc_state"
_STATE_TTL_SEC = 600


def _b64u_decode(data: str) -> bytes:
    rem = len(data) % 4
    if rem:
        data += "=" * (4 - rem)
    return base64.urlsafe_b64decode(data.encode("ascii"))


def _b64u_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _load_o365_config(conn: Conn) -> dict:
    row = conn.execute(
        "SELECT enabled, api_key, project_id, config FROM core_integrations WHERE provider = %s",
        (_PROVIDER_KEY,),
    ).fetchone()
    if not row:
        return {
            "enabled": False,
            "tenant_id": "",
            "client_id": "",
            "client_secret": "",
            "allowed_domains": "",
            "auto_provision": False,
            "default_role": "non_admin_staff",
        }
    cfg = row["config"] if isinstance(row["config"], dict) else {}
    return {
        "enabled": bool(row["enabled"]),
        "client_secret": decrypt_secret(row["api_key"] or ""),
        "tenant_id": row["project_id"] or "",
        "client_id": str(cfg.get("client_id") or ""),
        "allowed_domains": str(cfg.get("allowed_domains") or ""),
        "auto_provision": bool(cfg.get("auto_provision", False)),
        "default_role": str(cfg.get("default_role") or "non_admin_staff"),
    }


def _is_o365_ready(cfg: dict) -> bool:
    return bool(cfg["enabled"] and cfg["tenant_id"].strip() and cfg["client_id"].strip())


class O365ConfigIn(BaseModel):
    enabled: bool = False
    tenant_id: str = Field("", max_length=128)
    client_id: str = Field("", max_length=128)
    client_secret: str = Field("", max_length=512)
    allowed_domains: str = Field("", max_length=1000)
    auto_provision: bool = False
    default_role: Literal["read_only", "non_admin_staff", "admin_staff", "council_member", "applicant"] = "non_admin_staff"


@router.get("/api/integrations/o365")
def get_o365_config(request: Request, _: dict = Depends(require_admin)):
    with pool.connection() as conn:
        cfg = _load_o365_config(conn)
    base = get_app_base_url(request, require_configured=True)
    return {
        "enabled": cfg["enabled"],
        "tenant_id": cfg["tenant_id"],
        "client_id": cfg["client_id"],
        "has_client_secret": bool(cfg["client_secret"]),
        "allowed_domains": cfg["allowed_domains"],
        "auto_provision": cfg["auto_provision"],
        "default_role": cfg["default_role"],
        "redirect_uri": f"{base}/api/auth/o365/callback" if base else "/api/auth/o365/callback",
    }


@router.put("/api/integrations/o365")
def update_o365_config(body: O365ConfigIn, request: Request, admin: dict = Depends(require_admin_recent_reauth)):
    require_not_demo_mode("Modifying Microsoft 365 SSO configuration")
    # A setting that is not sent keeps its saved value.
    with pool.connection() as conn:
        saved = _load_o365_config(conn)
    body = O365ConfigIn(**{
        **{k: saved[k] for k in O365ConfigIn.model_fields if k != "client_secret"},
        **body.model_dump(include=body.model_fields_set),
    })
    try:
        tid = _validate_o365_tenant_id(body.tenant_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    cid = body.client_id.strip()
    if body.enabled and (not tid or not cid):
        raise HTTPException(status_code=400, detail="Tenant ID and Client ID are required when enabling Microsoft 365 SSO")
    if body.enabled and body.auto_provision and not any(d.strip() for d in body.allowed_domains.split(",")):
        raise HTTPException(
            status_code=400,
            detail="List your city's email domains before turning on automatic account creation",
        )
    with pool.connection() as conn:
        existing = _load_o365_config(conn)
        secret = body.client_secret.strip() or existing["client_secret"]
        if body.enabled and not secret:
            raise HTTPException(status_code=400, detail="Client Secret is required when enabling Microsoft 365 SSO")
        save_provider(conn, _PROVIDER_KEY, {
            "enabled": body.enabled,
            "api_key": encrypt_secret(secret),
            "project_id": tid,
            "config": Jsonb({
                "client_id": cid,
                "allowed_domains": body.allowed_domains.strip().lower(),
                "auto_provision": body.auto_provision,
                "default_role": body.default_role,
            }),
            "updated_by": admin["username"],
        })
    record_audit(admin["username"], "integrations.o365_update", "integration", _PROVIDER_KEY, f"Updated M365 SSO (enabled={body.enabled})")
    return get_o365_config(request, admin)


@router.delete("/api/integrations/o365")
def delete_o365_config(admin: dict = Depends(require_admin_recent_reauth)):
    require_not_demo_mode("Removing Microsoft 365 SSO configuration")
    with pool.connection() as conn:
        delete_provider(conn, _PROVIDER_KEY)
    record_audit(admin["username"], "integrations.o365_delete", "integration", _PROVIDER_KEY, "Removed Microsoft 365 SSO configuration")
    return {"deleted": True}


@router.get("/api/auth/sso-providers", response_model=SsoProvidersOut, response_model_exclude_unset=True)
def list_sso_providers():
    with pool.connection() as conn:
        cfg = _load_o365_config(conn)
    return {"o365_enabled": _is_o365_ready(cfg)}


def _exchange_o365_code(tenant_id: str, client_id: str, client_secret: str, code: str, redirect_uri: str, code_verifier: str) -> dict:
    tid = _validate_o365_tenant_id(tenant_id)
    if not tid:
        raise ValueError("Missing tenant_id")
    token_url = f"https://login.microsoftonline.com/{tid}/oauth2/v2.0/token"
    body = urlencode({
        "client_id": client_id,
        "client_secret": client_secret,
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "code_verifier": code_verifier,
        "scope": "openid profile email",
    }).encode("utf-8")
    req = urllib.request.Request(token_url, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"}, method="POST")
    with http_client.vendor_urlopen(http_client.MICROSOFT, req) as resp:
        raw = resp.read(_MAX_OIDC_RESP_BYTES + 1)
        if len(raw) > _MAX_OIDC_RESP_BYTES:
            raise ValueError("OIDC token response too large")
        return json.loads(raw.decode("utf-8"))


_JWKS_CACHE: dict[str, tuple[float, dict]] = {}
_JWKS_CACHE_LOCK = threading.Lock()
_JWKS_CACHE_TTL_SECONDS = 1800


def _fetch_o365_jwks(tenant_id: str, *, force_refresh: bool = False) -> dict:
    tid = _validate_o365_tenant_id(tenant_id)
    if not tid:
        raise ValueError("Missing tenant_id")
    now = time.monotonic()
    if not force_refresh:
        with _JWKS_CACHE_LOCK:
            cached = _JWKS_CACHE.get(tid)
        if cached and (now - cached[0]) < _JWKS_CACHE_TTL_SECONDS:
            return cached[1]
    jwks_url = f"https://login.microsoftonline.com/{tid}/discovery/v2.0/keys"
    with http_client.vendor_urlopen(http_client.MICROSOFT, jwks_url) as resp:
        raw = resp.read(_MAX_OIDC_RESP_BYTES + 1)
        if len(raw) > _MAX_OIDC_RESP_BYTES:
            raise ValueError("OIDC JWKS response too large")
        data = json.loads(raw.decode("utf-8"))
    with _JWKS_CACHE_LOCK:
        _JWKS_CACHE[tid] = (now, data)
    return data


def _resolve_o365_tenant_guid(tenant_id: str) -> str:
    """Resolve a domain-based Entra ID tenant (e.g. contoso.onmicrosoft.com) to its tenant GUID."""
    tid = _validate_o365_tenant_id(tenant_id)
    if not tid:
        raise ValueError("Missing tenant_id")
    if _UUID_RE.match(tid):
        return tid.lower()
    disc_url = f"https://login.microsoftonline.com/{tid}/v2.0/.well-known/openid-configuration"
    with http_client.vendor_urlopen(http_client.MICROSOFT, disc_url) as resp:
        raw = resp.read(_MAX_OIDC_RESP_BYTES + 1)
        if len(raw) > _MAX_OIDC_RESP_BYTES:
            raise ValueError("OIDC discovery response too large")
        doc = json.loads(raw.decode("utf-8"))
    issuer = str(doc.get("issuer") or "").strip()
    m = re.match(r"^https://login\.microsoftonline\.com/([0-9a-fA-F-]{36})/v2\.0/?$", issuer)
    if not m or not _UUID_RE.match(m.group(1)):
        raise ValueError("Unable to resolve tenant GUID from OIDC discovery document")
    return m.group(1).lower()


def _verify_rs256_signature(parts: list[str], header: dict, sig: bytes, tenant_id: str) -> None:
    """Raise unless one of the tenant's published keys signed the token."""
    if header.get("alg") != "RS256":
        raise ValueError("Unsupported JWT algorithm")
    kid = header.get("kid")
    jwks = _fetch_o365_jwks(tenant_id)
    jwk = next((k for k in jwks.get("keys", []) if k.get("kid") == kid), None)
    if not jwk:
        jwks = _fetch_o365_jwks(tenant_id, force_refresh=True)
        jwk = next((k for k in jwks.get("keys", []) if k.get("kid") == kid), None)
    if not jwk or "n" not in jwk or "e" not in jwk:
        raise ValueError("Signing key not found in Microsoft JWKS")

    n = int.from_bytes(_b64u_decode(jwk["n"]), "big")
    e = int.from_bytes(_b64u_decode(jwk["e"]), "big")
    pub_key = rsa.RSAPublicNumbers(e, n).public_key()
    signing_input = f"{parts[0]}.{parts[1]}".encode("ascii")
    pub_key.verify(sig, signing_input, padding.PKCS1v15(), hashes.SHA256())


def _check_token_tenant(configured: str, token_tid: str) -> None:
    """Raise unless the token's tenant is one these settings accept."""
    cfg_tid = configured.strip().lower()
    if not _UUID_RE.match(token_tid):
        raise ValueError("Invalid or missing tenant ID in id_token")
    if cfg_tid not in ("common", "organizations", "consumers"):
        expected_tid = cfg_tid if _UUID_RE.match(cfg_tid) else _resolve_o365_tenant_guid(cfg_tid)
        if token_tid != expected_tid:
            raise ValueError("Tenant mismatch in id_token")
    elif cfg_tid == "organizations" and token_tid == _CONSUMERS_TENANT_ID:
        raise ValueError("Personal consumer accounts are not allowed for organizations tenant")


def _verify_rs256_id_token(id_token: str, cfg: dict, expected_nonce: str) -> dict:
    parts = id_token.split(".")
    if len(parts) != 3:
        raise ValueError("Malformed id_token")
    header = json.loads(_b64u_decode(parts[0]))
    claims = json.loads(_b64u_decode(parts[1]))
    sig = _b64u_decode(parts[2])
    _verify_rs256_signature(parts, header, sig, cfg["tenant_id"])

    now = time.time()
    if claims.get("aud") != cfg["client_id"]:
        raise ValueError("Invalid token audience")
    if int(claims.get("exp", 0)) < now - 30:
        raise ValueError("Expired id_token")
    if claims.get("nbf") is not None and int(claims["nbf"]) > now + 30:
        raise ValueError("id_token not yet valid")
    if claims.get("nonce") != expected_nonce:
        raise ValueError("Invalid OIDC nonce")
    token_tid = str(claims.get("tid") or "").strip().lower()
    _check_token_tenant(cfg["tenant_id"], token_tid)
    iss = str(claims.get("iss") or "").strip()
    expected_issuers = {
        f"https://login.microsoftonline.com/{token_tid}/v2.0",
        f"https://sts.windows.net/{token_tid}/",
    }
    if not iss or iss not in expected_issuers:
        raise ValueError("Invalid token issuer")
    return claims


# Where a sign-in may return to: the same rule as safeAppRedirectPath in web/src/core/safeUrl.js.
_RETURN_PATH_RE = re.compile(r"/(?:app|permits|code)(?:/.*)?")
_REWRITTEN_PATH_RE = re.compile(r"//|/\.{1,2}(?:/|$)|%2e|%2f", re.IGNORECASE)
_CONFIRM_EMAIL_RE = re.compile(r"/\?verify_email=[A-Za-z0-9_-]{16,256}")


def _sanitize_next_url(raw: str | None) -> str:

    candidate = (raw or "").strip()
    if not candidate or not candidate.startswith("/") or candidate.startswith("//"):
        return "/app"
    if "\\" in candidate or "%5c" in candidate.lower():
        return "/app"
    if any(ord(c) < 0x20 or ord(c) == 0x7F for c in candidate):
        return "/app"
    parsed = urlsplit(candidate)
    if parsed.scheme or parsed.netloc:
        return "/app"
    if _CONFIRM_EMAIL_RE.fullmatch(candidate):
        return candidate
    if not _RETURN_PATH_RE.fullmatch(parsed.path) or _REWRITTEN_PATH_RE.search(parsed.path):
        return "/app"
    return candidate


@router.get("/api/auth/o365/login")
def o365_login_start(request: Request, next: str = Query("/app", max_length=512), reauth: bool = Query(False)):
    with pool.connection() as conn:
        cfg = _load_o365_config(conn)
    if not _is_o365_ready(cfg):
        raise HTTPException(status_code=400, detail="Microsoft 365 SSO is not enabled")
    try:
        safe_tid = _validate_o365_tenant_id(cfg["tenant_id"])
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid Microsoft 365 Tenant ID configured") from None

    base = get_app_base_url(request, require_configured=True)
    if not base:
        raise HTTPException(status_code=400, detail="APP_BASE_URL must be configured for Microsoft 365 SSO")
    redirect_uri = f"{base}/api/auth/o365/callback"
    state = secrets.token_urlsafe(24)
    nonce = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(48)
    challenge = _b64u_encode(hashlib.sha256(verifier.encode("ascii")).digest())
    safe_next = _sanitize_next_url(next)

    with pool.connection() as conn:
        save_oidc_state(conn, state, nonce, verifier, safe_next, _STATE_TTL_SEC)

    oidc_params = {
        "client_id": cfg["client_id"],
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "response_mode": "query",
        "scope": "openid profile email",
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    if reauth:
        oidc_params["prompt"] = "login"
        oidc_params["max_age"] = "0"
    auth_url = f"https://login.microsoftonline.com/{safe_tid}/oauth2/v2.0/authorize?" + urlencode(oidc_params)
    resp = RedirectResponse(url=auth_url, status_code=302)
    resp.set_cookie(
        _STATE_COOKIE,
        state,
        max_age=_STATE_TTL_SEC,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
        path="/",
    )
    return resp


@router.get("/api/auth/o365/reauth")
def o365_reauth_start(
    request: Request,
    next: str = Query("/app", max_length=512),
    _: dict = Depends(require_authenticated),
):
    """Force fresh interactive Microsoft 365 authentication for step-up reauth."""
    return o365_login_start(request, next=next, reauth=True)


def _o365_redirect(url: str) -> RedirectResponse:
    """Send the browser on, forgetting this sign-in's state cookie."""
    resp = RedirectResponse(url=url, status_code=302)
    resp.delete_cookie(_STATE_COOKIE, path="/")
    return resp


def _consume_o365_state(request: Request, code: str, state: str) -> dict:
    """Refuse a callback this browser did not ask for; each state works once."""
    cookie_state = request.cookies.get(_STATE_COOKIE, "")
    if not state or not code or not cookie_state or not secrets.compare_digest(state, cookie_state):
        raise HTTPException(status_code=400, detail="Invalid or missing OIDC state")

    with pool.connection() as conn:
        row = take_oidc_state(conn, state, _STATE_TTL_SEC)
    if not row:
        raise HTTPException(status_code=400, detail="Expired OIDC state")
    return {"nonce": row["nonce"], "verifier": row["verifier"], "next": row["next_url"]}


def _verify_o365_code(request: Request, code: str, entry: dict) -> tuple[dict, dict]:
    """Trade the code for an id_token and check it. Returns the saved settings and the token's claims."""
    with pool.connection() as conn:
        cfg = _load_o365_config(conn)
    if not _is_o365_ready(cfg):
        raise HTTPException(status_code=400, detail="Microsoft 365 SSO is not enabled")

    base = get_app_base_url(request, require_configured=True)
    if not base:
        raise HTTPException(status_code=400, detail="APP_BASE_URL must be configured for Microsoft 365 SSO")
    redirect_uri = f"{base}/api/auth/o365/callback"
    try:
        tok = _exchange_o365_code(
            cfg["tenant_id"], cfg["client_id"], cfg["client_secret"], code, redirect_uri, entry["verifier"]
        )
        claims = _verify_rs256_id_token(tok.get("id_token", ""), cfg, entry["nonce"])
    except Exception as exc:
        logger.warning("Microsoft 365 verification failed: %s", exc)
        raise HTTPException(status_code=401, detail="Microsoft 365 verification failed") from exc
    return cfg, claims


class _O365Identity(NamedTuple):
    email: str
    verified_email_claim: str  # the token's own "email" claim; blank when only preferred_username was sent
    claim_verified: bool
    oid: str
    sso_key: str
    is_multi_tenant_cfg: bool
    allowed_domains: list[str]

    @property
    def has_verified_email(self) -> bool:
        return bool(self.verified_email_claim and self.claim_verified)


def _o365_identity(cfg: dict, claims: dict) -> _O365Identity:
    """Who the token describes, refused unless these settings allow that person to sign in."""
    verified_email_claim = str(claims.get("email") or "").strip().lower()
    email = (verified_email_claim or str(claims.get("preferred_username") or "")).strip().lower()
    oid = str(claims.get("oid") or claims.get("sub") or "").strip()
    token_tid = str(claims.get("tid") or "").strip().lower()
    if not email or "@" not in email or not oid or not token_tid:
        raise HTTPException(status_code=401, detail="Microsoft 365 token missing email, subject, or tenant")
    who = _O365Identity(
        email=email,
        verified_email_claim=verified_email_claim,
        claim_verified=(
            claims.get("xms_edov") in (True, 1, "1", "true", "True")
            or claims.get("email_verified") is True
        ),
        oid=oid,
        sso_key=_subject_key(token_tid, oid),
        is_multi_tenant_cfg=cfg["tenant_id"].strip().lower() in ("common", "organizations", "consumers"),
        allowed_domains=[d.strip().lower() for d in cfg["allowed_domains"].split(",") if d.strip()],
    )
    if who.is_multi_tenant_cfg and not who.has_verified_email:
        raise HTTPException(status_code=403, detail="Verified email claim is required for multi-tenant Microsoft 365 SSO")
    if who.is_multi_tenant_cfg and cfg["auto_provision"] and not who.allowed_domains:
        raise HTTPException(status_code=403, detail="Allowed email domains must be configured for multi-tenant auto-provisioning")
    domain = (verified_email_claim if who.is_multi_tenant_cfg else email).split("@", 1)[1]
    if who.allowed_domains and domain not in who.allowed_domains:
        raise HTTPException(status_code=403, detail=f"Email domain '{domain}' is not permitted for SSO")
    return who


def _find_o365_user(conn: Conn, who: _O365Identity) -> Row | None:
    """The account already tied to this Microsoft sign-in, moving an old-style link to the new form."""
    row = conn.execute(
        "SELECT id, username, is_active FROM users WHERE sso_subject = %s AND sso_subject <> ''",
        (who.sso_key,),
    ).fetchone()
    if not row and not who.is_multi_tenant_cfg:
        legacy = conn.execute(
            "SELECT id, username, is_active FROM users "
            "WHERE sso_subject = %s AND sso_subject <> '' AND is_active = TRUE FOR UPDATE",
            (who.oid,),
        ).fetchone()
        if legacy:
            conn.execute("UPDATE users SET sso_subject = %s WHERE id = %s AND is_active = TRUE", (who.sso_key, legacy["id"]))
            row = legacy
    return row


def _link_o365_user_by_email(conn: Conn, who: _O365Identity) -> Row | None:
    """Tie an unlinked account to this sign-in when both sides have verified the same email."""
    if not (who.has_verified_email and (not who.is_multi_tenant_cfg or bool(who.allowed_domains))):
        return None
    row = conn.execute(
        "SELECT id, username, is_active FROM users "
        "WHERE LOWER(email) = %s AND email_verified = TRUE "
        "AND is_active = TRUE "
        "AND (sso_subject = '' OR sso_subject IS NULL) "
        "ORDER BY id ASC LIMIT 1 FOR UPDATE",
        (who.verified_email_claim,),
    ).fetchone()
    if row:
        conn.execute(
            "UPDATE users SET sso_subject = %s "
            "WHERE id = %s AND is_active = TRUE AND (sso_subject = '' OR sso_subject IS NULL)",
            (who.sso_key, row["id"]),
        )
        # Anyone can self-register an applicant account, so its old password and sessions
        # end here. The owner can set a new password with a reset email.
        replaced = conn.execute(
            "UPDATE users SET password_hash = %s WHERE id = %s AND role = 'applicant' RETURNING id",
            (hash_password(secrets.token_urlsafe(32)), row["id"]),
        ).fetchone()
        if replaced:
            end_sessions(conn, row["id"])
    return row


def _provision_o365_user(conn: Conn, cfg: dict, who: _O365Identity) -> Row | RedirectResponse:
    """Make an account for a new person. Returns its row, or the redirect that turns them away."""
    # Without a domain list, guests invited to the directory would become staff here.
    if not cfg["auto_provision"] or not who.allowed_domains:
        return _o365_redirect("/?sso_error=no_account")
    if who.is_multi_tenant_cfg and not who.has_verified_email:
        raise HTTPException(status_code=403, detail="Verified email claim is required for multi-tenant SSO auto-provisioning")
    existing = conn.execute(
        "SELECT id, username, role, email_verified, COALESCE(sso_subject, '') AS sso_subject FROM users "
        "WHERE LOWER(email) = %s LIMIT 1 FOR UPDATE",
        (who.email,),
    ).fetchone()
    if existing:
        if existing["role"] != "applicant" or existing["email_verified"] or existing["sso_subject"]:
            return _o365_redirect("/?sso_error=email_conflict")
        _take_back_email(conn, existing, who.email)
    return _insert_o365_user(conn, cfg, who)


def _take_back_email(conn: Conn, holder: Row, email: str) -> None:
    """Free an address that somebody registered here without ever confirming it, for the person Microsoft says has it.

    The other account keeps its sign-in and its records, but no longer goes by this address.
    """
    username = holder["username"]
    if username.lower() == email:
        username = f"applicant_{holder['id']}_{secrets.token_hex(3)}"
    conn.execute("UPDATE users SET email = '', username = %s WHERE id = %s", (username, holder["id"]))
    drop_reset_tokens(conn, holder["id"])
    drop_verification_tokens(conn, holder["id"])
    record_audit(
        "system", "user.email_released", "users", str(holder["id"]),
        f"Unconfirmed address {email} released to its owner's Microsoft 365 sign-in; the account is now {username}", conn=conn,
    )


def _insert_o365_user(conn: Conn, cfg: dict, who: _O365Identity) -> Row | RedirectResponse:
    """Insert under the first free username made from the email address."""


    raw_local = who.email.split("@", 1)[0]
    base_uname = re.sub(r"[^a-zA-Z0-9._-]+", "_", raw_local).strip("._-")[:32] or "user"
    uname = base_uname
    suffix = 1
    for attempt in range(20):
        if attempt > 0 or is_reserved_platform_username(uname):
            uname = (
                f"{base_uname[:26]}_{suffix}"
                if attempt < 10
                else f"{base_uname[:23]}_{secrets.token_hex(4)}"
            )
            suffix += 1
            if is_reserved_platform_username(uname):
                continue
        try:
            with conn.transaction():
                return returned_row(conn.execute(
                    "INSERT INTO users (username, email, password_hash, role, sso_subject, email_verified, is_active) "
                    "VALUES (%s, %s, %s, %s, %s, %s, TRUE) RETURNING id, username, is_active",
                    (uname, who.email, hash_password(secrets.token_urlsafe(32)), cfg["default_role"], who.sso_key, who.has_verified_email),
                ))
        except UniqueViolation as exc:
            if "email" in str(exc).lower():
                return _o365_redirect("/?sso_error=email_conflict")
    raise HTTPException(status_code=409, detail="Unable to provision unique username for SSO user")


def _has_totp(conn: Conn, user_id: int) -> bool:
    totp_row = conn.execute(
        "SELECT totp_enabled, totp_secret FROM users WHERE id = %s",
        (user_id,),
    ).fetchone()
    return bool(totp_row and totp_row["totp_enabled"] and totp_row["totp_secret"])


def _is_fresh_o365_auth(claims: dict) -> bool:
    """True when the person typed their Microsoft password recently enough to count as reauthentication."""
    auth_time_raw = claims.get("auth_time")
    if auth_time_raw is None:
        return False
    try:
        auth_age = time.time() - float(auth_time_raw)
    except (TypeError, ValueError):
        return False
    return -60 <= auth_age <= REAUTH_TTL_SECONDS


def _start_o365_session(conn: Conn, user_id: int, claims: dict) -> str:
    """A session that counts as just signed in only if Microsoft asked for the password just now."""
    return start_session(conn, user_id, signed_in_ago=0 if _is_fresh_o365_auth(claims) else REAUTH_TTL_SECONDS + 60)


@router.get("/api/auth/o365/callback")
def o365_login_callback(
    request: Request,
    code: str = Query("", max_length=4096),
    state: str = Query("", max_length=256),
    error: str = Query("", max_length=128),
):
    if error:

        safe_err = error.strip() if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", (error or "").strip()) else "sso_failed"
        return _o365_redirect(f"/?sso_error={quote(safe_err, safe='')}")
    entry = _consume_o365_state(request, code, state)
    cfg, claims = _verify_o365_code(request, code, entry)
    who = _o365_identity(cfg, claims)

    # An HTTPException raised in here rolls the account changes back; a returned redirect keeps them.
    with pool.connection() as conn, conn.transaction():
        row = _find_o365_user(conn, who) or _link_o365_user_by_email(conn, who)
        if not row:
            created = _provision_o365_user(conn, cfg, who)
            if isinstance(created, RedirectResponse):
                return created
            row = created
        if not row["is_active"]:
            raise HTTPException(status_code=403, detail="Account is disabled")
        if _has_totp(conn, row["id"]):
            return _o365_redirect("/?sso_error=totp_required")
        session_token = _start_o365_session(conn, row["id"], claims)
        conn.execute("UPDATE users SET last_login_at = now() WHERE id = %s", (row["id"],))
        record_audit(row["username"], "auth.login_o365", "user", str(row["id"]), f"Microsoft 365 SSO login ({who.email})", conn=conn)

    resp = _o365_redirect(entry["next"])
    resp.set_cookie(
        SESSION_COOKIE,
        session_token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="strict",
        path="/",
    )
    return resp
