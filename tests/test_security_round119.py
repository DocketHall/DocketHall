# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.

"""Regression tests for Round 119 security hardening and audit verification."""

from __future__ import annotations

import ast
from pathlib import Path
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
ENFORCEMENT_PY = REPO_ROOT / "api" / "app" / "complaints" / "enforcement.py"
WEBHOOKS_PY = REPO_ROOT / "api" / "app" / "webhooks.py"
STRIPE_PY = REPO_ROOT / "api" / "app" / "payments" / "stripe_routes.py"
BLOG_PUBLIC_PY = REPO_ROOT / "api" / "app" / "blog" / "public.py"
BLOG_ROUTES_PY = REPO_ROOT / "api" / "app" / "blog" / "routes.py"


def _func_source(path: Path, func_name: str) -> str:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            seg = ast.get_source_segment(src, node)
            if seg is not None:
                return seg
    raise AssertionError(f"Function {func_name} not found in {path}")


class TestSecurityRound119(unittest.TestCase):
    def test_post_complaint_message_locks_row_rejects_terminal_and_caps_messages(self):
        src = ENFORCEMENT_PY.read_text(encoding="utf-8")
        self.assertIn("MAX_PUBLIC_COMPLAINT_MESSAGES = 50", src)
        self.assertIn('_TERMINAL_COMPLAINT_STATUSES = frozenset({"resolved", "dismissed"})', src)

        fn = _func_source(ENFORCEMENT_PY, "post_complaint_message")
        self.assertIn("with pool.connection() as conn, conn.transaction():", fn)
        self.assertIn("SELECT {} FROM complaints WHERE id = %s FOR UPDATE", fn)
        self.assertIn("_TERMINAL_COMPLAINT_STATUSES", fn)
        self.assertIn("status_code=409", fn)
        self.assertIn("SELECT COUNT(*) FROM complaint_messages WHERE complaint_id = %s", fn)
        self.assertIn("MAX_PUBLIC_COMPLAINT_MESSAGES", fn)
        self.assertIn("status_code=429", fn)

        # Verify row lock and cap check happen before inserting the message
        lock_idx = fn.index("SELECT {} FROM complaints WHERE id = %s FOR UPDATE")
        cap_idx = fn.index("SELECT COUNT(*) FROM complaint_messages WHERE complaint_id = %s")
        ins_idx = fn.index("INSERT INTO complaint_messages")
        self.assertLess(lock_idx, cap_idx)
        self.assertLess(cap_idx, ins_idx)

        # Outbound emails must remain outside the DB transaction block
        email_idx = fn.index("send_direct_email(")
        self.assertLess(ins_idx, email_idx)

    def test_webhooks_ssrf_and_reauth_invariants(self):
        src = WEBHOOKS_PY.read_text(encoding="utf-8")
        self.assertIn("validate_public_url", src)
        self.assertIn("max_redirects=0", src)
        self.assertIn("_MAX_WEBHOOKS_PER_TENANT = 25", src)
        self.assertIn("require_infra_admin", src)
        self.assertIn("require_recent_reauth", src)

    def test_stripe_webhook_bounds_and_replay_protection(self):
        src = STRIPE_PY.read_text(encoding="utf-8")
        self.assertIn("MAX_STRIPE_WEBHOOK_BYTES", src)
        self.assertIn("_claim_stripe_session", src)
        self.assertIn("FOR UPDATE", src)
        self.assertIn("hmac.compare_digest", src)

    def test_blog_public_card_gate_and_strict_image_strip(self):
        pub_src = BLOG_PUBLIC_PY.read_text(encoding="utf-8")
        self.assertIn('require_public_card_enabled("blog")', pub_src)
        self.assertIn("detect_safe_image_type", pub_src)
        routes_src = BLOG_ROUTES_PY.read_text(encoding="utf-8")
        self.assertIn("strip_image_metadata(", routes_src)


if __name__ == "__main__":
    unittest.main()
