# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.

"""Regression tests for Round 123 security hardening and core infrastructure audit."""

from __future__ import annotations

import ast
from pathlib import Path
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
BULK_WORKERS_PY = REPO_ROOT / "api" / "app" / "codification" / "bulk_workers.py"
COMPLIANCE_PY = REPO_ROOT / "api" / "app" / "permits" / "compliance.py"
RATE_LIMIT_PY = REPO_ROOT / "api" / "app" / "rate_limit.py"
INTEGRATIONS_PY = REPO_ROOT / "api" / "app" / "integrations.py"
SSO_PY = REPO_ROOT / "api" / "app" / "sso.py"


def _func_source(path: Path, func_name: str) -> str:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            seg = ast.get_source_segment(src, node)
            if seg is not None:
                return seg
    raise AssertionError(f"Function {func_name} not found in {path}")


class TestSecurityRound123(unittest.TestCase):
    def test_bulk_reextract_caps_pdf_sections(self):
        src = BULK_WORKERS_PY.read_text(encoding="utf-8")
        self.assertIn("MAX_BULK_REEXTRACT_SECTIONS = 50", src)

        worker_fn = _func_source(BULK_WORKERS_PY, "_bulk_section_action_worker")
        self.assertIn("MAX_BULK_REEXTRACT_SECTIONS", worker_fn)
        self.assertIn("raise ValueError(", worker_fn)

        cap_idx = worker_fn.index("MAX_BULK_REEXTRACT_SECTIONS")
        loop_idx = worker_fn.index("for row in rows:")
        self.assertLess(cap_idx, loop_idx)

        route_fn = _func_source(BULK_WORKERS_PY, "bulk_section_action")
        self.assertIn("except ValueError as exc:", route_fn)
        self.assertIn("status_code=400", route_fn)

    def test_compliance_certificate_uses_tenant_base_url(self):
        fn = _func_source(COMPLIANCE_PY, "get_compliance_certificate_pdf")
        self.assertIn("resolve_tenant_base_url", fn)
        self.assertNotIn("APP_BASE_URL", fn)

    def test_core_rate_limit_smtp_and_sso_invariants(self):
        rl_src = RATE_LIMIT_PY.read_text(encoding="utf-8")
        self.assertIn('path.startswith("/api/agendas/public/") and path.endswith("/speakers")', rl_src)
        self.assertIn("MAX_KEYS = 10000", rl_src)

        integ_src = INTEGRATIONS_PY.read_text(encoding="utf-8")
        self.assertIn("class _PinnedSMTP(", integ_src)
        self.assertIn("class _PinnedSMTP_SSL(", integ_src)
        self.assertIn("_resolve_smtp_target(", integ_src)

        sso_src = SSO_PY.read_text(encoding="utf-8")
        self.assertIn('header.get("alg") != "RS256"', sso_src)
        self.assertIn("code_challenge_method", sso_src)
        self.assertIn("xms_edov", sso_src)
        self.assertIn("totp_required", sso_src)


if __name__ == "__main__":
    unittest.main()
