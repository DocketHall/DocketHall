# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""The OpenID Connect exchange with Microsoft: the tenant ID, the token request, the signing keys and the id_token checks."""

import base64
import json
import re
import threading
import time
from urllib.parse import urlencode
import urllib.request

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from ..other_sites import http_client

_UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_TENANT_DOMAIN_RE = re.compile(r"^[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)+$")
_CONSUMERS_TENANT_ID = "9188040d-6c67-4c5b-b112-36a304b66dad"
_MAX_OIDC_RESP_BYTES = 1024 * 1024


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


def _b64u_decode(data: str) -> bytes:
    rem = len(data) % 4
    if rem:
        data += "=" * (4 - rem)
    return base64.urlsafe_b64decode(data.encode("ascii"))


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


def verify_rs256_id_token(id_token: str, cfg: dict, expected_nonce: str) -> dict:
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
