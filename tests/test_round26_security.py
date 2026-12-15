# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""Round 26 security hardening regression tests."""

from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT / "api") not in sys.path:
    sys.path.insert(0, str(ROOT / "api"))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import security_guard
from app.rate_limit import LoginAttemptTracker, match_rate_limit_rule

try:
    import fastapi  # noqa: F401
    import psycopg  # noqa: F401
    from pydantic import ValidationError

    _HAS_API_DEPS = True
except Exception:
    ValidationError = Exception  # type: ignore[assignment,misc]
    _HAS_API_DEPS = False


class TestRound26SecurityStaticTests(unittest.TestCase):
    def test_change_password_rate_limited(self) -> None:
        rule = match_rate_limit_rule("POST", "/api/change-password")
        self.assertIsNotNone(rule)
        prefix, limit, window = rule
        self.assertEqual(prefix, "/api/change-password")
        self.assertLessEqual(limit, 15)
        self.assertGreaterEqual(window, 60)

    def test_change_password_uses_login_tracker_lockout(self) -> None:
        auth_src = (ROOT / "api" / "app" / "auth.py").read_text(encoding="utf-8")
        idx = auth_src.index("def change_password(")
        fn_body = auth_src[idx : idx + 2200]
        self.assertIn("login_tracker.is_locked(", fn_body)
        self.assertIn("login_tracker.record_failure(", fn_body)
        self.assertIn("login_tracker.clear(", fn_body)


    def test_nginx_configs_rate_limit_change_password_and_public_record_downloads(self) -> None:
        rl_inc = (ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8")
        for rel in ("web/nginx.conf", "web/nginx.demo.conf"):
            cfg = (ROOT / rel).read_text(encoding="utf-8").replace(
                "include /etc/nginx/nginx_rate_limits.conf;", rl_inc
            )
            self.assertIn("change-password", cfg, f"{rel} missing /api/change-password rate limit")
            self.assertIn(
                "records/public/files/[0-9]+/download",
                cfg,
                f"{rel} missing public record file download rate limit",
            )

    def test_security_guard_detects_unbounded_model_in_any_module(self) -> None:
        sample = "from pydantic import BaseModel\n\nclass DemoIn(BaseModel):\n    name: str\n    tags: list[str] = []\n"
        with tempfile.TemporaryDirectory(dir=ROOT / "api" / "app") as tmp:
            p = pathlib.Path(tmp) / "unlisted_module.py"
            p.write_text(sample, encoding="utf-8")
            findings = security_guard.check_file(p)
        self.assertTrue(any("DemoIn.name" in f for f in findings))
        self.assertTrue(any("DemoIn.tags" in f for f in findings))

    def test_security_guard_detects_unvalidated_location_href(self) -> None:
        bad_jsx = "export function pay(res) {\n  window.location.href = res.checkout_url;\n}\n"
        good_jsx = (
            "import { safeHttpUrl } from './safeUrl.js';\n"
            "export function pay(res) {\n"
            "  const safeUrl = safeHttpUrl(res?.checkout_url);\n"
            "  if (safeUrl) window.location.href = safeUrl;\n"
            "}\n"
        )
        with tempfile.TemporaryDirectory(dir=ROOT / "web" / "src") as tmp:
            bad_p = pathlib.Path(tmp) / "BadPay.jsx"
            good_p = pathlib.Path(tmp) / "GoodPay.jsx"
            bad_p.write_text(bad_jsx, encoding="utf-8")
            good_p.write_text(good_jsx, encoding="utf-8")
            bad_findings = security_guard.check_frontend_file(bad_p)
            good_findings = security_guard.check_frontend_file(good_p)
        self.assertTrue(any("unvalidated location.href assignment" in f for f in bad_findings))
        self.assertEqual(good_findings, [])

    def test_security_guard_passes_repo(self) -> None:
        self.assertEqual(security_guard.main(), 0)


@unittest.skipUnless(_HAS_API_DEPS, "API dependencies (fastapi/psycopg/pydantic) not installed in host Python")
class TestRound26SecurityRuntimeTests(unittest.TestCase):
    def test_login_tracker_locks_after_repeated_failures(self) -> None:
        tracker = LoginAttemptTracker(max_failures=3, account_max_failures=10, lockout_sec=60)
        self.assertEqual(tracker.is_locked("alice", "1.2.3.4"), 0)
        tracker.record_failure("alice", "1.2.3.4")
        tracker.record_failure("alice", "1.2.3.4")
        self.assertEqual(tracker.is_locked("alice", "1.2.3.4"), 0)
        tracker.record_failure("alice", "1.2.3.4")
        self.assertGreater(tracker.is_locked("alice", "1.2.3.4"), 0)
        tracker.clear("alice", "1.2.3.4")
        self.assertEqual(tracker.is_locked("alice", "1.2.3.4"), 0)

    def test_notifications_models_enforce_bounds(self) -> None:
        from app.notifications import ResolveManyIn, ResolveOneIn

        with self.assertRaises(ValidationError):
            ResolveOneIn(item_key="x" * 121)
        with self.assertRaises(ValidationError):
            ResolveManyIn(item_keys=["x" * 121])
        with self.assertRaises(ValidationError):
            ResolveManyIn(item_keys=["k"] * 201)
        ok = ResolveManyIn(item_keys=["permit-pay-1", "foia-2"])
        self.assertEqual(len(ok.item_keys), 2)

    def test_public_comment_and_minutes_models_enforce_bounds(self) -> None:
        from app.agendas.packets_and_comments import PublicCommentIn, SendMinutesForApprovalIn

        with self.assertRaises(ValidationError):
            PublicCommentIn(author_name="a" * 201, body="Valid comment")
        with self.assertRaises(ValidationError):
            SendMinutesForApprovalIn(target_agenda_id=2, title="t" * 301)


if __name__ == "__main__":
    unittest.main()
