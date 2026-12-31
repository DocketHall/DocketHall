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

"""Microsoft sign in."""

from __future__ import annotations

import base64
import json
import time
import unittest
import uuid
from contextlib import contextmanager
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse

from app.sign_in import sso, sso_oidc
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi import HTTPException
from tests.support.rows import row
from tests.support.questions import agree


def _b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")

def _make_signed_jwt(priv_key, kid: str, claims: dict) -> str:
    header = _b64u(json.dumps({"alg": "RS256", "typ": "JWT", "kid": kid}).encode("utf-8"))
    payload = _b64u(json.dumps(claims).encode("utf-8"))
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = priv_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return f"{header}.{payload}.{_b64u(sig)}"

class _FakeResult:
    def __init__(self, rows=None):
        self._rows = list(rows or [])

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

class _FakeConn:
    def __init__(self, responses=None):
        self._responses = list(responses or [])
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((str(query), params))
        if self._responses:
            return _FakeResult(self._responses.pop(0))
        return _FakeResult([])

    @contextmanager
    def transaction(self):
        yield


def test_o365_sso_disabled_by_default(anon_client):
    """When O365 SSO is not configured, sso-providers reports false and login returns 400."""
    sp = anon_client.get("/api/auth/sso-providers")
    assert sp.status_code == 200
    assert sp.json()["o365_enabled"] is False

    start = anon_client.get("/api/auth/o365/login", follow_redirects=False)
    assert start.status_code == 400


def test_o365_sso_config_and_full_oidc_callback_flow(admin_client, anon_client, monkeypatch):
    """Admin configures O365 SSO -> OIDC login redirects -> callback verifies RS256 id_token & logs user in."""
    from app.sign_in import sso, sso_oidc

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
    monkeypatch.setattr(sso, "exchange_o365_code", lambda *args, **kwargs: {"id_token": id_token})
    monkeypatch.setattr(sso_oidc, "_fetch_o365_jwks", lambda _tid: jwks)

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
    rem = agree(admin_client, "DELETE", "/api/integrations/o365")
    assert rem.status_code == 200
    assert anon_client.get("/api/auth/sso-providers").json()["o365_enabled"] is False


def test_sso_error_redirect_url_encoded(anon_client):
    res = anon_client.get(
        "/api/auth/o365/callback?error=access_denied%26injected%3D1",
        follow_redirects=False,
    )
    assert res.status_code == 302
    assert res.headers["location"] == "/?sso_error=sso_failed"
    assert "injected" not in res.headers["location"]

    ok_res = anon_client.get(
        "/api/auth/o365/callback?error=access_denied",
        follow_redirects=False,
    )
    assert ok_res.status_code == 302
    assert ok_res.headers["location"] == "/?sso_error=access_denied"


class MicrosoftSignInTests(unittest.TestCase):
    def test_sso_tenant_id_validation_and_subject_keying(self):
        from app.sign_in.sso import _subject_key
        from app.sign_in.sso_oidc import validate_o365_tenant_id

        self.assertEqual(validate_o365_tenant_id("common"), "common")
        self.assertEqual(
            validate_o365_tenant_id("12345678-1234-1234-1234-1234567890ab"),
            "12345678-1234-1234-1234-1234567890ab",
        )
        with self.assertRaises(ValueError):
            validate_o365_tenant_id("evil.com/path")
        self.assertEqual(_subject_key("tid-1", "oid-2"), "tid-1:oid-2")

    def test_sso_sanitize_next_url_blocks_open_redirects(self):
        from app.sign_in.sso import _sanitize_next_url

        # Valid relative paths
        self.assertEqual(_sanitize_next_url("/app/agendas/3"), "/app/agendas/3")
        self.assertEqual(_sanitize_next_url("/app/permits?tab=open"), "/app/permits?tab=open")
        for good in ("/app", "/app#agendas", "/code?sec=12.04", "/permits", "/?confirm_email=1"):
            self.assertEqual(_sanitize_next_url(good), good)

        # Unsafe open-redirect payloads must fall back to /app
        for bad in (
            None,
            "",
            "https://evil.example/phish",
            "//evil.example/phish",
            "///app",  # a browser reads this as another site named "app"
            "/app/..\\..\\api/me",  # and each backslash as "/"
            "/app/..%5C..%5Capi/me",
            "/\\evil.example",
            "/%5cevil.example",
            "/%5Cevil.example",
            "/app\r\nSet-Cookie: a=b",
            "/app\x00/x",
            "javascript:alert(1)",
            "/api/me",
            "/application",
            "/app/../api/me",
            "/app/%2e%2e/api/me",
            "/app/..%2Fapi/me",
            "/app//example.org",
            "/?reset=abcdefghijklmnop",
        ):
            self.assertEqual(_sanitize_next_url(bad), "/app", f"Failed to sanitize: {bad!r}")

    def test_o365_domain_tenant_resolution_extracts_guid(self):
        import io
        import json
        from unittest import mock

        expected_guid = "11111111-2222-3333-4444-555555555555"
        payload = json.dumps({
            "issuer": f"https://login.microsoftonline.com/{expected_guid}/v2.0"
        }).encode("utf-8")

        class _Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        with mock.patch("urllib.request.urlopen", return_value=_Resp(payload)):
            self.assertEqual(sso_oidc._resolve_o365_tenant_guid("contoso.onmicrosoft.com"), expected_guid)

        # Direct GUID returns normalized lowercase without network call
        self.assertEqual(sso_oidc._resolve_o365_tenant_guid(expected_guid.upper()), expected_guid)

    def test_o365_jwks_cache_uses_ttl(self) -> None:
        sso_oidc._JWKS_CACHE.clear()
        fake_resp = MagicMock()
        fake_resp.__enter__.return_value = fake_resp
        fake_resp.read.return_value = b'{"keys":[{"kid":"k1"}]}'
        with patch("urllib.request.urlopen", return_value=fake_resp) as mock_open:
            d1 = sso_oidc._fetch_o365_jwks("11111111-1111-1111-1111-111111111111")
            d2 = sso_oidc._fetch_o365_jwks("11111111-1111-1111-1111-111111111111")
            self.assertEqual(d1, d2)
            self.assertEqual(mock_open.call_count, 1)

    def test_o365_verify_rs256_refreshes_jwks_on_unknown_kid(self) -> None:
        import base64
        import json

        def _b64u(obj: dict) -> str:
            return base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=").decode()

        token = f"{_b64u({'alg': 'RS256', 'kid': 'rotated-k2'})}.{_b64u({'aud': 'cid'})}.{_b64u({'s': 1})}"
        cfg = {"tenant_id": "11111111-1111-1111-1111-111111111111", "client_id": "cid"}
        calls: list[bool] = []

        def _fake_fetch(tid: str, *, force_refresh: bool = False) -> dict:
            calls.append(force_refresh)
            return {"keys": [{"kid": "old-k1"}]}

        with patch.object(sso_oidc, "_fetch_o365_jwks", side_effect=_fake_fetch):
            with self.assertRaises(ValueError):
                sso_oidc.verify_rs256_id_token(token, cfg, "nonce")
        self.assertEqual(calls, [False, True])

    def test_o365_multitenant_rejects_unverified_claims_for_allowed_domains(self):
        cfg = {
            "enabled": True,
            "tenant_id": "common",
            "client_id": "cid",
            "client_secret": "sec",
            "allowed_domains": "city.gov",
            "auto_provision": True,
            "default_role": "admin_staff",
        }
        conn = _FakeConn([[row(nonce="n", verifier="v", next_url="/")]])

        @contextmanager
        def _fake_conn_ctx():
            yield conn

        fake_pool = type("_FakePool", (), {"connection": staticmethod(_fake_conn_ctx)})()
        req = MagicMock()
        req.cookies = {sso._STATE_COOKIE: "s"}

        with (
            patch.object(sso, "pool", fake_pool),
            patch.object(sso, "_load_o365_config", return_value=cfg),
            patch.object(sso, "get_app_base_url", return_value="https://city.gov"),
            patch.object(sso, "exchange_o365_code", return_value={"id_token": "tok"}),
            patch.object(
                sso,
                "verify_rs256_id_token",
                return_value={"email": "attacker@city.gov", "xms_edov": 0, "oid": "oid1", "tid": "evil-tid"},
            ),
            self.assertRaises(HTTPException) as ctx,
        ):
            sso.o365_login_callback(req, code="c", state="s", error="")
        self.assertEqual(ctx.exception.status_code, 403)
        self.assertEqual(len(conn.executed), 1)
