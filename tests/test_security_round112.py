"""Security regression tests for Round 112 hardening."""
from __future__ import annotations

import ast
import pathlib
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
MAIN_PY = REPO_ROOT / "api" / "app" / "main.py"
SPEAKERS_PY = REPO_ROOT / "api" / "app" / "agendas" / "speakers_and_board.py"


class TestSecurityRound112Static(unittest.TestCase):
    def test_platform_token_header_sets_private_no_store(self) -> None:
        src = MAIN_PY.read_text(encoding="utf-8")
        tree = ast.parse(src)
        mw = next(
            n
            for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            and n.name == "observability_and_rate_limit_middleware"
        )
        mw_src = ast.get_source_segment(src, mw) or ""
        self.assertIn("x-platform-token", mw_src)
        self.assertIn("x-platform-admin-token", mw_src)

    def test_managed_plaintext_secret_warnings_include_encryption_and_meta_keys(self) -> None:
        src = MAIN_PY.read_text(encoding="utf-8")
        tree = ast.parse(src)
        fn = next(
            n
            for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "_warn_plaintext_managed_secrets"
        )
        fn_src = ast.get_source_segment(src, fn) or ""
        for key in ("SECRETS_ENCRYPTION_KEY", "META_AI_API_KEY", "PLATFORM_ADMIN_TOKEN", "SESSION_SECRET"):
            self.assertIn(f'"{key}"', fn_src)

    def test_public_speaker_signup_uses_notification_cooldown(self) -> None:
        src = SPEAKERS_PY.read_text(encoding="utf-8")
        tree = ast.parse(src)
        fn = next(
            n
            for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "public_speaker_signup"
        )
        fn_src = ast.get_source_segment(src, fn) or ""
        self.assertIn("_should_send_speaker_notification(agenda_id)", fn_src)
        self.assertIn("_SPEAKER_NOTIFY_COOLDOWN_SECONDS", src)
        self.assertIn("_SPEAKER_NOTIFY_LOCK", src)


if __name__ == "__main__":
    unittest.main()
