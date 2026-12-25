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

"""Rate limits."""

from __future__ import annotations

import pytest

import re
import sys
import unittest
import uuid
from types import SimpleNamespace

from app import rate_limit
from app.rate_limit import LoginAttemptTracker, match_rate_limit_rule
from app.tenancy import tenant_context

from tests.support.paths import REPO

ROOT = REPO

API_ROOT = ROOT / "api"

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
# - /api/notifications/resolve*: inline-authenticated via _require_user(request)
_PARITY_EXEMPT_PATHS = {
    "/api/payments/webhook",
    "/api/utilities/mail-webhook",
    "/api/logout",
    "/api/notifications/resolve",
    "/api/notifications/resolve-all",
}

REPO = REPO


def test_rate_limiting_and_login_brute_force_protection(anon_client, monkeypatch):
    """Rate limiter and login brute-force tracker return 429 with Retry-After when enabled."""
    from app import rate_limit

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    rate_limit.rate_limiter.reset()
    rate_limit.login_tracker.reset()

    try:
        # 1. Trigger login brute-force lockout after 8 failed attempts
        uname = f"locktest_{uuid.uuid4().hex[:6]}"
        for _ in range(8):
            r = anon_client.post("/api/login", json={"username": uname, "password": "wrong"})
            assert r.status_code == 401
        locked = anon_client.post("/api/login", json={"username": uname, "password": "wrong"})
        assert locked.status_code == 429
        assert int(locked.headers.get("Retry-After", "0")) >= 1

        # 2. Trigger public endpoint sliding-window rate limit (password-reset limit is 5 / 300s)
        rate_limit.rate_limiter.reset()
        for _ in range(5):
            r = anon_client.post("/api/password-reset", json={"email": "nobody@example.com"})
            assert r.status_code in (200, 400, 404)
        throttled = anon_client.post("/api/password-reset", json={"email": "nobody@example.com"})
        assert throttled.status_code == 429
    finally:
        rate_limit.rate_limiter.reset()
        rate_limit.login_tracker.reset()


def test_public_confirm_email_rate_limit_is_tenant_scoped(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "1")
    rate_limit.rate_limiter.reset()
    email = f"resident-{uuid.uuid4().hex[:8]}@example.com"

    with tenant_context("alpha", "tenant_alpha"):
        assert rate_limit.check_public_confirm_email_rate_limit(email) is True
        assert rate_limit.check_public_confirm_email_rate_limit(email) is True
        assert rate_limit.check_public_confirm_email_rate_limit(email) is True
        assert rate_limit.check_public_confirm_email_rate_limit(email) is False

    # Same email on another tenant must retain its own quota
    with tenant_context("beta", "tenant_beta"):
        assert rate_limit.check_public_confirm_email_rate_limit(email) is True


def test_one_ipv6_network_is_one_visitor(monkeypatch):
    from app.public_limits import within_limit

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "1")
    rate_limit.rate_limiter.reset()
    rule = f"visitor_{uuid.uuid4().hex[:8]}"
    with tenant_context("alpha", "tenant_alpha"):
        assert within_limit(rule, "2001:db8:1:2::1", 1, 3600) is True
        assert within_limit(rule, "2001:db8:1:2::2", 1, 3600) is False
        assert within_limit(rule, "2001:db8:1:3::1", 1, 3600) is True
    with tenant_context("beta", "tenant_beta"):
        assert within_limit(rule, "2001:db8:1:2::1", 1, 3600) is True


def test_public_heavy_endpoints_rate_limited_and_search_q_bounded(anon_client):
    for method, path in [
        ("GET", "/api/agendas/public/1/packet.pdf"),
        ("GET", "/api/agendas/public/1/minutes.pdf"),
        ("GET", "/api/public/transparency"),
        ("GET", "/api/public/performance"),
        ("GET", "/api/public/performance.csv"),
        ("GET", "/api/calendar/public/ics"),
    ]:
        assert rate_limit.match_rate_limit_rule(method, path) is not None, f"Missing rule for {method} {path}"

    too_long = "x" * 201
    for url in [
        f"/api/public/search?q={too_long}",
        f"/api/pages/public?q={too_long}",
        f"/api/directory/public?q={too_long}",
        f"/api/notices/public?q={too_long}",
    ]:
        r = anon_client.get(url)
        assert r.status_code == 422, f"Expected 422 for {url}, got {r.status_code}"


@pytest.mark.usefixtures("api_client")
def test_shared_postgres_rate_limiter_and_lockout(monkeypatch):
    from app import rate_limit

    monkeypatch.setenv("SHARED_RATE_LIMIT", "true")
    rate_limit.ensure_shared_schema()

    lim1 = rate_limit.SlidingWindowLimiter()
    lim2 = rate_limit.SlidingWindowLimiter()
    lim1.reset()

    allowed1, _, _ = lim1.check("round55_test", "198.51.100.1", 2, 60)
    allowed2, _, _ = lim2.check("round55_test", "198.51.100.1", 2, 60)
    allowed3, _, retry = lim1.check("round55_test", "198.51.100.1", 2, 60)
    assert allowed1 is True
    assert allowed2 is True
    assert allowed3 is False
    assert retry >= 1

    tr1 = rate_limit.LoginAttemptTracker(max_failures=2, account_max_failures=5, lockout_sec=60)
    tr2 = rate_limit.LoginAttemptTracker(max_failures=2, account_max_failures=5, lockout_sec=60)
    tr1.reset()
    assert tr1.record_failure("alice", "198.51.100.2") == 0
    assert tr2.record_failure("alice", "198.51.100.2") == 60
    assert tr1.is_locked("alice", "198.51.100.2") > 0
    tr2.clear("alice", "198.51.100.2")
    assert tr1.is_locked("alice", "198.51.100.2") == 0


@pytest.fixture()
def shared_clock(api_client, monkeypatch):
    """Limits kept in the database, as for several API processes, and the time they go by."""
    clock = SimpleNamespace(now=10_000.0, time=lambda: clock.now, monotonic=lambda: clock.now)
    monkeypatch.setattr(rate_limit, "time", clock)
    monkeypatch.setenv("SHARED_RATE_LIMIT", "true")
    rate_limit.ensure_shared_schema()
    rate_limit.rate_limiter.reset()
    rate_limit.login_tracker.reset()
    yield clock
    rate_limit.rate_limiter.reset()
    rate_limit.login_tracker.reset()


def test_with_shared_limits_one_visitor_does_not_use_up_anothers(shared_clock):
    def ask(visitor):
        return rate_limit.rate_limiter.check("lookups", visitor, 2, 60)[0]

    assert [ask("198.51.100.1") for _ in range(3)] == [True, True, False]
    assert ask("198.51.100.2") is True


def test_with_shared_limits_waiting_as_long_as_told_is_enough(shared_clock):
    def ask():
        return rate_limit.rate_limiter.check("lookups", "198.51.100.1", 1, 60)

    assert ask()[0] is True
    shared_clock.now += 20
    allowed, _, wait = ask()
    assert allowed is False
    shared_clock.now += wait
    assert ask()[0] is True


def test_with_shared_limits_a_locked_account_is_told_the_time_that_is_left(shared_clock):
    tracker = LoginAttemptTracker(max_failures=1, lockout_sec=300)
    tracker.record_failure("pat", "198.51.100.1")
    shared_clock.now += 100
    wait = tracker.is_locked("pat", "198.51.100.1")
    assert 200 <= wait <= 201
    shared_clock.now += wait
    assert tracker.is_locked("pat", "198.51.100.1") == 0


@pytest.mark.parametrize(("peer", "counted_as"), [("web.internal", "198.51.100.7"), ("other.internal", "other.internal")])
def test_only_a_proxy_listed_by_name_may_say_who_the_visitor_is(monkeypatch, peer, counted_as):
    monkeypatch.setenv("TRUSTED_PROXIES", "10.0.0.1, web.internal")
    request = SimpleNamespace(client=SimpleNamespace(host=peer), headers={"x-forwarded-for": "198.51.100.7"})
    assert rate_limit.get_client_ip(request) == counted_as


@pytest.mark.parametrize(("method", "path", "rule"), [
    ("GET", "/api/notices/public/7/attachment", ("/api/notices/public/attachment", 30, 60)),
    ("GET", "/api/notices/public/7", ("/api/notices/public", 60, 60)),
    ("GET", "/api/agendas/public/7/packet.pdf", ("/api/agendas/public/pdf", 20, 60)),
    ("GET", "/api/agendas/public/7/minutes.pdf", ("/api/agendas/public/pdf", 20, 60)),
    ("GET", "/api/agendas/public/7/live-board", ("/api/agendas/public/live-board", 60, 60)),
    ("POST", "/api/permits/7/links", ("/api/permits/links", 20, 60)),
])
def test_files_and_links_have_limits_of_their_own(method, path, rule):
    assert match_rate_limit_rule(method, path) == rule


class RateLimitsTests(unittest.TestCase):
    def test_nginx_configs_include_shared_rate_limits(self) -> None:
        shared = ROOT / "web" / "nginx_rate_limits.conf"
        self.assertTrue(shared.is_file())
        shared_text = shared.read_text(encoding="utf-8")
        self.assertIn("limit_req zone=", shared_text)
        for name in ("nginx.conf", "nginx.demo.conf"):
            cfg = (ROOT / "web" / name).read_text(encoding="utf-8")
            self.assertIn("include /etc/nginx/nginx_rate_limits.conf;", cfg)

    def test_public_mutating_routes_covered_by_rate_limit_and_nginx(self) -> None:  # noqa: C901
        if str(API_ROOT) not in sys.path:
            pass
        from app.main import app
        from app.rate_limit import match_rate_limit_rule
        from fastapi.routing import APIRoute

        nginx_patterns = _load_nginx_rate_limit_patterns()
        self.assertGreater(len(nginx_patterns), 0)

        def _collect_dep_names(dependant) -> set[str]:
            names: set[str] = set()
            if dependant is None:
                return names
            if getattr(dependant, "call", None) is not None:
                names.add(getattr(dependant.call, "__name__", ""))
            for sub in getattr(dependant, "dependencies", ()) or ():
                names.update(_collect_dep_names(sub))
            return names

        def _iter_routes():
            for route in app.routes:
                if isinstance(route, APIRoute):
                    yield route.path, (route.methods or set()), route.dependant
                elif hasattr(route, "effective_route_contexts"):
                    for ctx in route.effective_route_contexts():
                        if isinstance(ctx.original_route, APIRoute):
                            yield ctx.path_format, (ctx.original_route.methods or set()), ctx.dependant

        checked_count = 0
        for route_path, methods, dependant in _iter_routes():
            mut_methods = sorted(m for m in methods if m in ("POST", "PUT", "PATCH", "DELETE"))
            if not mut_methods:
                continue
            if route_path in _PARITY_EXEMPT_PATHS:
                continue

            # Identify unauthenticated/public mutating endpoints:
            # no user/auth dependency in dependant tree, or explicit /public/ path without staff auth
            dep_names = _collect_dep_names(dependant)
            has_auth_dep = any(
                k in name
                for name in dep_names
                for k in ("require_", "get_current_user", "get_staff_user", "get_council_or_staff_user", "get_agenda_viewer_user", "_dep")
                if name != "require_public_card_enabled"
            )
            if has_auth_dep:
                continue

            checked_count += 1
            sample_path = re.sub(r"\{[^}]+\}", "123", route_path)
            for method in mut_methods:
                self.assertIsNotNone(
                    match_rate_limit_rule(method, sample_path),
                    f"Unauthenticated mutating route {method} {route_path} missing from api/app/rate_limit.py",
                )
                self.assertTrue(
                    _nginx_matches(nginx_patterns, sample_path),
                    f"Unauthenticated mutating route {method} {route_path} missing from web/nginx_rate_limits.conf",
                )
        self.assertGreater(checked_count, 0, "Expected at least one unauthenticated mutating route to be checked")

    def test_change_password_rate_limited(self) -> None:
        rule = match_rate_limit_rule("POST", "/api/change-password")
        self.assertIsNotNone(rule)
        prefix, limit, window = rule
        self.assertEqual(prefix, "/api/change-password")
        self.assertLessEqual(limit, 15)
        self.assertGreaterEqual(window, 60)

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

    def test_login_tracker_per_account_lockout(self):
        from app.rate_limit import LoginAttemptTracker

        tracker = LoginAttemptTracker(max_failures=5, account_max_failures=3, lockout_sec=60)
        for i in range(3):
            tracker.record_failure("admin", f"198.51.100.{i + 1}")
        self.assertGreater(tracker.is_locked("admin", "198.51.100.99"), 0)

    def test_rate_limit_rules_cover_public_and_payment_endpoints(self):
        from app.rate_limit import _RULES, match_rate_limit_rule

        paths = {p for _, p, _, _ in _RULES}
        for expected in (
            "/api/demo-login",
            "/api/auth/o365/login",
            "/api/auth/o365/callback",
            "/api/payments/checkout",
            "/api/payments/verify-session",
            "/api/payments/public/bill",
            "/api/ai/public/command/stream",
        ):
            self.assertIn(expected, paths)
        self.assertIsNotNone(match_rate_limit_rule("POST", "/api/agendas/public/42/speakers"))
        self.assertIsNotNone(match_rate_limit_rule("POST", "/api/calendar/programs/7/register"))
        self.assertIsNotNone(match_rate_limit_rule("POST", "/api/gallery/public/photos/9/like"))

    def test_rate_limit_covers_public_write_and_lookup_endpoints(self):
        from app.rate_limit import match_rate_limit_rule

        for method, path in (
            ("POST", "/api/complaints/work-orders/public"),
            ("POST", "/api/payments/public/bills/contest"),
            ("GET", "/api/payments/bills/public-lookup"),
            ("GET", "/api/records/requests/public-lookup"),
            ("POST", "/api/blog/public/posts/12/comments"),
            ("POST", "/api/notices/public/7/respond"),
            ("POST", "/api/agendas/public/5/comments"),
        ):
            self.assertIsNotNone(
                match_rate_limit_rule(method, path),
                f"Expected rate-limit rule for {method} {path}",
            )

    def test_public_pdfs_and_lookups_are_rate_limited(self):
        from app.rate_limit import match_rate_limit_rule

        cases = [
            ("GET", "/api/codification/public/full.pdf"),
            ("GET", "/api/payments/public/bills/UTL-2026-0001/receipt.pdf"),
            ("GET", "/api/calendar/programs/registrations/public-lookup"),
            ("GET", "/api/complaints/public-lookup"),
            ("GET", "/api/complaints/work-orders/public-lookup"),
            ("POST", "/api/complaints/public"),
        ]
        for method, path in cases:
            self.assertIsNotNone(
                match_rate_limit_rule(method, path),
                f"Expected rate limit rule for {method} {path}",
            )

    def test_login_attempt_tracker_isolates_tenants(self):
        from app.rate_limit import LoginAttemptTracker
        from app.tenancy import tenant_context

        tracker = LoginAttemptTracker(max_failures=3, account_max_failures=5, lockout_sec=120)

        with tenant_context("city_a", "tenant_city_a"):
            for i in range(5):
                tracker.record_failure("admin", f"198.51.100.{i + 1}")
            self.assertGreater(tracker.is_locked("admin", "203.0.113.9"), 0)

        # Tenant B must NOT be locked out by Tenant A's failures
        with tenant_context("city_b", "tenant_city_b"):
            self.assertEqual(tracker.is_locked("admin", "203.0.113.9"), 0)
            # Clearing on Tenant B must NOT clear Tenant A's lockout
            tracker.clear("admin", "203.0.113.9")

        with tenant_context("city_a", "tenant_city_a"):
            self.assertGreater(tracker.is_locked("admin", "203.0.113.9"), 0)

    def test_rate_limit_matches_new_rules(self):
        from app.rate_limit import match_rate_limit_rule

        self.assertIsNotNone(match_rate_limit_rule("GET", "/api/calendar/reservations/public-lookup"))
        self.assertIsNotNone(match_rate_limit_rule("POST", "/api/pdf/check"))
        self.assertIsNotNone(match_rate_limit_rule("POST", "/api/pdf/remediate"))
        self.assertIsNotNone(match_rate_limit_rule("POST", "/api/pdf/accessible-html"))

    def test_rate_limit_rules_match_new_public_endpoints(self):
        from app.rate_limit import match_rate_limit_rule

        self.assertIsNotNone(match_rate_limit_rule("GET", "/api/permits/public/lookup"))
        self.assertIsNotNone(match_rate_limit_rule("GET", "/api/public/search"))
        self.assertIsNotNone(match_rate_limit_rule("POST", "/api/utilities/accounts/apply"))

    def test_complaint_files_and_insurance_uploads_are_rate_limited(self):
        from app.rate_limit import match_rate_limit_rule

        self.assertEqual(
            match_rate_limit_rule("POST", "/api/complaints/42/documents"),
            ("/api/complaints/*/documents", 15, 60),
        )
        self.assertEqual(
            match_rate_limit_rule("GET", "/api/complaints/documents/99/download"),
            ("/api/complaints/documents/*/download", 30, 60),
        )
        self.assertEqual(
            match_rate_limit_rule("POST", "/api/permits/contractors/mine/coi"),
            ("/api/permits/contractors/mine/coi", 5, 600),
        )

    def test_complaint_log_public_records_and_payment_webhook_are_rate_limited(self):
        from app.rate_limit import match_rate_limit_rule

        self.assertEqual(
            match_rate_limit_rule("GET", "/api/complaints/public-log"),
            ("/api/complaints/public-log", 30, 60),
        )
        self.assertEqual(
            match_rate_limit_rule("GET", "/api/records/public"),
            ("/api/records/public", 30, 60),
        )
        self.assertEqual(
            match_rate_limit_rule("POST", "/api/payments/webhook"),
            ("/api/payments/webhook", 60, 60),
        )

    def test_mail_webhook_meeting_pdfs_and_public_reports_are_rate_limited(self):
        from app.rate_limit import match_rate_limit_rule

        for method, path in (
            ("POST", "/api/utilities/mail-webhook"),
            ("GET", "/api/agendas/public/1/packet.pdf"),
            ("GET", "/api/agendas/public/42/minutes.pdf"),
            ("GET", "/api/public/transparency"),
            ("GET", "/api/public/performance"),
            ("GET", "/api/public/performance.csv"),
            ("GET", "/api/calendar/public/ics"),
        ):
            self.assertIsNotNone(match_rate_limit_rule(method, path), f"Missing rule for {method} {path}")

    def test_section_pdfs_and_the_news_feed_are_rate_limited(self):
        from app.rate_limit import match_rate_limit_rule

        for method, path in (
            ("GET", "/api/codification/sections/42/pdf"),
            ("GET", "/api/blog/rss.xml"),
        ):
            self.assertIsNotNone(match_rate_limit_rule(method, path), f"Missing rule for {method} {path}")

    def test_share_card_rate_limit_rule(self):
        from app.rate_limit import match_rate_limit_rule

        self.assertIsNotNone(match_rate_limit_rule("GET", "/api/public/share-card"))

    def test_subscriptions_unsubscribe_rate_limit_rule(self):
        from app.rate_limit import match_rate_limit_rule

        rule = match_rate_limit_rule("GET", "/api/subscriptions/unsubscribe")
        self.assertIsNotNone(rule)
        self.assertLessEqual(rule[1], 30)

    def test_rate_limit_covers_foia_public_download(self):
        from app.rate_limit import match_rate_limit_rule

        rule = match_rate_limit_rule("GET", "/api/records/requests/public-download/PRR-2026-0001-ABCDEF123456")
        self.assertIsNotNone(rule)
        self.assertEqual(rule[0], "/api/records/requests/public-download")

    def test_rate_limit_covers_subscription_confirm(self) -> None:
        import sys

        api_dir = str(REPO / "api")
        if api_dir not in sys.path:
            pass
        from app.rate_limit import match_rate_limit_rule

        rule = match_rate_limit_rule("GET", "/api/subscriptions/confirm")
        self.assertIsNotNone(rule)
        self.assertEqual(rule[0], "/api/subscriptions/confirm")

    def test_rate_limit_rules_cover_pdf_audit_and_tighter_form_submit(self):
        from app import rate_limit

        audit_rule = rate_limit.match_rate_limit_rule("GET", "/api/pdf/audit")
        self.assertEqual(audit_rule, ("/api/pdf/audit", 30, 60))

        form_rule = rate_limit.match_rate_limit_rule("POST", "/api/forms/public/1/submit")
        self.assertEqual(form_rule, ("/api/forms/public/submit", 10, 60))

    def test_rate_limit_covers_my_account_profile(self):
        from app import rate_limit

        self.assertEqual(
            rate_limit.match_rate_limit_rule("PUT", "/api/my-account/profile"),
            ("/api/my-account/profile", 10, 300),
        )


@pytest.mark.parametrize(("peer", "counted_as"), [
    ("127.0.0.1", "198.51.100.7"), ("::1", "198.51.100.7"), ("203.0.113.9", "203.0.113.9"),
])
def test_with_no_proxies_listed_only_one_on_this_machine_is_believed(monkeypatch, peer, counted_as):
    monkeypatch.delenv("TRUSTED_PROXIES", raising=False)
    request = SimpleNamespace(client=SimpleNamespace(host=peer), headers={"x-forwarded-for": "198.51.100.7"})
    assert rate_limit.get_client_ip(request) == counted_as


def test_a_request_from_no_known_address_is_still_counted():
    assert rate_limit.get_client_ip(SimpleNamespace(client=None, headers={})) == "unknown"


def test_a_limit_says_how_many_requests_are_left():
    limiter = rate_limit.SlidingWindowLimiter()
    assert [limiter.check("lookups", "198.51.100.1", 3, 60)[1] for _ in range(4)] == [2, 1, 0, 0]


def test_a_lockout_is_told_the_seconds_that_are_left(monkeypatch):
    clock = SimpleNamespace(now=10_000.0, time=lambda: clock.now, monotonic=lambda: clock.now)
    monkeypatch.setattr(rate_limit, "time", clock)
    tracker = LoginAttemptTracker(max_failures=1, lockout_sec=300)
    tracker.record_failure("pat", "198.51.100.1")
    clock.now += 100
    assert tracker.is_locked("pat", "198.51.100.1") == 201


def test_with_shared_limits_each_address_of_the_app_is_counted_by_itself(shared_clock):
    for rule in ("lookups", "uploads"):
        assert rate_limit.rate_limiter.check(rule, "198.51.100.1", 1, 60)[0] is True, rule


def test_with_shared_limits_one_persons_mistakes_are_not_counted_against_another(shared_clock):
    tracker = LoginAttemptTracker(max_failures=2)
    assert tracker.record_failure("pat", "198.51.100.1") == 0
    assert tracker.record_failure("sam", "198.51.100.2") == 0
