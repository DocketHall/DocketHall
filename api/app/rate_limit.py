# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""In-memory sliding-window rate limiting and login brute-force protection."""

from __future__ import annotations

from collections import defaultdict, deque
import ipaddress
import os
import threading
import time

_TRUSTED_DEFAULT_NETS = (
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
)


def _is_trusted_proxy(host: str) -> bool:
    raw = (os.environ.get("TRUSTED_PROXIES") or "").strip()
    if raw == "*":
        return True
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return bool(raw and host in {h.strip() for h in raw.split(",") if h.strip()})
    if raw:
        for entry in raw.split(","):
            entry = entry.strip()
            if not entry:
                continue
            try:
                if addr in ipaddress.ip_network(entry, strict=False):
                    return True
            except ValueError:
                if host == entry:
                    return True
        return False
    return any(addr in net for net in _TRUSTED_DEFAULT_NETS)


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
        if not _is_trusted_proxy(hop):
            return hop
    return hops[0] if hops else peer

_RULES: list[tuple[str, str, int, int]] = [
    ("POST", "/api/login", 20, 60),
    ("POST", "/api/demo-login", 20, 60),
    ("POST", "/api/register", 10, 300),
    ("POST", "/api/password-reset", 5, 300),
    ("POST", "/api/change-password", 10, 300),
    ("POST", "/api/reauth", 10, 300),
    ("GET", "/api/auth/o365/login", 30, 60),
    ("GET", "/api/auth/o365/callback", 30, 60),
    ("POST", "/api/payments/checkout", 20, 60),
    ("POST", "/api/payments/verify-session", 30, 60),
    ("POST", "/api/payments/webhook", 60, 60),
    ("GET", "/api/payments/public/bill", 60, 60),
    ("GET", "/api/payments/bills/public-lookup", 60, 60),
    ("POST", "/api/payments/public/bills/contest", 20, 60),
    ("POST", "/api/complaints/public", 30, 60),
    ("GET", "/api/complaints/public-log", 30, 60),
    ("GET", "/api/complaints/public-lookup", 60, 60),
    ("POST", "/api/complaints/work-orders/public", 30, 60),
    ("GET", "/api/complaints/work-orders/public-lookup", 60, 60),
    ("GET", "/api/records/public", 30, 60),
    ("POST", "/api/records/requests/public", 30, 60),
    ("GET", "/api/records/requests/public-lookup", 60, 60),
    ("GET", "/api/records/requests/public-download", 30, 60),
    ("POST", "/api/calendar/reservations/public", 30, 60),
    ("GET", "/api/calendar/reservations/public-lookup", 60, 60),
    ("GET", "/api/calendar/programs/registrations/public-lookup", 60, 60),
    ("GET", "/api/codification/public/full.pdf", 10, 60),
    ("POST", "/api/pdf/check", 20, 60),
    ("POST", "/api/pdf/remediate", 10, 60),
    ("POST", "/api/pdf/accessible-html", 10, 60),
    ("POST", "/api/subscriptions/subscribe", 20, 60),
    ("GET", "/api/subscriptions/unsubscribe", 30, 60),
    ("POST", "/api/subscriptions/bulletin", 5, 300),
    ("POST", "/api/ai/public/command", 20, 300),
    ("GET", "/api/permits/public/lookup", 60, 60),
    ("GET", "/api/public/search", 60, 60),
    ("GET", "/api/public/share-card", 60, 60),
    ("GET", "/api/public/transparency", 30, 60),
    ("GET", "/api/public/performance", 30, 60),
    ("GET", "/api/public/performance.csv", 30, 60),
    ("GET", "/api/calendar/public/ics", 30, 60),
    ("GET", "/api/blog/rss.xml", 30, 60),
    ("POST", "/api/utilities/accounts/apply", 15, 300),
    ("POST", "/api/utilities/mail-webhook", 60, 60),
    ("POST", "/api/integrations/webhooks", 20, 60),
    ("GET", "/api/platform/tenants", 20, 60),
    ("POST", "/api/platform/tenants", 20, 60),
    ("PATCH", "/api/platform/tenants", 20, 60),
]


def is_rate_limiting_enabled() -> bool:
    raw = os.environ.get("RATE_LIMIT_ENABLED", "").strip().lower()
    if raw in ("1", "true", "yes"):
        return True
    if raw in ("0", "false", "no"):
        return False
    return os.environ.get("CIVICDESK_TEST_PG", "").strip() != "1"


def match_rate_limit_rule(method: str, path: str) -> tuple[str, int, int] | None:
    m = method.upper()
    for rule_m, prefix, limit, window in _RULES:
        if m == rule_m and (path == prefix or path.startswith(prefix + "/")):
            return prefix, limit, window
    if m == "GET":
        if path.startswith("/api/payments/public/bills/") and path.endswith("/receipt.pdf"):
            return "/api/payments/public/bills/receipt.pdf", 30, 60
        if path.startswith("/api/complaints/documents/") and path.endswith("/download"):
            return "/api/complaints/documents/download", 30, 60
        if path.startswith("/api/records/public/files/") and path.endswith("/download"):
            return "/api/records/public/files/download", 30, 60
        if path.startswith("/api/agendas/public/") and (
            path.endswith("/packet.pdf") or path.endswith("/minutes.pdf")
        ):
            return "/api/agendas/public/pdf", 20, 60
        if path.startswith("/api/codification/sections/") and path.endswith("/pdf"):
            return "/api/codification/sections/pdf", 20, 60
    if m == "POST":
        if path.startswith("/api/forms/public/") and path.endswith("/submit"):
            return "/api/forms/public/submit", 30, 60
        if path.startswith("/api/agendas/public/") and path.endswith("/speakers"):
            return "/api/agendas/public/speakers", 20, 60
        if path.startswith("/api/agendas/public/") and path.endswith("/comments"):
            return "/api/agendas/public/comments", 20, 60
        if path.startswith("/api/blog/public/posts/") and path.endswith("/comments"):
            return "/api/blog/public/posts/comments", 20, 60
        if path.startswith("/api/notices/public/") and path.endswith("/respond"):
            return "/api/notices/public/respond", 20, 60
        if path.startswith("/api/calendar/programs/") and path.endswith("/register"):
            return "/api/calendar/programs/register", 20, 60
        if path.startswith("/api/gallery/public/photos/") and path.endswith("/like"):
            return "/api/gallery/public/photos/like", 60, 60
        if path == "/api/complaints":
            return "/api/complaints", 30, 60
        if path.startswith("/api/complaints/") and path.endswith("/messages"):
            return "/api/complaints/messages", 20, 60
        if path.startswith("/api/complaints/") and path.endswith("/documents"):
            return "/api/complaints/documents", 15, 60
        if path == "/api/permits/contractors/mine/coi":
            return "/api/permits/contractors/mine/coi", 5, 600
    return None


def check_public_confirm_email_rate_limit(email: str, limit: int = 3, window_sec: int = 3600) -> bool:
    """Tenant-scoped rate limit for unauthenticated confirmation emails."""
    if not is_rate_limiting_enabled():
        return True
    from .tenancy import get_current_tenant_slug

    tenant = (get_current_tenant_slug() or "default").lower().strip()
    key = f"{tenant}:{(email or '').strip().lower()}"
    allowed, _, _ = rate_limiter.check("public_confirm_email", key, limit, window_sec)
    return allowed


class SlidingWindowLimiter:
    """Thread-safe sliding-window counter keyed by (rule_key, client_ip)."""

    MAX_KEYS = 10000

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    def _evict_if_needed(self, cutoff: float) -> None:
        if len(self._hits) < self.MAX_KEYS:
            return
        stale = [key for key, q in self._hits.items() if not q or q[-1] <= cutoff]
        for key in stale:
            del self._hits[key]
        if len(self._hits) >= self.MAX_KEYS:
            for key in list(self._hits.keys())[: len(self._hits) - self.MAX_KEYS + 1]:
                del self._hits[key]

    def check(self, rule_key: str, client_ip: str, limit: int, window_sec: int) -> tuple[bool, int, int]:
        now = time.monotonic()
        cutoff = now - window_sec
        k = (rule_key, client_ip)
        with self._lock:
            if k not in self._hits:
                self._evict_if_needed(cutoff)
            q = self._hits[k]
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
        from .tenancy import get_current_tenant_slug

        tenant = (get_current_tenant_slug() or "default").lower().strip()
        return f"{tenant}:{username.lower().strip()}"

    def reset(self) -> None:
        with self._lock:
            self._failures.clear()
            self._locked_until.clear()
            self._account_failures.clear()
            self._account_locked_until.clear()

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

    def is_locked(self, username: str, client_ip: str) -> int:
        acct = self._tenant_acct_key(username)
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
            if acct_until > now:
                rem = max(rem, max(1, int(acct_until - now) + 1))
            elif acct in self._account_locked_until:
                del self._account_locked_until[acct]
            return rem

    def record_failure(self, username: str, client_ip: str) -> int:
        acct = self._tenant_acct_key(username)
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
        k = (acct, client_ip)
        with self._lock:
            self._failures.pop(k, None)
            self._locked_until.pop(k, None)
            self._account_failures.pop(acct, None)
            self._account_locked_until.pop(acct, None)


rate_limiter = SlidingWindowLimiter()
login_tracker = LoginAttemptTracker()
