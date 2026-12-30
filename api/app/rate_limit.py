# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""In-memory sliding-window rate limiting and login brute-force protection."""

from __future__ import annotations

import re
import heapq
import logging
from collections import defaultdict, deque
import ipaddress
import threading
import time
from .env import settings as env_settings
from .db import raw_connection
from . import tenancy
import json as _json
from psycopg.types.json import Jsonb
from .auth.platform_support import is_reserved_platform_username

logger = logging.getLogger(__name__)

_TRUSTED_DEFAULT_NETS = (
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("::1/128"),
)


def _is_trusted_proxy(host: str) -> bool:
    raw = env_settings.trusted_proxies.strip()
    if raw == "*":
        return False
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return bool(raw and host in {h.strip() for h in raw.split(",") if h.strip() and h.strip() != "*"})
    if raw:
        for entry in raw.split(","):
            entry = entry.strip()
            if not entry or entry == "*":
                continue
            try:
                if addr in ipaddress.ip_network(entry, strict=False):
                    return True
            except ValueError:
                if host == entry:
                    return True
        return False
    return any(addr in net for net in _TRUSTED_DEFAULT_NETS)


def client_rate_key(client: str) -> str:
    """The key to count a client under: one IPv6 network (/64) is one client, whatever address it uses."""
    try:
        addr = ipaddress.ip_address(client)
    except ValueError:
        return client
    if isinstance(addr, ipaddress.IPv4Address):
        return client
    if addr.ipv4_mapped:
        return str(addr.ipv4_mapped)
    return str(ipaddress.ip_network((addr, 64), strict=False))


def get_client_ip(request) -> str:
    """Return the client IP, trusting X-Forwarded-For only from trusted reverse proxies."""
    peer = request.client.host if getattr(request, "client", None) and request.client.host else "unknown"
    if not _is_trusted_proxy(peer):
        return peer
    xff = (request.headers.get("x-forwarded-for") or "").strip()
    if not xff:
        return peer
    hops = [h.strip() for h in xff.split(",") if h.strip()]
    for hop in reversed(hops):
        try:
            addr = ipaddress.ip_address(hop)
        except ValueError:
            return peer
        if not _is_trusted_proxy(addr.compressed):
            return addr.compressed
    return peer

_RULES: list[tuple[str, str, int, int]] = [
    ("POST", "/api/login", 20, 60),
    ("POST", "/api/demo-login", 20, 60),
    ("POST", "/api/register", 10, 300),
    # Before the rule it falls under: opening a link must not use up the few tries at choosing a password.
    ("POST", "/api/password-reset/check", 20, 300),
    ("POST", "/api/password-reset", 5, 300),
    ("POST", "/api/email-verification/confirm", 10, 300),
    ("POST", "/api/change-password", 10, 300),
    ("POST", "/api/reauth", 10, 300),
    ("POST", "/api/my-account/tokens/revoke-all", 10, 300),
    ("POST", "/api/my-account/tokens", 10, 300),
    ("DELETE", "/api/my-account/tokens/*", 20, 60),
    ("DELETE", "/api/admin/tokens/*", 20, 60),
    ("POST", "/api/mcp", 120, 60),
    ("DELETE", "/api/mcp", 120, 60),
    ("POST", "/api/auth/totp", 10, 300),
    ("GET", "/api/auth/o365/login", 30, 60),
    ("GET", "/api/auth/o365/callback", 30, 60),
    ("POST", "/api/agendas/council/submissions", 20, 60),
    ("POST", "/api/payments/checkout", 20, 60),
    ("POST", "/api/payments/verify-session", 30, 60),
    ("POST", "/api/payments/webhook", 60, 60),
    ("GET", "/api/payments/public/bill", 60, 60),
    ("GET", "/api/payments/bills/public-lookup", 60, 60),
    ("GET", "/api/notices/public", 60, 60),
    ("GET", "/api/forms/public", 60, 60),
    # Before the rule it falls under, or it would never count.
    ("GET", "/api/calendar/public/ics", 30, 60),
    ("GET", "/api/calendar/public", 60, 60),
    ("GET", "/api/calendar/programs/public", 60, 60),
    ("POST", "/api/calendar/reservations/public", 10, 300),
    ("GET", "/api/calendar/reservations/public-lookup", 60, 60),
    ("GET", "/api/calendar/programs/registrations/public-lookup", 60, 60),
    ("GET", "/api/pdf/audit", 30, 60),
    ("POST", "/api/pdf/check", 20, 60),
    ("POST", "/api/pdf/remediate", 10, 60),
    ("POST", "/api/pdf/accessible-html", 10, 60),
    ("POST", "/api/pdf/public/remediation-requests", 10, 300),
    ("GET", "/api/pdf/public/companions", 60, 60),
    ("POST", "/api/subscriptions/subscribe", 20, 60),
    ("POST", "/api/subscriptions/confirm", 30, 60),
    ("POST", "/api/subscriptions/unsubscribe", 30, 60),
    ("GET", "/api/subscriptions/confirm", 30, 60),
    ("GET", "/api/subscriptions/unsubscribe", 30, 60),
    ("POST", "/api/subscriptions/bulletin", 10, 300),
    ("POST", "/api/ai/public/command/stream", 20, 300),
    ("GET", "/api/permits/public/catalog", 60, 60),
    ("GET", "/api/permits/public/lookup", 60, 60),
    ("GET", "/api/permits/public/verify", 60, 60),
    ("GET", "/api/public/search", 60, 60),
    ("GET", "/api/docs/public", 60, 60),
    ("POST", "/api/docs/feedback", 30, 60),
    ("GET", "/api/public/share-card", 60, 60),
    ("GET", "/api/public/transparency", 30, 60),
    ("GET", "/api/public/performance", 30, 60),
    ("GET", "/api/public/performance.csv", 30, 60),
    ("GET", "/api/blog/rss.xml", 30, 60),
    ("GET", "/api/pages/public", 60, 60),
    ("GET", "/api/directory/public", 60, 60),
    ("PUT", "/api/my-account/profile", 10, 300),
    ("POST", "/api/notifications/resolve", 30, 60),
    ("POST", "/api/notifications/resolve-all", 10, 60),
    ("POST", "/api/integrations/webhooks", 20, 60),
    ("GET", "/api/platform/tenants", 20, 60),
    ("POST", "/api/platform/tenants", 20, 60),
    ("PATCH", "/api/platform/tenants", 20, 60),
]


def add_rules(rules: list[tuple[str, str, int, int]]) -> None:
    """Add a module's limits. The first rule that matches an address counts, and these come first."""
    _RULES[:0] = [rule for rule in rules if rule not in _RULES]


def _covers(rule: str, path: str) -> bool:
    """Whether a rule's address is ``path`` or a folder above it. ``*`` stands for one part, such as an id."""
    if "*" not in rule:
        return path == rule or path.startswith(rule + "/")
    wanted, given = rule.split("/"), path.split("/")
    return len(given) >= len(wanted) and all(w == "*" and g or w == g for w, g in zip(wanted, given, strict=False))


def is_shared_rate_limiting_enabled() -> bool:
    """Return True when shared Postgres-backed rate limiting / lockout is enabled."""
    shared = env_settings.shared_rate_limit
    if shared is not None:
        return shared
    try:
        replicas = env_settings.api_replicas
    except ValueError:
        replicas = 1
    return replicas > 1


SHARED_SCHEMA = """
CREATE UNLOGGED TABLE IF NOT EXISTS public.rate_limit_hits (
    rule_key   TEXT NOT NULL,
    client_ip  TEXT NOT NULL,
    hit_at     DOUBLE PRECISION NOT NULL,
    expires_at DOUBLE PRECISION
);
ALTER TABLE public.rate_limit_hits ADD COLUMN IF NOT EXISTS expires_at DOUBLE PRECISION;
CREATE INDEX IF NOT EXISTS rate_limit_hits_lookup_idx
    ON public.rate_limit_hits (rule_key, client_ip, hit_at);

CREATE UNLOGGED TABLE IF NOT EXISTS public.login_lockout_state (
    scope_key    TEXT PRIMARY KEY,
    fail_times   JSONB NOT NULL DEFAULT '[]'::jsonb,
    locked_until DOUBLE PRECISION NOT NULL DEFAULT 0,
    updated_at   DOUBLE PRECISION NOT NULL DEFAULT 0,
    expires_at   DOUBLE PRECISION
);
ALTER TABLE public.login_lockout_state ADD COLUMN IF NOT EXISTS expires_at DOUBLE PRECISION;
"""


# How long a row that does not say when it expires is kept: at least as long as the longest limit.
_UNDATED_HIT_SECONDS = 86400


def ensure_shared_schema() -> None:
    """Create UNLOGGED tables in public schema for cluster-wide rate limits and lockouts."""
    with raw_connection() as conn:
        conn.execute(SHARED_SCHEMA)
        if not conn.autocommit:
            conn.commit()


def is_rate_limiting_enabled() -> bool:
    enabled = env_settings.rate_limit_enabled
    if enabled is not None:
        return enabled
    return env_settings.dockethall_test_pg.strip() != "1"


# Limits for addresses with an id in them, which come before the plain prefixes of _RULES.
_FIRST_PATTERNS = (
    ("GET", "/api/notices/public/", "/attachment", "/api/notices/public/attachment", 30, 60),
    ("POST", "/api/agendas/council/submissions/", "/documents", "/api/agendas/council/submissions/documents", 20, 60),
)

# (method, start of the path, end of the path, rule, limit, seconds). The first that fits counts.
_PATTERNS = (
    ("GET", "/api/payments/public/bills/", "/receipt.pdf", "/api/payments/public/bills/receipt.pdf", 30, 60),
    ("GET", "/api/pdf/public/archive/", "/file", "/api/pdf/public/archive/file", 30, 60),
    ("GET", "/api/agendas/public/", "/packet.pdf", "/api/agendas/public/pdf", 20, 60),
    ("GET", "/api/agendas/public/", "/packet-print.pdf", "/api/agendas/public/pdf", 20, 60),
    ("GET", "/api/agendas/public/", "/minutes.pdf", "/api/agendas/public/pdf", 20, 60),
    ("GET", "/api/agendas/public/", "/live-board", "/api/agendas/public/live-board", 60, 60),
    ("GET", "/api/agendas/public/", "/speakers", "/api/agendas/public/speakers", 60, 60),
    ("POST", "/api/permits/", "/submit", "/api/permits/submit", 10, 60),
    ("POST", "/api/permits/", "/documents", "/api/permits/documents", 20, 60),
    ("POST", "/api/permits/", "/inspections", "/api/permits/inspections", 15, 60),
    ("POST", "/api/permits/", "/messages", "/api/permits/messages", 20, 60),
    ("POST", "/api/permits/", "/renew", "/api/permits/renew", 10, 60),
    ("POST", "/api/permits/", "/links", "/api/permits/links", 20, 60),
    ("POST", "/api/forms/public/", "/submit", "/api/forms/public/submit", 10, 60),
    ("POST", "/api/agendas/public/", "/speakers", "/api/agendas/public/speakers", 20, 60),
    ("POST", "/api/agendas/public/", "/comments", "/api/agendas/public/comments", 20, 60),
    ("POST", "/api/blog/public/posts/", "/comments", "/api/blog/public/posts/comments", 20, 60),
    ("POST", "/api/notices/public/", "/respond", "/api/notices/public/respond", 20, 60),
    ("POST", "/api/calendar/programs/", "/register", "/api/calendar/programs/register", 20, 60),
)

# Whole addresses, each its own rule.
_EXACT = {
    ("POST", "/api/permits"): (10, 60),
    ("POST", "/api/permits/contractors/mine"): (10, 300),
    ("PATCH", "/api/permits/contractors/mine"): (10, 300),
    ("POST", "/api/permits/contractors/mine/coi"): (5, 600),
    ("POST", "/api/complaints"): (30, 60),
}


def _first_fit(patterns, method: str, path: str) -> tuple[str, int, int] | None:
    for rule_method, start, end, rule, limit, window in patterns:
        if method == rule_method and path.startswith(start) and path.endswith(end):
            return rule, limit, window
    return None


def match_rate_limit_rule(method: str, path: str) -> tuple[str, int, int] | None:
    m = method.upper()
    if found := _first_fit(_FIRST_PATTERNS, m, path):
        return found
    for rule_m, prefix, limit, window in _RULES:
        if m == rule_m and _covers(prefix, path):
            return prefix, limit, window
    if (m, path) in _EXACT:
        return path, *_EXACT[m, path]
    if found := _first_fit(_PATTERNS, m, path):
        return found
    # One agenda's page.
    if m == "GET" and path.startswith("/api/agendas/public/") and path.count("/") == 4:
        return "/api/agendas/public/detail", 60, 60
    return None


def check_public_confirm_email_rate_limit(email: str, purpose: str, limit: int = 3, window_sec: int = 3600) -> bool:
    """Tenant-scoped rate limit for unauthenticated confirmation emails.

    Each purpose, such as "complaint" or "spot", is counted by itself, so that reporting a problem does not stop a
    payment. All purposes but "spot" also share a larger limit, so that one mailbox cannot be flooded through many forms.
    """
    if not is_rate_limiting_enabled():
        return True

    tenant = (tenancy.get_current_tenant_slug() or "default").lower().strip()
    # pat+1@example.com and pat@example.com are one mailbox.
    mailbox = re.sub(r"\+[^@]*@", "@", (email or "").strip().lower())
    key = f"{tenant}:{mailbox}"
    allowed, _, _ = rate_limiter.check(f"confirm_email:{purpose}", key, limit, window_sec)
    if allowed and purpose != "spot":
        # What one mailbox may get in an hour from everything but buying a spot, which has only its own limit.
        most = 10
        allowed, _, _ = rate_limiter.check("confirm_email_all", key, most, window_sec)
    return allowed


def check_form_forward_email_rate_limit(form_id: int, limit: int = 10, window_sec: int = 300) -> bool:
    """Tenant- and form-scoped rate limit for outbound form-forwarding emails."""
    if not is_rate_limiting_enabled():
        return True

    tenant = (tenancy.get_current_tenant_slug() or "default").lower().strip()
    allowed, _, _ = rate_limiter.check(f"{tenant}:forms_forward", str(form_id), limit, window_sec)
    return allowed


class SlidingWindowLimiter:
    """Thread-safe sliding-window counter keyed by (rule_key, client_ip)."""

    MAX_KEYS = 10000

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._windows: dict[tuple[str, str], int] = {}

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
            self._windows.clear()
        if is_shared_rate_limiting_enabled():
            try:
                with raw_connection() as conn:
                    conn.execute("TRUNCATE TABLE public.rate_limit_hits")
                    if not conn.autocommit:
                        conn.commit()
            except Exception:
                logger.warning("Could not clear shared rate limits", exc_info=True)

    def _evict_if_needed(self, now: float) -> None:
        if len(self._hits) < self.MAX_KEYS:
            return

        def expires(key: tuple[str, str]) -> float:
            q = self._hits[key]
            return q[-1] + self._windows.get(key, 0) if q else 0.0

        stale = [key for key in self._hits if expires(key) <= now]
        excess = len(self._hits) - len(stale) - self.MAX_KEYS + 1
        if excess > 0:
            # All still count, so forget those with the least time left.
            gone = set(stale)
            stale += heapq.nsmallest(excess, (key for key in self._hits if key not in gone), key=expires)
        for key in stale:
            del self._hits[key]
            self._windows.pop(key, None)

    def _check_shared(self, rule_key: str, client_ip: str, limit: int, window_sec: int) -> tuple[bool, int, int] | None:
        try:
            now = time.time()
            cutoff = now - window_sec
            with raw_connection() as conn, conn.transaction():
                conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"{rule_key}:{client_ip}",))
                if int(now * 10) % 50 == 0:
                    conn.execute(
                        "DELETE FROM public.rate_limit_hits "
                        "WHERE expires_at < %s OR (expires_at IS NULL AND hit_at < %s)",
                        (now, now - _UNDATED_HIT_SECONDS),
                    )
                conn.execute(
                    "DELETE FROM public.rate_limit_hits WHERE rule_key = %s AND client_ip = %s AND hit_at <= %s",
                    (rule_key, client_ip, cutoff),
                )
                rows = conn.execute(
                    "SELECT hit_at FROM public.rate_limit_hits "
                    "WHERE rule_key = %s AND client_ip = %s AND hit_at > %s ORDER BY hit_at ASC",
                    (rule_key, client_ip, cutoff),
                ).fetchall()
                if len(rows) >= limit:
                    oldest = float(rows[0][0])
                    retry_after = max(1, int(window_sec - (now - oldest)) + 1)
                    return False, 0, retry_after
                conn.execute(
                    "INSERT INTO public.rate_limit_hits (rule_key, client_ip, hit_at, expires_at) VALUES (%s, %s, %s, %s)",
                    (rule_key, client_ip, now, now + window_sec),
                )
                return True, max(0, limit - len(rows) - 1), 0
        except Exception:
            logger.warning("Shared rate limit unavailable; limiting in this process", exc_info=True)
            return None

    def check(self, rule_key: str, client_ip: str, limit: int, window_sec: int) -> tuple[bool, int, int]:
        client_ip = client_rate_key(client_ip)
        if is_shared_rate_limiting_enabled():
            shared = self._check_shared(rule_key, client_ip, limit, window_sec)
            if shared is not None:
                return shared
        now = time.monotonic()
        cutoff = now - window_sec
        k = (rule_key, client_ip)
        with self._lock:
            if k not in self._hits:
                self._evict_if_needed(now)
            q = self._hits[k]
            self._windows[k] = window_sec
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(window_sec - (now - q[0])) + 1)
                return False, 0, retry_after
            q.append(now)
            return True, max(0, limit - len(q)), 0


class LoginAttemptTracker:
    """Lock out repeated failed login attempts per (tenant, username, client_ip) and per (tenant, account)."""

    MAX_KEYS = 10000

    def __init__(self, max_failures: int = 8, account_max_failures: int = 20, lockout_sec: int = 300) -> None:
        self.max_failures = max_failures
        self.account_max_failures = account_max_failures
        self.lockout_sec = lockout_sec
        self._lock = threading.Lock()
        self._failures: dict[tuple[str, str], list[float]] = {}
        self._locked_until: dict[tuple[str, str], float] = {}
        self._account_failures: dict[str, list[float]] = {}
        self._account_locked_until: dict[str, float] = {}

    @staticmethod
    def _tenant_acct_key(username: str) -> str:
        if is_reserved_platform_username(username):
            # One account serves every tenant, so its failures are counted together.
            return f"platform:{username.lower().strip()}"
        tenant = (tenancy.get_current_tenant_slug() or "default").lower().strip()
        return f"{tenant}:{username.lower().strip()}"

    def reset(self) -> None:
        with self._lock:
            self._failures.clear()
            self._locked_until.clear()
            self._account_failures.clear()
            self._account_locked_until.clear()
        if is_shared_rate_limiting_enabled():
            try:
                with raw_connection() as conn:
                    conn.execute("TRUNCATE TABLE public.login_lockout_state")
                    if not conn.autocommit:
                        conn.commit()
            except Exception:
                logger.warning("Could not clear shared sign-in lockouts", exc_info=True)

    def _evict_if_needed(self, now: float, cutoff: float) -> None:
        if (
            len(self._failures) < self.MAX_KEYS
            and len(self._locked_until) < self.MAX_KEYS
            and len(self._account_failures) < self.MAX_KEYS
            and len(self._account_locked_until) < self.MAX_KEYS
        ):
            return
        for key in [k for k, u in self._locked_until.items() if u <= now]:
            del self._locked_until[key]
        for key in [k for k, ts in self._failures.items() if not ts or ts[-1] <= cutoff]:
            del self._failures[key]
        if len(self._failures) >= self.MAX_KEYS:
            for key in list(self._failures.keys())[: len(self._failures) - self.MAX_KEYS + 1]:
                del self._failures[key]
        for acct in [k for k, u in self._account_locked_until.items() if u <= now]:
            del self._account_locked_until[acct]
        for acct in [k for k, ts in self._account_failures.items() if not ts or ts[-1] <= cutoff]:
            del self._account_failures[acct]
        if len(self._account_failures) >= self.MAX_KEYS:
            for acct in list(self._account_failures.keys())[: len(self._account_failures) - self.MAX_KEYS + 1]:
                del self._account_failures[acct]

    def is_locked(self, username: str, client_ip: str, *, known_device: bool = False) -> int:
        """Seconds until this client may try again.

        A browser that has signed in to the account before (`known_device`) is not held up by
        other people's failures, so nobody can lock an account's owner out.
        """
        acct = self._tenant_acct_key(username)
        client_ip = client_rate_key(client_ip)
        if is_shared_rate_limiting_enabled():
            try:
                now_w = time.time()
                ip_key = f"ip:{acct}:{client_ip}"
                acct_key = f"acct:{acct}"
                with raw_connection() as conn:
                    rows = conn.execute(
                        "SELECT scope_key, locked_until FROM public.login_lockout_state WHERE scope_key IN (%s, %s)",
                        (ip_key, acct_key),
                    ).fetchall()
                rem = 0
                for r in rows:
                    skey, until = r["scope_key"], r["locked_until"]
                    if known_device and skey == acct_key:
                        continue
                    if float(until or 0) > now_w:
                        rem = max(rem, max(1, int(float(until) - now_w) + 1))
                return rem
            except Exception:
                logger.warning("Could not read the shared sign-in lockout", exc_info=True)
        k = (acct, client_ip)
        now = time.monotonic()
        with self._lock:
            rem = 0
            until = self._locked_until.get(k, 0.0)
            if until > now:
                rem = max(rem, max(1, int(until - now) + 1))
            elif k in self._locked_until:
                del self._locked_until[k]

            acct_until = self._account_locked_until.get(acct, 0.0)
            if acct_until > now and not known_device:
                rem = max(rem, max(1, int(acct_until - now) + 1))
            elif acct_until <= now and acct in self._account_locked_until:
                del self._account_locked_until[acct]
            return rem

    def record_failure(self, username: str, client_ip: str) -> int:
        acct = self._tenant_acct_key(username)
        client_ip = client_rate_key(client_ip)
        if is_shared_rate_limiting_enabled():
            try:
                now_w = time.time()
                cutoff_w = now_w - self.lockout_sec
                ip_key = f"ip:{acct}:{client_ip}"
                acct_key = f"acct:{acct}"
                locked = False
                with raw_connection() as conn, conn.transaction():
                    if int(now_w * 10) % 50 == 0:
                        # Limits of minutes and of hours share this table, so each row says how long it counts.
                        conn.execute(
                            "DELETE FROM public.login_lockout_state WHERE COALESCE(expires_at, updated_at + %s) < %s",
                            (_UNDATED_HIT_SECONDS, now_w))
                    for skey, max_f in ((ip_key, self.max_failures), (acct_key, self.account_max_failures)):
                        row = conn.execute(
                            "SELECT fail_times, locked_until FROM public.login_lockout_state WHERE scope_key = %s FOR UPDATE",
                            (skey,),
                        ).fetchone()
                        prev = row["fail_times"] if row and isinstance(row["fail_times"], list) else (_json.loads(row["fail_times"]) if row and row["fail_times"] else [])
                        fails = [float(t) for t in prev if float(t) > cutoff_w]
                        fails.append(now_w)
                        until = float(row["locked_until"]) if row and row["locked_until"] else 0.0
                        if len(fails) >= max_f:
                            until = now_w + self.lockout_sec
                            locked = True
                        conn.execute(
                            "INSERT INTO public.login_lockout_state (scope_key, fail_times, locked_until, updated_at, expires_at) "
                            "VALUES (%s, %s, %s, %s, %s) "
                            "ON CONFLICT (scope_key) DO UPDATE SET fail_times = EXCLUDED.fail_times, locked_until = EXCLUDED.locked_until, "
                            "updated_at = EXCLUDED.updated_at, expires_at = EXCLUDED.expires_at",
                            (skey, Jsonb(fails), until, now_w, max(until, now_w + self.lockout_sec)),
                        )
                return self.lockout_sec if locked else 0
            except Exception:
                logger.warning("Could not record a failed sign-in in the database", exc_info=True)
        k = (acct, client_ip)
        now = time.monotonic()
        cutoff = now - self.lockout_sec
        with self._lock:
            self._evict_if_needed(now, cutoff)
            fails = [t for t in self._failures.get(k, []) if t > cutoff]
            fails.append(now)
            self._failures[k] = fails
            locked = False
            if len(fails) >= self.max_failures:
                self._locked_until[k] = now + self.lockout_sec
                locked = True

            acct_fails = [t for t in self._account_failures.get(acct, []) if t > cutoff]
            acct_fails.append(now)
            self._account_failures[acct] = acct_fails
            if len(acct_fails) >= self.account_max_failures:
                self._account_locked_until[acct] = now + self.lockout_sec
                locked = True
            return self.lockout_sec if locked else 0

    def clear(self, username: str, client_ip: str) -> None:
        acct = self._tenant_acct_key(username)
        client_ip = client_rate_key(client_ip)
        if is_shared_rate_limiting_enabled():
            try:
                ip_key = f"ip:{acct}:{client_ip}"
                acct_key = f"acct:{acct}"
                with raw_connection() as conn, conn.transaction():
                    conn.execute(
                        "DELETE FROM public.login_lockout_state WHERE scope_key IN (%s, %s)",
                        (ip_key, acct_key),
                    )
            except Exception:
                logger.warning("Could not clear a shared sign-in lockout", exc_info=True)
        k = (acct, client_ip)
        with self._lock:
            self._failures.pop(k, None)
            self._locked_until.pop(k, None)
            self._account_failures.pop(acct, None)
            self._account_locked_until.pop(acct, None)


rate_limiter = SlidingWindowLimiter()
login_tracker = LoginAttemptTracker()
