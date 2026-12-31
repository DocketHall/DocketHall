# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""The OpenID Connect exchange with Microsoft: the tenant ID, the token request, the signing keys and the id_token checks."""

import json
import re
import threading
import time
from urllib.parse import urlencode
import urllib.request

import jwt

from ..other_sites import http_client

_UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_TENANT_DOMAIN_RE = re.compile(r"^[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)+$")
_CONSUMERS_TENANT_ID = "9188040d-6c67-4c5b-b112-36a304b66dad"
_MAX_OIDC_RESP_BYTES = 1024 * 1024
# How far the clocks may differ.
_CLOCK_SECONDS = 30


def validate_o365_tenant_id(tid: str) -> str:
    clean = (tid or "").strip()
    if not clean:
        return ""
    low = clean.lower()
    if low in ("common", "organizations", "consumers"):
        return low
    if _UUID_RE.match(clean) or _TENANT_DOMAIN_RE.match(clean):
        return clean
    raise ValueError("Invalid Microsoft 365 Tenant ID format")


def exchange_o365_code(tenant_id: str, client_id: str, client_secret: str, code: str, redirect_uri: str, code_verifier: str) -> dict:
    tid = validate_o365_tenant_id(tenant_id)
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
    tid = validate_o365_tenant_id(tenant_id)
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
    tid = validate_o365_tenant_id(tenant_id)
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


def _signing_key(kid: str | None, tenant_id: str) -> jwt.PyJWK:
    """The tenant's published key with this name. Asks Microsoft again for one that is not known yet."""
    for force_refresh in (False, True):
        published = _fetch_o365_jwks(tenant_id, force_refresh=force_refresh).get("keys", [])
        if key := next((k for k in published if k.get("kid") == kid), None):
            return jwt.PyJWK({"kty": "RSA", **key}, algorithm="RS256")
    raise ValueError("Signing key not found in Microsoft JWKS")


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


def verify_rs256_id_token(id_token: str, cfg: dict, expected_nonce: str) -> dict:
    """What a sign-in token of Microsoft says, once it is certain that it was made for this sign-in."""
    key = _signing_key(jwt.get_unverified_header(id_token).get("kid"), cfg["tenant_id"])
    claims = jwt.decode(
        id_token, key, algorithms=["RS256"], audience=cfg["client_id"], leeway=_CLOCK_SECONDS,
        options={"require": ["exp", "aud", "iss"]},
    )
    if claims.get("nonce") != expected_nonce:
        raise ValueError("Invalid OIDC nonce")
    token_tid = str(claims.get("tid") or "").strip().lower()
    _check_token_tenant(cfg["tenant_id"], token_tid)
    # Only known now, because the settings may accept every tenant.
    if claims["iss"] not in (f"https://login.microsoftonline.com/{token_tid}/v2.0", f"https://sts.windows.net/{token_tid}/"):
        raise ValueError("Invalid token issuer")
    return claims
