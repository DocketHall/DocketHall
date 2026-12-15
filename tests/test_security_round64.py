"""Regression tests for Round 64 security hardening fixes."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class SecurityRound64Tests(unittest.TestCase):
    def test_auth_totp_setup_and_password_reset_guards(self):
        src = (ROOT / "api" / "app" / "auth.py").read_text(encoding="utf-8")
        self.assertIn("SELECT COALESCE(totp_enabled, FALSE) FROM users WHERE id = %s FOR UPDATE", src)
        self.assertIn("TOTP 2FA is already enabled. Disable it first before reconfiguring.", src)
        self.assertIn("if body.new_password.strip().lower() == uname.lower():", src)

    def test_rate_limit_login_lockout_state_cleanup_uses_updated_at(self):
        src = (ROOT / "api" / "app" / "rate_limit.py").read_text(encoding="utf-8")
        self.assertIn("updated_at   DOUBLE PRECISION NOT NULL DEFAULT 0", src)
        self.assertIn("DELETE FROM public.login_lockout_state WHERE locked_until < %s AND updated_at < %s", src)
        self.assertIn("updated_at = EXCLUDED.updated_at", src)

    def test_gallery_and_docs_unique_violation_and_sql_composition(self):
        gallery_src = (ROOT / "api" / "app" / "gallery.py").read_text(encoding="utf-8")
        docs_src = (ROOT / "api" / "app" / "docs.py").read_text(encoding="utf-8")

        self.assertIn("except UniqueViolation:", gallery_src)
        self.assertNotIn("RETURNING {_ALBUM_COLS}", gallery_src)
        self.assertNotIn("RETURNING {_PHOTO_COLS}", gallery_src)
        self.assertNotIn("SELECT {_ALBUM_COLS}", gallery_src)
        self.assertNotIn("SELECT {_PHOTO_COLS}", gallery_src)

        self.assertEqual(docs_src.count("except UniqueViolation as exc:"), 2)

    def test_calendar_programs_waitlist_cap(self):
        src = (ROOT / "api" / "app" / "calendar_programs.py").read_text(encoding="utf-8")
        self.assertIn("waitlist_cap = max(50, capacity * 2)", src)
        self.assertIn("Program waitlist is full", src)
