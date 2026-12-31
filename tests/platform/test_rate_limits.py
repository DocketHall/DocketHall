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

from app.limits import rate_limit
from app.limits.rate_limit import LoginAttemptTracker, match_rate_limit_rule
from app.tenancy import tenant_context

from tests.support.paths import REPO
from tests.support.payments import sql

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
    from app.limits import rate_limit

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
        assert rate_limit.check_public_confirm_email_rate_limit(email, "form") is True
        assert rate_limit.check_public_confirm_email_rate_limit(email, "form") is True
        assert rate_limit.check_public_confirm_email_rate_limit(email, "form") is True
        assert rate_limit.check_public_confirm_email_rate_limit(email, "form") is False

    # Same email on another tenant must retain its own quota
    with tenant_context("beta", "tenant_beta"):
        assert rate_limit.check_public_confirm_email_rate_limit(email, "form") is True


def test_one_ipv6_network_is_one_visitor(monkeypatch):
    from app.limits.public_limits import within_limit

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
    from app.limits import rate_limit

    monkeypatch.setenv("SHARED_RATE_LIMIT", "true")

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


def test_with_shared_limits_a_use_that_is_undone_is_not_counted(shared_clock, one_connection):
    from app.db import pool

    def use(fail: bool) -> bool:
        with pool.connection() as conn, conn.transaction(force_rollback=fail):
            return rate_limit.rate_limiter.check("filings", "198.51.100.1", 1, 60, conn)[0]

    assert [use(fail=True), use(fail=True), use(fail=False), use(fail=False)] == [True, True, True, False]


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
    ("GET", "/api/notices/public/7/attachment", ("/api/notices/public/*/attachment$", 30, 60)),
    ("GET", "/api/notices/public/7", ("/api/notices/public", 60, 60)),
    ("GET", "/api/agendas/public/7/packet.pdf", ("/api/agendas/public/*/packet.pdf|packet-print.pdf|minutes.pdf$", 20, 60)),
    ("GET", "/api/agendas/public/7/minutes.pdf", ("/api/agendas/public/*/packet.pdf|packet-print.pdf|minutes.pdf$", 20, 60)),
    ("GET", "/api/agendas/public/7/live-board", ("/api/agendas/public/*/live-board$", 60, 60)),
    ("POST", "/api/permits/7/links", ("/api/permits/*/links$", 20, 60)),
    ("GET", "/api/calendar/facilities/public/7/price", ("/api/calendar/facilities/public/*/price$", 60, 60)),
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
        from app.limits.rate_limit import match_rate_limit_rule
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
                    f"Unauthenticated mutating route {method} {route_path} missing from api/app/limits/rate_limit.py",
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
        from app.limits.rate_limit import LoginAttemptTracker

        tracker = LoginAttemptTracker(max_failures=5, account_max_failures=3, lockout_sec=60)
        for i in range(3):
            tracker.record_failure("admin", f"198.51.100.{i + 1}")
        self.assertGreater(tracker.is_locked("admin", "198.51.100.99"), 0)

    def test_no_limit_is_hidden_behind_an_earlier_one(self):
        """The first rule that fits an address counts, so a wider rule must come after the ones it covers."""
        from app.limits import rate_limit

        def example(address):
            return "/".join(part.split("|")[-1].replace("*", "1") for part in address.removesuffix("$").split("/"))

        rules = {(m, example(address)): (limit, window) for m, address, limit, window in rate_limit._RULES}
        assert len(rules) == len(rate_limit._RULES), "Two rules for one address"
        applied = {rule: rate_limit.match_rate_limit_rule(*rule)[1:] for rule in rules}
        assert applied == rules
        assert applied["GET", "/api/calendar/public/ics"] == (30, 60)

    def test_a_limit_can_cover_two_addresses_or_leave_out_what_is_below(self):
        from app.limits.rate_limit import match_rate_limit_rule

        printed = {match_rate_limit_rule("GET", f"/api/agendas/public/7/{name}.pdf") for name in ("packet", "packet-print", "minutes")}
        assert len(printed) == 1 and None not in printed, "They are counted together"
        assert match_rate_limit_rule("POST", "/api/permits")
        assert match_rate_limit_rule("POST", "/api/permits/7/issue") is None

    def test_rate_limit_rules_cover_public_and_payment_endpoints(self):
        from app.limits.rate_limit import _RULES, match_rate_limit_rule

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
        from app.limits.rate_limit import match_rate_limit_rule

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
        from app.limits.rate_limit import match_rate_limit_rule

        cases = [
            ("GET", "/api/codification/public"),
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
        from app.limits.rate_limit import LoginAttemptTracker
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
        from app.limits.rate_limit import match_rate_limit_rule

        self.assertIsNotNone(match_rate_limit_rule("GET", "/api/calendar/reservations/public-lookup"))
        self.assertIsNotNone(match_rate_limit_rule("POST", "/api/pdf/check"))
        self.assertIsNotNone(match_rate_limit_rule("POST", "/api/pdf/remediate"))
        self.assertIsNotNone(match_rate_limit_rule("POST", "/api/pdf/accessible-html"))

    def test_rate_limit_rules_match_new_public_endpoints(self):
        from app.limits.rate_limit import match_rate_limit_rule

        self.assertIsNotNone(match_rate_limit_rule("GET", "/api/permits/public/lookup"))
        self.assertIsNotNone(match_rate_limit_rule("GET", "/api/public/search"))
        self.assertIsNotNone(match_rate_limit_rule("POST", "/api/utilities/accounts/apply"))

    def test_complaint_files_and_insurance_uploads_are_rate_limited(self):
        from app.limits.rate_limit import match_rate_limit_rule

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
            ("/api/permits/contractors/mine/coi$", 5, 600),
        )

    def test_complaint_log_public_records_and_payment_webhook_are_rate_limited(self):
        from app.limits.rate_limit import match_rate_limit_rule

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
        from app.limits.rate_limit import match_rate_limit_rule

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
        from app.limits.rate_limit import match_rate_limit_rule

        for method, path in (
            ("GET", "/api/codification/sections/42/pdf"),
            ("GET", "/api/blog/rss.xml"),
        ):
            self.assertIsNotNone(match_rate_limit_rule(method, path), f"Missing rule for {method} {path}")

    def test_share_card_rate_limit_rule(self):
        from app.limits.rate_limit import match_rate_limit_rule

        self.assertIsNotNone(match_rate_limit_rule("GET", "/api/public/share-card"))

    def test_subscriptions_unsubscribe_rate_limit_rule(self):
        from app.limits.rate_limit import match_rate_limit_rule

        rule = match_rate_limit_rule("GET", "/api/subscriptions/unsubscribe")
        self.assertIsNotNone(rule)
        self.assertLessEqual(rule[1], 30)

    def test_rate_limit_covers_foia_public_download(self):
        from app.limits.rate_limit import match_rate_limit_rule

        rule = match_rate_limit_rule("GET", "/api/records/requests/public-download/PRR-2026-0001-ABCDEF123456")
        self.assertIsNotNone(rule)
        self.assertEqual(rule[0], "/api/records/requests/public-download")

    def test_rate_limit_covers_subscription_confirm(self) -> None:
        import sys

        api_dir = str(REPO / "api")
        if api_dir not in sys.path:
            pass
        from app.limits.rate_limit import match_rate_limit_rule

        rule = match_rate_limit_rule("GET", "/api/subscriptions/confirm")
        self.assertIsNotNone(rule)
        self.assertEqual(rule[0], "/api/subscriptions/confirm")

    def test_rate_limit_rules_cover_pdf_audit_and_tighter_form_submit(self):
        from app.limits import rate_limit

        audit_rule = rate_limit.match_rate_limit_rule("GET", "/api/pdf/audit")
        self.assertEqual(audit_rule, ("/api/pdf/audit", 30, 60))

        form_rule = rate_limit.match_rate_limit_rule("POST", "/api/forms/public/1/submit")
        self.assertEqual(form_rule, ("/api/forms/public/*/submit$", 10, 60))

    def test_rate_limit_covers_my_account_profile(self):
        from app.limits import rate_limit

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


# ------------------------------------------------------------- which proxies and addresses
def test_proxies_listed_by_address_or_range_are_believed_and_no_others(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXIES", "*, 10.0.0.0/8")

    def counted_as(peer):
        request = SimpleNamespace(client=SimpleNamespace(host=peer), headers={"x-forwarded-for": "198.51.100.7"})
        return rate_limit.get_client_ip(request)

    assert counted_as("10.1.2.3") == "198.51.100.7"
    # With a list given, this machine is a proxy only if the list says so.
    assert counted_as("127.0.0.1") == "127.0.0.1"


def test_only_one_agendas_page_has_the_limit_for_it():
    assert match_rate_limit_rule("GET", "/api/agendas/public/7") == ("/api/agendas/public/*$", 60, 60)
    for method, path in [("POST", "/api/agendas/public/7"), ("GET", "/api/elsewhere/7"), ("GET", "/api/agendas/public/7/unlisted")]:
        assert match_rate_limit_rule(method, path) is None, f"{method} {path}"


# ------------------------------------------------------------- limits on outgoing email
def test_with_limits_switched_off_email_is_never_held_back(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    assert [rate_limit.check_public_confirm_email_rate_limit("pat@example.com", "form", limit=1) for _ in range(2)] == [True, True]
    assert [rate_limit.check_form_forward_email_rate_limit(7, limit=1) for _ in range(2)] == [True, True]


def test_each_form_of_each_city_forwards_only_so_much_email(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "1")
    with tenant_context("alpha", "tenant_alpha"):
        assert [rate_limit.check_form_forward_email_rate_limit(7, limit=1) for _ in range(2)] == [True, False]
        assert rate_limit.check_form_forward_email_rate_limit(8, limit=1) is True
    with tenant_context("beta", "tenant_beta"):
        assert rate_limit.check_form_forward_email_rate_limit(7, limit=1) is True


# ------------------------------------------------------------- how long to wait
@pytest.fixture()
def clock(monkeypatch):
    """The time that limits kept in this process go by."""
    clock = SimpleNamespace(now=10_000.0, time=lambda: clock.now, monotonic=lambda: clock.now)
    monkeypatch.setattr(rate_limit, "time", clock)
    monkeypatch.delenv("SHARED_RATE_LIMIT", raising=False)
    return clock


def test_a_refused_request_is_told_how_long_to_wait(clock):
    def ask():
        return rate_limit.rate_limiter.check("lookups", "198.51.100.1", 1, 60)

    ask()
    clock.now += 20
    assert ask() == (False, 0, 41)


def test_a_long_limit_is_not_forgotten_when_a_newcomer_asks_under_a_short_one(clock):
    def hourly():
        return rate_limit.rate_limiter.check("hourly", "198.51.100.1", 1, 3600)[0]

    assert hourly() is True
    clock.now += 120
    rate_limit.rate_limiter.check("quick", "198.51.100.2", 5, 60)
    assert hourly() is False


def test_a_locked_account_is_told_the_seconds_that_are_left(clock):
    tracker = LoginAttemptTracker(max_failures=100, account_max_failures=1, lockout_sec=300)
    tracker.record_failure("pat", "198.51.100.1")
    clock.now += 100
    assert tracker.is_locked("pat", "198.51.100.2") == 201


# ------------------------------------------------------------- limits kept in the database
def test_with_shared_limits_a_refused_request_is_told_how_long_to_wait(shared_clock):
    def ask():
        return rate_limit.rate_limiter.check("lookups", "198.51.100.1", 1, 60)

    ask()
    shared_clock.now += 20
    assert ask() == (False, 0, 41)


def test_with_shared_limits_an_answer_says_how_many_requests_are_left(shared_clock):
    assert [rate_limit.rate_limiter.check("lookups", "198.51.100.1", 3, 60)[1] for _ in range(4)] == [2, 1, 0, 0]


def test_with_shared_limits_a_short_limit_does_not_wipe_a_long_one(shared_clock):
    def hourly():
        return rate_limit.rate_limiter.check("hourly", "198.51.100.1", 1, 3600)[0]

    assert hourly() is True
    shared_clock.now += 120
    rate_limit.rate_limiter.check("quick", "198.51.100.1", 5, 60)
    assert hourly() is False


def test_with_shared_limits_long_dead_requests_are_swept_away(shared_clock):
    sql("INSERT INTO public.rate_limit_hits (rule_key, client_ip, hit_at) VALUES ('gone', 'someone', %s)", shared_clock.now - 200_000)
    rate_limit.rate_limiter.check("lookups", "198.51.100.1", 1, 60)
    assert sql("SELECT count(*) FROM public.rate_limit_hits WHERE rule_key = 'gone'")[0] == 0


def test_with_shared_limits_one_lockout_does_not_reach_other_people(shared_clock):
    tracker = LoginAttemptTracker(max_failures=1)
    tracker.record_failure("pat", "198.51.100.1")
    assert tracker.is_locked("pat", "198.51.100.1") > 0
    assert tracker.is_locked("sam", "198.51.100.2") == 0


def test_with_shared_limits_signing_in_clears_only_that_persons_lockout(shared_clock):
    tracker = LoginAttemptTracker(max_failures=1)
    tracker.record_failure("pat", "198.51.100.1")
    tracker.record_failure("sam", "198.51.100.2")
    tracker.clear("pat", "198.51.100.1")
    assert tracker.is_locked("pat", "198.51.100.1") == 0
    assert tracker.is_locked("sam", "198.51.100.2") > 0


def test_with_shared_limits_a_known_browser_is_spared_only_what_others_did(shared_clock):
    tracker = LoginAttemptTracker(max_failures=100, account_max_failures=2)
    tracker.record_failure("pat", "203.0.113.1")
    tracker.record_failure("pat", "203.0.113.2")
    assert tracker.is_locked("pat", "198.51.100.1") > 0
    assert tracker.is_locked("pat", "198.51.100.1", known_device=True) == 0

    # Its own mistakes still count.
    LoginAttemptTracker(max_failures=1).record_failure("sam", "198.51.100.1")
    assert tracker.is_locked("sam", "198.51.100.1", known_device=True) > 0


def test_one_kind_of_email_does_not_use_up_another(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    rate_limit.rate_limiter.reset()

    def ask(purpose, times, who="pat@example.com"):
        return [rate_limit.check_public_confirm_email_rate_limit(who, purpose) for _ in range(times)]

    try:
        assert ask("complaint", 4) == [True, True, True, False]
        assert ask("service_request", 1) == [True]
        assert ask("reservation", 3) == [True] * 3
        assert ask("program", 3) == [True] * 3
        # Ten in all, however many kinds: a refused ask is not counted.
        assert ask("form", 1) == [False]
        # Paying is never stopped by the others, and has its own limit.
        assert ask("spot", 4) == [True, True, True, False]
        assert ask("form", 1, "sam@example.com") == [True]
    finally:
        rate_limit.rate_limiter.reset()


def test_buying_spots_does_not_use_up_the_other_emails(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    rate_limit.rate_limiter.reset()
    try:
        for _ in range(3):
            assert rate_limit.check_public_confirm_email_rate_limit("pat@example.com", "spot")
        for purpose in ("complaint", "reservation", "program"):
            assert [rate_limit.check_public_confirm_email_rate_limit("pat@example.com", purpose) for _ in range(3)] == [True] * 3
        assert rate_limit.check_public_confirm_email_rate_limit("pat@example.com", "form")
        assert not rate_limit.check_public_confirm_email_rate_limit("pat@example.com", "subscription")
    finally:
        rate_limit.rate_limiter.reset()


def test_trusted_proxies_ignores_blank_and_wildcard_entries(monkeypatch):
    monkeypatch.setattr(rate_limit.env_settings, "trusted_proxies", "*, , 10.0.0.1")
    assert rate_limit._is_trusted_proxy("") is False
    assert rate_limit._is_trusted_proxy("*") is False
    assert rate_limit._is_trusted_proxy("10.0.0.1") is True


def test_add_rules_prepends_new_rules_without_duplicates():
    rule = ("POST", "/api/_test_module_rule", 3, 60)
    before = list(rate_limit._RULES)
    try:
        rate_limit.add_rules([rule])
        assert rate_limit._RULES[0] == rule
        count = rate_limit._RULES.count(rule)
        rate_limit.add_rules([rule])
        assert rate_limit._RULES.count(rule) == count == 1
    finally:
        rate_limit._RULES[:] = before
