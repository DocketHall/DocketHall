# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Round 28 security hardening regression tests."""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import sys
import unittest
import zipfile
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT / "api") not in sys.path:
    sys.path.insert(0, str(ROOT / "api"))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

try:
    import fastapi  # noqa: F401
    import psycopg  # noqa: F401
    from fastapi import HTTPException
    from pydantic import ValidationError

    _HAS_API_DEPS = True
except Exception:
    HTTPException = Exception  # type: ignore[assignment,misc]
    ValidationError = Exception  # type: ignore[assignment,misc]
    _HAS_API_DEPS = False


class TestRound28SecurityStaticTests(unittest.TestCase):
    def test_swarm_and_deploy_provision_random_admin_initial_password(self) -> None:
        stack = (ROOT / "docker-stack.yml").read_text(encoding="utf-8")
        self.assertIn("ADMIN_INITIAL_PASSWORD_FILE: /run/secrets/admin_initial_password", stack)
        self.assertIn("admin_initial_password:", stack)

        deploy = (ROOT / "scripts" / "deploy.sh").read_text(encoding="utf-8")
        self.assertIn("admin_initial_password", deploy)
        self.assertIn("initial 'admin' password", deploy)

    def test_vps_installer_enforces_swarm_port_firewall_and_gpg_keyring(self) -> None:
        install = (ROOT / "scripts" / "install-vps.sh").read_text(encoding="utf-8")
        self.assertIn("dockethall-firewall.service", install)
        self.assertIn("DOCKER-USER", install)
        self.assertIn("WARNING: DOMAIN is not set", install)
        self.assertIn("/etc/civicdesk/gnupg", install)
        self.assertIn("CIVICDESK_VERIFY_GIT_SIG", install)

        upgrade = (ROOT / "scripts" / "upgrade.sh").read_text(encoding="utf-8")
        self.assertIn("use_installed_release_key", upgrade)
        release_tag = (ROOT / "scripts" / "release-tag.sh").read_text(encoding="utf-8")
        self.assertIn("${RELEASE_GNUPGHOME:-/etc/civicdesk/gnupg}", release_tag)

    def test_updates_status_write_uses_o_nofollow(self) -> None:
        updates_src = (ROOT / "api" / "app" / "updates.py").read_text(encoding="utf-8")
        self.assertIn("O_NOFOLLOW", updates_src)

    def test_nginx_gates_internal_assets_and_rate_limits_public_routes(self) -> None:
        rl_inc = (ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8")
        prod = (ROOT / "web" / "nginx.conf").read_text(encoding="utf-8").replace(
            "include /etc/nginx/nginx_rate_limits.conf;", rl_inc
        )
        demo = (ROOT / "web" / "nginx.demo.conf").read_text(encoding="utf-8").replace(
            "include /etc/nginx/nginx_rate_limits.conf;", rl_inc
        )

        for name, cfg in (("web/nginx.conf", prod), ("web/nginx.demo.conf", demo)):
            self.assertIn("location ^~ /assets/app/", cfg, f"{name} missing /assets/app/ location")
            app_idx = cfg.index("location ^~ /assets/app/")
            pub_idx = cfg.index("location ^~ /assets/ {")
            self.assertLess(app_idx, pub_idx, f"{name} must place /assets/app/ before /assets/")
            block = cfg[app_idx : app_idx + 250]
            self.assertIn("auth_request /_auth;", block, f"{name} /assets/app/ missing auth_request")

            for endpoint in (
                "permits/public/lookup",
                "public/search",
                "public/transparency",
                "public/performance",
                "utilities/accounts/apply",
                "complaints/documents/[0-9]+/download",
            ):
                self.assertIn(endpoint, cfg, f"{name} missing rate-limit entry for {endpoint}")

        vite_cfg = (ROOT / "web" / "vite.config.js").read_text(encoding="utf-8")
        self.assertIn("assets/app/", vite_cfg)


@unittest.skipUnless(_HAS_API_DEPS, "API dependencies (fastapi/psycopg/pydantic) not installed in host Python")
class TestRound28SecurityRuntimeTests(unittest.TestCase):
    def test_platform_signing_key_uses_random_fallback_even_with_support_pw(self) -> None:
        from app import auth

        with mock.patch.dict(
            os.environ,
            {"SESSION_SECRET": "", "PLATFORM_SUPPORT_PASSWORD": "weak-password"},
            clear=False,
        ):
            key = auth._platform_signing_key()
            expected = hashlib.sha256(
                f"dockethall-platform-support:{auth._PROCESS_FALLBACK_SIGNING_SECRET}:weak-password".encode("utf-8")
            ).digest()
            static_pw_only = hashlib.sha256(b"dockethall-platform-support::weak-password").digest()
            self.assertEqual(key, expected)
            self.assertNotEqual(key, static_pw_only)
            self.assertGreaterEqual(len(key), 32)

    def test_offsite_s3_endpoint_requires_https_by_default(self) -> None:
        import socket
        from app.backup.offsite_and_demo import _validate_s3_endpoint

        public_addr = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        with (
            mock.patch.dict(os.environ, {"ALLOW_PRIVATE_S3_ENDPOINT": "false"}, clear=False),
            mock.patch("app.external_search.socket.getaddrinfo", return_value=public_addr),
        ):
            with self.assertRaises(ValueError):
                _validate_s3_endpoint("http://s3.example.com", require_https=True)

            res = _validate_s3_endpoint("https://s3.example.com", require_https=True)
            self.assertEqual(res, "https://s3.example.com")

    def test_backup_zip_includes_table_checksums_and_supports_excluding_users(self) -> None:
        from app.backup.archive import _build_backup_zip

        fake_conn = mock.MagicMock()
        fake_pool = mock.MagicMock()
        fake_pool.connection.return_value.__enter__.return_value = fake_conn

        with (
            mock.patch("app.backup.archive.pool", fake_pool),
            mock.patch("app.backup.archive._fetch_table", return_value=[]),
            mock.patch("app.backup.archive._storage", return_value=mock.MagicMock()),
            mock.patch("app.backup.archive._bucket", return_value="test-bucket"),
        ):
            zip_no_users = _build_backup_zip(include_users=False, exported_by="admin")
            try:
                with zipfile.ZipFile(zip_no_users, "r") as zf:
                    names = set(zf.namelist())
                    self.assertNotIn("data/users.json", names)
                    manifest = json.loads(zf.read("manifest.json"))
                    self.assertIn("table_checksums", manifest)
                    self.assertFalse(manifest["includes_users"])
            finally:
                if os.path.exists(zip_no_users):
                    os.unlink(zip_no_users)

            zip_with_users = _build_backup_zip(include_users=True, exported_by="admin")
            try:
                with zipfile.ZipFile(zip_with_users, "r") as zf:
                    names = set(zf.namelist())
                    self.assertIn("data/users.json", names)
                    manifest = json.loads(zf.read("manifest.json"))
                    self.assertIn("data/users.json", manifest["table_checksums"])
                    self.assertTrue(manifest["includes_users"])
                    readme = zf.read("README.txt").decode("utf-8")
                    self.assertIn("SECURITY WARNING", readme)
            finally:
                if os.path.exists(zip_with_users):
                    os.unlink(zip_with_users)

    def test_ai_confirm_token_rejects_tampering_and_cross_user_replay(self) -> None:
        from app.ai_assistant.routes import (
            AiPendingActionIn,
            _execute_confirmed_actions,
            _sign_pending_action,
            _verify_pending_action,
        )

        alice = {"id": 10, "username": "alice", "role": "admin"}
        bob = {"id": 11, "username": "bob", "role": "admin"}
        args = {"title": "Approve agenda"}
        tok = _sign_pending_action("create_todo", args, alice)

        self.assertTrue(_verify_pending_action("create_todo", args, tok, alice))
        self.assertFalse(_verify_pending_action("create_todo", {"title": "Tampered"}, tok, alice))
        self.assertFalse(_verify_pending_action("delete_todo", args, tok, alice))
        self.assertFalse(_verify_pending_action("create_todo", args, tok, bob))
        self.assertFalse(_verify_pending_action("create_todo", args, "0.deadbeef", alice))

        with self.assertRaises(HTTPException) as ctx:
            _execute_confirmed_actions(
                [AiPendingActionIn(tool="create_todo", args={"title": "Tampered"}, confirm_token=tok)],
                alice,
            )
        self.assertEqual(ctx.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
