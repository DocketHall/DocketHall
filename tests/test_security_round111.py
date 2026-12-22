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

"""Regression tests for Round 111 security hardening."""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "api"))

try:
    from cryptography.fernet import Fernet
    from fastapi import HTTPException
    from app import auth as auth_mod
    from app import crypto as crypto_mod
    from app import integrations as integrations_mod
    from app import sso as sso_mod
    from app.ai_assistant import tool_helpers as ai_helpers
    from app.backup import offsite_and_demo as offsite_mod
    from app.payments import bills as bills_mod

    HAS_API_DEPS = True
except ImportError:
    HAS_API_DEPS = False


class Round111StaticTests(unittest.TestCase):
    def test_swarm_overlay_subnet_and_nginx_docs(self) -> None:
        stack = (ROOT / "docker-stack.yml").read_text(encoding="utf-8")
        self.assertIn("subnet: ${FRONTEND_SUBNET:-10.240.0.0/24}", stack)
        self.assertIn("TRUSTED_PROXIES: \"${TRUSTED_PROXIES:-127.0.0.1,${FRONTEND_SUBNET:-10.240.0.0/24}}\"", stack)
        self.assertIn("secrets_encryption_key", stack)

        nginx = (ROOT / "web" / "nginx.conf").read_text(encoding="utf-8")
        self.assertIn("set_real_ip_from <LB_IP_OR_CIDR>", nginx)

    def test_admin_created_users_unverified_and_step_up_reauth_present(self) -> None:
        users_src = (ROOT / "api" / "app" / "users.py").read_text(encoding="utf-8")
        self.assertIn("VALUES (%s, %s, %s, %s, %s, %s, %s, %s, FALSE)", users_src)
        self.assertNotIn("VALUES (%s, %s, %s, %s, %s, %s, %s, %s, TRUE)", users_src)
        self.assertGreaterEqual(users_src.count("Depends(require_admin_recent_reauth)"), 3)

        stripe_src = (ROOT / "api" / "app" / "payments" / "stripe_routes.py").read_text(encoding="utf-8")
        self.assertIn("Depends(require_admin_recent_reauth)", stripe_src)

        webhooks_src = (ROOT / "api" / "app" / "webhooks.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(webhooks_src.count("Depends(require_recent_reauth)"), 3)

        offsite_src = (ROOT / "api" / "app" / "backup" / "offsite_and_demo.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(offsite_src.count("Depends(require_recent_reauth)"), 2)

        ai_src = (ROOT / "api" / "app" / "ai_assistant" / "routes.py").read_text(encoding="utf-8")
        save_ai_idx = ai_src.index("def save_ai_config(")
        self.assertIn("Depends(require_recent_reauth)", ai_src[save_ai_idx : save_ai_idx + 200])
        self.assertGreaterEqual(ai_src.count("Depends(require_recent_reauth)"), 2)

        integ_src = (ROOT / "api" / "app" / "integrations.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(integ_src.count("Depends(require_recent_reauth)"), 6)

    def test_round111_secret_encryption_and_decryption_consistency(self) -> None:
        subs_src = (ROOT / "api" / "app" / "subscriptions.py").read_text(encoding="utf-8")
        self.assertIn('app_pw = decrypt_secret((row[1] or "").strip())', subs_src)

        integ_src = (ROOT / "api" / "app" / "integrations.py").read_text(encoding="utf-8")
        self.assertIn("(encrypt_secret(smtp_pass), smtp_email, Jsonb(cfg_seed))", integ_src)
        self.assertIn('key_to_test = decrypt_secret((row[0] or "").strip()) if row else ""', integ_src)

        my_acct_src = (ROOT / "api" / "app" / "my_account.py").read_text(encoding="utf-8")
        self.assertIn('decrypt_secret(stripe_row[1] or "").strip()', my_acct_src)

    def test_round111_auth_and_sso_hardening(self) -> None:
        auth_src = (ROOT / "api" / "app" / "auth.py").read_text(encoding="utf-8")
        self.assertIn(
            "SELECT password_hash, totp_enabled, totp_secret, COALESCE(totp_last_step, 0) FROM users WHERE id = %s AND is_active FOR UPDATE",
            auth_src,
        )
        self.assertIn("FOR UPDATE OF t", auth_src)
        self.assertIn("validate_password_strength(body.new_password, uname, role=role)", auth_src)
        reset_fn = auth_src.split("def confirm_password_reset", 1)[1]
        self.assertLess(
            reset_fn.index("validate_password_strength(body.new_password, uname, role=role)"),
            reset_fn.index("UPDATE password_reset_tokens SET used_at = now()"),
        )

        sso_src = (ROOT / "api" / "app" / "sso.py").read_text(encoding="utf-8")
        self.assertIn('_fetch_o365_jwks(cfg["tenant_id"], force_refresh=True)', sso_src)

    def test_supply_chain_alignment_and_gpg_passphrase_file(self) -> None:
        install = (ROOT / "scripts" / "install-vps.sh").read_text(encoding="utf-8")
        self.assertIn("python:3.15-slim@sha256:b70a7fb3e60ceaf202ec9643be7d05cfddd334840ec58c54cda64242d743e41d", install)
        self.assertNotIn("python:3.13-slim@", install)

        backup = (ROOT / "scripts" / "backup-offsite.sh").read_text(encoding="utf-8")
        self.assertIn("BACKUP_GPG_PASSPHRASE_FILE", backup)


@unittest.skipUnless(HAS_API_DEPS, "API dependencies not installed")
class Round111RuntimeTests(unittest.TestCase):
    def test_crypto_multifernet_encryption_and_rotation(self) -> None:
        k1 = Fernet.generate_key().decode()
        k2 = Fernet.generate_key().decode()
        with patch.dict(os.environ, {"SECRETS_ENCRYPTION_KEY": k1}, clear=False):
            token = crypto_mod.encrypt_secret("sk_live_test_123")
            self.assertTrue(token.startswith("enc:v1:"))
            self.assertEqual(crypto_mod.decrypt_secret(token), "sk_live_test_123")
        with patch.dict(os.environ, {"SECRETS_ENCRYPTION_KEY": f"{k2},{k1}"}, clear=False):
            self.assertEqual(crypto_mod.decrypt_secret(token), "sk_live_test_123")
        self.assertEqual(crypto_mod.decrypt_secret("legacy-plain"), "legacy-plain")

    def test_get_app_base_url_delegates_in_multitenant_mode(self) -> None:
        with (
            patch.dict(os.environ, {"MULTI_TENANT": "true", "APP_BASE_URL": "https://platform.example.com"}, clear=False),
            patch("app.tenancy.resolve_tenant_base_url", return_value="https://oakridge.example.com"),
        ):
            self.assertEqual(integrations_mod.get_app_base_url(), "https://oakridge.example.com")

    def test_password_strength_policy(self) -> None:
        with self.assertRaises(HTTPException):
            auth_mod.validate_password_strength("short123", "staff1", role="admin_staff")
        with self.assertRaises(HTTPException):
            auth_mod.validate_password_strength("password123", "resident1", role="applicant")
        auth_mod.validate_password_strength("StrongerPass!2026", "staff1", role="admin_staff")

    def test_public_ai_uses_shared_rate_limiter(self) -> None:
        from app import rate_limit

        self.assertIs(ai_helpers._PUBLIC_AI_LIMITER, rate_limit.rate_limiter)

    def test_s3_endpoint_dns_failure_raises(self) -> None:
        with (
            patch.dict(os.environ, {"ALLOW_PRIVATE_S3_ENDPOINT": "true"}, clear=False),
            patch("socket.getaddrinfo", side_effect=OSError("dns failed")),
        ):
            with self.assertRaises(ValueError):
                offsite_mod._resolve_s3_endpoint_target("https://unresolvable.internal:9000")

    def test_bill_verify_token_matching(self) -> None:
        fake_row = (1, "UTIL-2026-1234", "utility", "ACCT-1001", "Jane Doe", "", "412 Oak St, Millbrook, MN 55001", "", "$84.17")
        self.assertTrue(bills_mod._matches_bill_verify(fake_row, "412"))
        self.assertTrue(bills_mod._matches_bill_verify(fake_row, "ACCT-1001"))
        self.assertTrue(bills_mod._matches_bill_verify(fake_row, "$84.17"))
        # Most customers in a small city share a ZIP code, so it verifies nothing.
        self.assertFalse(bills_mod._matches_bill_verify(fake_row, "55001"))
        self.assertTrue(bills_mod._matches_bill_verify(fake_row, "Doe"))
        self.assertFalse(bills_mod._matches_bill_verify(fake_row, "999"))

    def test_o365_jwks_cache_uses_ttl(self) -> None:
        sso_mod._JWKS_CACHE.clear()
        fake_resp = MagicMock()
        fake_resp.__enter__.return_value = fake_resp
        fake_resp.read.return_value = b'{"keys":[{"kid":"k1"}]}'
        with patch("urllib.request.urlopen", return_value=fake_resp) as mock_open:
            d1 = sso_mod._fetch_o365_jwks("11111111-1111-1111-1111-111111111111")
            d2 = sso_mod._fetch_o365_jwks("11111111-1111-1111-1111-111111111111")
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

        with patch.object(sso_mod, "_fetch_o365_jwks", side_effect=_fake_fetch):
            with self.assertRaises(ValueError):
                sso_mod._verify_rs256_id_token(token, cfg, "nonce")
        self.assertEqual(calls, [False, True])


if __name__ == "__main__":
    unittest.main()
