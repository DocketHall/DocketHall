# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Round 30 security hardening regression tests."""

from __future__ import annotations

import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT / "api") not in sys.path:
    sys.path.insert(0, str(ROOT / "api"))


def _func_block(src: str, def_prefix: str, length: int = 350) -> str:
    idx = src.index(def_prefix)
    return src[idx : idx + length]


class TestRound30SecurityStaticTests(unittest.TestCase):
    """Static guards verifying Round 30 fixes remain in place."""

    def test_ai_confirm_tokens_have_15m_ttl_and_single_use_jti(self) -> None:
        src = (ROOT / "api" / "app" / "ai_assistant" / "routes.py").read_text(encoding="utf-8")
        self.assertIn("_AI_CONFIRM_TTL_SEC = 900", src)
        self.assertIn("ai_consumed_confirm_tokens", src)
        self.assertIn("ON CONFLICT (jti) DO NOTHING RETURNING jti", src)
        self.assertIn("Duplicate confirmation token in request.", src)

    def test_seaweedfs_requires_s3_auth_and_loopback_filer(self) -> None:
        stack = (ROOT / "docker-stack.yml").read_text(encoding="utf-8")
        self.assertIn("chrislusf/seaweedfs:3.79", stack)
        self.assertIn("S3_ACCESS_KEY_FILE: /run/secrets/s3_access_key", stack)
        self.assertIn("S3_SECRET_KEY_FILE: /run/secrets/s3_secret_key", stack)
        self.assertIn("-s3.config=/run/secrets/seaweedfs_s3_config", stack)
        self.assertIn("-filer.exposeDirectoryData=false", stack)
        self.assertIn("seaweedfs_s3_config:", stack)

        deploy = (ROOT / "scripts" / "deploy.sh").read_text(encoding="utf-8")
        self.assertIn("s3_access_key", deploy)
        self.assertIn("s3_secret_key", deploy)
        self.assertIn("seaweedfs_s3_config", deploy)

    def test_public_ai_enforces_notice_schedule_and_portal_cards(self) -> None:
        agendas = (ROOT / "api" / "app" / "ai_assistant" / "exec_agendas_cms.py").read_text(
            encoding="utf-8"
        )
        list_notices_block = _func_block(agendas, 'if name == "list_notices":', 700)
        self.assertIn("is_published = TRUE AND publish_at <= now()", list_notices_block)
        self.assertIn("AND (expires_at IS NULL OR expires_at >= {CITY_TODAY_SQL})", list_notices_block)

        search_rec = (ROOT / "api" / "app" / "ai_assistant" / "exec_search_records.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("is_published = TRUE AND publish_at <= now()", search_rec)
        self.assertIn("AND (expires_at IS NULL OR expires_at >= {CITY_TODAY_SQL})", search_rec)
        self.assertIn("is_public_card_enabled", search_rec)

        helpers = (ROOT / "api" / "app" / "ai_assistant" / "tool_helpers.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("_PUBLIC_TOOL_CARDS", helpers)
        self.assertIn("is_public_card_enabled(card_id)", helpers)

    def test_document_upload_routes_validate_extensions_and_magic_bytes(self) -> None:
        complaints = (ROOT / "api" / "app" / "complaints" / "enforcement.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("validate_document_upload(", complaints)

        permits = (ROOT / "api" / "app" / "permits" / "documents.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(permits.count("validate_document_upload("), 2)
        self.assertIn("ALLOWED_PERMIT_DOCUMENT_EXTS", permits)

    def test_installer_and_deploy_script_hardening(self) -> None:
        installer = (ROOT / "scripts" / "install-vps.sh").read_text(encoding="utf-8")
        self.assertIn("^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$", installer)
        self.assertIn("write_env_file()", installer)
        self.assertIn("umask 077", installer)
        self.assertIn("install -m 600 /dev/null", installer)
        self.assertIn("printf '%s=%q\\n'", installer)
        self.assertIn("write_env_file /etc/civicdesk/upgrade.env", installer)
        self.assertIn("write_env_file /etc/civicdesk/backup.env", installer)

        deploy = (ROOT / "scripts" / "deploy.sh").read_text(encoding="utf-8")
        self.assertNotIn("echo \"    initial 'admin' password (save this): ${GENERATED_ADMIN_PW}\"", deploy)
        self.assertIn("install -m 600 /dev/null \"$ADMIN_PW_OUT\"", deploy)

    def test_demo_mode_guards_on_destructive_and_cms_endpoints(self) -> None:
        checks = [
            (
                ROOT / "api" / "app" / "complaints" / "enforcement.py",
                ["def delete_complaint("],
            ),
            (
                ROOT / "api" / "app" / "permits" / "documents.py",
                ["def delete_permit_document("],
            ),
            (
                ROOT / "api" / "app" / "pages.py",
                [
                    "def create_page(",
                    "def update_page(",
                    "def delete_page(",
                    "def create_quick_link(",
                    "def update_quick_link(",
                    "def delete_quick_link(",
                ],
            ),
            (
                ROOT / "api" / "app" / "calendar_mod.py",
                [
                    "def create_facility(",
                    "def update_facility(",
                    "def delete_facility(",
                    "def delete_reservation(",
                    "def create_calendar_event(",
                    "def update_calendar_event(",
                    "def delete_calendar_event(",
                ],
            ),
            (
                ROOT / "api" / "app" / "directory.py",
                [
                    "def delete_contact(",
                    "def delete_faq(",
                    "def delete_resource(",
                    "def delete_board_member(",
                    "def delete_location(",
                ],
            ),
        ]
        for path, funcs in checks:
            src = path.read_text(encoding="utf-8")
            for fn in funcs:
                self.assertIn(
                    "require_not_demo_mode(",
                    _func_block(src, fn),
                    f"Missing require_not_demo_mode in {path.name}:{fn}",
                )

    def test_public_visibility_predicates_for_forms_and_transparency(self) -> None:
        search_rec = (ROOT / "api" / "app" / "ai_assistant" / "exec_search_records.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("is_public = TRUE AND (closes_at IS NULL OR closes_at >= {CITY_TODAY_SQL})", search_rec)

        search_mod = (ROOT / "api" / "app" / "search.py").read_text(encoding="utf-8")
        self.assertIn(
            "NOT (auto_unpublish_on_expire = TRUE AND expiration_date <> '' AND expiration_date < {CITY_TODAY_SQL}::text)",
            search_mod,
        )


try:
    import fastapi  # noqa: F401
    import psycopg  # noqa: F401
    from fastapi import HTTPException

    _HAS_API_DEPS = True
except Exception:
    HTTPException = Exception  # type: ignore[assignment,misc]
    _HAS_API_DEPS = False


@unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
class TestRound30SecurityRuntimeTests(unittest.TestCase):
    """Runtime unit tests for Round 30 security controls."""

    def test_validate_document_upload_allows_valid_types_and_rejects_spoofs(self) -> None:
        from app.storage import ALLOWED_PERMIT_DOCUMENT_EXTS, validate_document_upload

        self.assertEqual(
            validate_document_upload("site_plan.pdf", b"%PDF-1.7\n1 0 obj\n"),
            "application/pdf",
        )
        self.assertEqual(
            validate_document_upload("photo.png", b"\x89PNG\r\n\x1a\n\x00\x00"),
            "image/png",
        )
        self.assertEqual(
            validate_document_upload("photo.jpg", b"\xff\xd8\xff\xe0\x00\x10JFIF"),
            "image/jpeg",
        )
        self.assertEqual(
            validate_document_upload("anim.gif", b"GIF89a\x01\x00"),
            "image/gif",
        )
        self.assertEqual(
            validate_document_upload("photo.webp", b"RIFF\x24\x00\x00\x00WEBP"),
            "image/webp",
        )
        self.assertEqual(
            validate_document_upload("report.docx", b"PK\x03\x04\x14\x00\x00\x00"),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        self.assertEqual(
            validate_document_upload("legacy.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"),
            "application/msword",
        )
        self.assertEqual(
            validate_document_upload("notes.txt", b"Inspection passed on 2026-05-01.\n"),
            "text/plain",
        )
        self.assertEqual(
            validate_document_upload(
                "survey.dwg", b"AC1032\x00\x00", allowed_exts=ALLOWED_PERMIT_DOCUMENT_EXTS
            ),
            "application/acad",
        )
        self.assertEqual(
            validate_document_upload(
                "survey.dxf", b"0\nSECTION\n2\nHEADER\n", allowed_exts=ALLOWED_PERMIT_DOCUMENT_EXTS
            ),
            "application/dxf",
        )

        # Disallowed extensions
        for bad_name, payload in (
            ("xss.html", b"<html><body>hi</body></html>"),
            ("vector.svg", b"<svg xmlns='http://www.w3.org/2000/svg'></svg>"),
            ("payload.js", b"alert(1)"),
            ("run.sh", b"#!/bin/sh\nid\n"),
            ("survey.dwg", b"AC1032\x00\x00"),  # not allowed in default complaint set
        ):
            with self.assertRaises(HTTPException) as ctx:
                validate_document_upload(bad_name, payload)
            self.assertEqual(ctx.exception.status_code, 400, f"Expected 400 for {bad_name}")

        # Magic-byte mismatches & active HTML in text
        for spoof_name, payload in (
            ("fake.pdf", b"<html><script>alert(1)</script></html>"),
            ("fake.png", b"%PDF-1.7\n"),
            ("fake.docx", b"not a zip file"),
            ("fake.txt", b"<script>alert(1)</script>"),
            ("binary.txt", b"hello\x00world"),
        ):
            with self.assertRaises(HTTPException) as ctx:
                validate_document_upload(spoof_name, payload)
            self.assertEqual(ctx.exception.status_code, 400, f"Expected 400 for {spoof_name}")

    def test_ai_confirm_token_jti_format_and_replay_rejection(self) -> None:
        from app.ai_assistant.routes import (
            AiPendingActionIn,
            _consume_pending_action_tokens,
            _execute_confirmed_actions,
            _parse_and_verify_pending_action,
            _sign_pending_action,
            _verify_pending_action,
        )

        user = {"username": "clerk", "role": "staff"}
        args = {"title": "Post minutes"}
        tok1 = _sign_pending_action("create_todo", args, user)
        tok2 = _sign_pending_action("create_todo", args, user)

        parts1 = tok1.split(".")
        parts2 = tok2.split(".")
        self.assertEqual(len(parts1), 3)
        self.assertEqual(len(parts2), 3)
        self.assertNotEqual(parts1[1], parts2[1], "Each token must have a unique jti")

        self.assertTrue(_verify_pending_action("create_todo", args, tok1, user))
        parsed = _parse_and_verify_pending_action("create_todo", args, tok1, user)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed[1], parts1[1])

        # Legacy 2-part token must be rejected
        self.assertIsNone(_parse_and_verify_pending_action("create_todo", args, "9999999999.deadbeef", user))

        # Duplicate token inside a single request must be rejected with 409 before executing
        dup_actions = [
            AiPendingActionIn(tool="create_todo", args=args, confirm_token=tok1),
            AiPendingActionIn(tool="create_todo", args=args, confirm_token=tok1),
        ]
        with self.assertRaises(HTTPException) as ctx:
            _execute_confirmed_actions(dup_actions, user)
        self.assertEqual(ctx.exception.status_code, 409)

        # Replay detected by DB ON CONFLICT DO NOTHING returning no row raises 409
        fake_conn = mock.MagicMock()
        fake_conn.execute.return_value.fetchone.return_value = None
        fake_conn.transaction.return_value.__enter__.return_value = None
        fake_pool = mock.MagicMock()
        fake_pool.connection.return_value.__enter__.return_value = fake_conn

        with mock.patch("app.ai_assistant.routes.pool", fake_pool):
            with self.assertRaises(HTTPException) as ctx2:
                _consume_pending_action_tokens([parsed])
            self.assertEqual(ctx2.exception.status_code, 409)

    def test_public_ai_tool_blocked_when_portal_card_disabled(self) -> None:
        from app.ai_assistant.tool_helpers import _check_tool_access

        public_user = {"username": "public", "role": "public"}
        with mock.patch("app.ai_assistant.tool_helpers.is_public_card_enabled", return_value=False):
            err = _check_tool_access("list_notices", public_user)
            self.assertIsNotNone(err)
            assert err is not None
            self.assertIn("hidden on the public portal", err)

        with mock.patch("app.ai_assistant.tool_helpers.is_public_card_enabled", return_value=True):
            self.assertIsNone(_check_tool_access("list_notices", public_user))


if __name__ == "__main__":
    unittest.main()
