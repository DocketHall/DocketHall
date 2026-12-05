"""Tests for optional Microsoft 365 / Entra ID OIDC SSO."""
import base64
import json
import time
from urllib.parse import parse_qs, urlparse
import uuid

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa


def _b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _make_signed_jwt(priv_key, kid: str, claims: dict) -> str:
    header = _b64u(json.dumps({"alg": "RS256", "typ": "JWT", "kid": kid}).encode("utf-8"))
    payload = _b64u(json.dumps(claims).encode("utf-8"))
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = priv_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return f"{header}.{payload}.{_b64u(sig)}"


def test_o365_sso_disabled_by_default(anon_client):
    """When O365 SSO is not configured, sso-providers reports false and login returns 400."""
    sp = anon_client.get("/api/auth/sso-providers")
    assert sp.status_code == 200
    assert sp.json()["o365_enabled"] is False

    start = anon_client.get("/api/auth/o365/login", follow_redirects=False)
    assert start.status_code == 400


def test_o365_sso_config_and_full_oidc_callback_flow(admin_client, anon_client, monkeypatch):
    """Admin configures O365 SSO -> OIDC login redirects -> callback verifies RS256 id_token & logs user in."""
    from app import sso

    priv_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_nums = priv_key.public_key().public_numbers()
    kid = "test-kid-1"
    jwks = {
        "keys": [
            {
                "kty": "RSA",
                "kid": kid,
                "use": "sig",
                "alg": "RS256",
                "n": _b64u(pub_nums.n.to_bytes((pub_nums.n.bit_length() + 7) // 8, "big")),
                "e": _b64u(pub_nums.e.to_bytes((pub_nums.e.bit_length() + 7) // 8, "big")),
            }
        ]
    }

    tenant_id = "11111111-2222-3333-4444-555555555555"
    client_id = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"

    # 1. Admin configures optional O365 SSO
    put = admin_client.put(
        "/api/integrations/o365",
        json={
            "enabled": True,
            "tenant_id": tenant_id,
            "client_id": client_id,
            "client_secret": "super-secret-value",
            "allowed_domains": "millbrook.gov",
            "auto_provision": True,
            "default_role": "non_admin_staff",
        },
    )
    assert put.status_code == 200, put.text
    assert put.json()["enabled"] is True
    assert put.json()["has_client_secret"] is True
    assert "client_secret" not in put.json()

    sp = anon_client.get("/api/auth/sso-providers")
    assert sp.status_code == 200
    assert sp.json()["o365_enabled"] is True

    # 2. Start OIDC login -> redirects to Microsoft with state & PKCE challenge
    start = anon_client.get("/api/auth/o365/login?next=/app#agendas", follow_redirects=False)
    assert start.status_code == 302
    loc = urlparse(start.headers["location"])
    assert loc.netloc == "login.microsoftonline.com"
    qs = parse_qs(loc.query)
    state = qs["state"][0]
    nonce = qs["nonce"][0]

    # 3. Mock Microsoft token exchange + JWKS
    email = f"clerk_{uuid.uuid4().hex[:6]}@millbrook.gov"
    oid = f"oid-{uuid.uuid4().hex[:8]}"
    id_token = _make_signed_jwt(
        priv_key,
        kid,
        {
            "aud": client_id,
            "tid": tenant_id,
            "iss": f"https://login.microsoftonline.com/{tenant_id}/v2.0",
            "nonce": nonce,
            "exp": int(time.time()) + 300,
            "email": email,
            "oid": oid,
        },
    )
    monkeypatch.setattr(sso, "_exchange_o365_code", lambda *args, **kwargs: {"id_token": id_token})
    monkeypatch.setattr(sso, "_fetch_o365_jwks", lambda _tid: jwks)

    # 4. Callback creates/binds user and sets session cookie
    cb = anon_client.get(f"/api/auth/o365/callback?code=authcode123&state={state}", follow_redirects=False)
    assert cb.status_code == 302
    assert cb.headers["location"].startswith("/app")

    me = anon_client.get("/api/me")
    assert me.status_code == 200
    assert me.json()["email"] == email

    # 5. Replaying same state is rejected (400)
    replay = anon_client.get(f"/api/auth/o365/callback?code=authcode123&state={state}", follow_redirects=False)
    assert replay.status_code == 400

    # 6. Admin removes O365 SSO config -> back to disabled
    rem = admin_client.delete("/api/integrations/o365")
    assert rem.status_code == 200
    assert anon_client.get("/api/auth/sso-providers").json()["o365_enabled"] is False
