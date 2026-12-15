"""Tests verifying rate-limit parity between FastAPI routes, rate_limit.py, and Nginx."""

from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
API_ROOT = ROOT / "api"

try:
    import fastapi  # noqa: F401
    import psycopg  # noqa: F401
    _HAS_API_DEPS = True
except ImportError:
    _HAS_API_DEPS = False


def _load_nginx_rate_limit_patterns() -> list[tuple[str, str]]:
    """Return (match_type, pattern) pairs from web/nginx_rate_limits.conf."""
    text = (ROOT / "web" / "nginx_rate_limits.conf").read_text(encoding="utf-8")
    patterns: list[tuple[str, str]] = []
    for line in text.splitlines():
        m_exact = re.match(r"^\s*location\s*=\s*(\S+)\s*\{", line)
        if m_exact:
            patterns.append(("exact", m_exact.group(1)))
            continue
        m_regex = re.match(r"^\s*location\s*~\s*(\S+)\s*\{", line)
        if m_regex:
            patterns.append(("regex", m_regex.group(1)))
    return patterns


def _nginx_matches(patterns: list[tuple[str, str]], path: str) -> bool:
    for kind, pat in patterns:
        if kind == "exact" and path == pat:
            return True
        if kind == "regex" and re.search(pat, path):
            return True
    return False


# Unauthenticated mutating endpoints intentionally exempt from public_api/login rate-limit parity:
# - /api/payments/webhook & /api/utilities/mail-webhook: signed server-to-server webhooks
# - /api/logout: clears caller's own session cookie
_PARITY_EXEMPT_PATHS = {
    "/api/payments/webhook",
    "/api/utilities/mail-webhook",
    "/api/logout",
}


class TestRateLimitParity(unittest.TestCase):
    def test_nginx_configs_include_shared_rate_limits(self) -> None:
        shared = ROOT / "web" / "nginx_rate_limits.conf"
        self.assertTrue(shared.is_file())
        shared_text = shared.read_text(encoding="utf-8")
        self.assertIn("limit_req zone=", shared_text)
        for name in ("nginx.conf", "nginx.demo.conf"):
            cfg = (ROOT / "web" / name).read_text(encoding="utf-8")
            self.assertIn("include /etc/nginx/nginx_rate_limits.conf;", cfg)

    @unittest.skipUnless(_HAS_API_DEPS, "API dependencies not installed in host Python")
    def test_public_mutating_routes_covered_by_rate_limit_and_nginx(self) -> None:
        if str(API_ROOT) not in sys.path:
            sys.path.insert(0, str(API_ROOT))
        from fastapi.routing import APIRoute
        from app.main import app
        from app.rate_limit import match_rate_limit_rule

        nginx_patterns = _load_nginx_rate_limit_patterns()
        self.assertGreater(len(nginx_patterns), 0)

        for route in app.routes:
            if not isinstance(route, APIRoute):
                continue
            mut_methods = sorted(m for m in (route.methods or set()) if m in ("POST", "PUT", "PATCH", "DELETE"))
            if not mut_methods:
                continue
            if route.path in _PARITY_EXEMPT_PATHS:
                continue

            # Identify unauthenticated/public mutating endpoints:
            # no user/auth dependency in dependant tree, or explicit /public/ path without staff auth
            dep_names = {
                getattr(d.call, "__name__", "")
                for d in route.dependant.dependencies
            }
            has_auth_dep = any(
                k in name
                for name in dep_names
                for k in ("require_", "get_current_user", "get_staff_user", "get_council_or_staff_user")
                if name != "require_public_card_enabled"
            )
            if has_auth_dep:
                continue

            sample_path = re.sub(r"\{[^}]+\}", "123", route.path)
            for method in mut_methods:
                self.assertIsNotNone(
                    match_rate_limit_rule(method, sample_path),
                    f"Unauthenticated mutating route {method} {route.path} missing from api/app/rate_limit.py",
                )
                self.assertTrue(
                    _nginx_matches(nginx_patterns, sample_path),
                    f"Unauthenticated mutating route {method} {route.path} missing from web/nginx_rate_limits.conf",
                )


if __name__ == "__main__":
    unittest.main()
