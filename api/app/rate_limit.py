# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+

"""In-memory sliding-window rate limiting and login brute-force protection."""

from collections import defaultdict, deque
import os
import threading
import time

_RULES: list[tuple[str, str, int, int]] = [
    ("POST", "/api/login", 20, 60),
    ("POST", "/api/register", 10, 300),
    ("POST", "/api/password-reset", 5, 300),
    ("POST", "/api/complaints/public", 30, 60),
    ("POST", "/api/records/requests/public", 30, 60),
    ("POST", "/api/calendar/reservations/public", 30, 60),
    ("POST", "/api/subscriptions/subscribe", 20, 60),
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
    if m == "POST" and path.startswith("/api/forms/public/") and path.endswith("/submit"):
        return "/api/forms/public/submit", 30, 60
    return None


class SlidingWindowLimiter:
    """Thread-safe sliding-window counter keyed by (rule_key, client_ip)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    def check(self, rule_key: str, client_ip: str, limit: int, window_sec: int) -> tuple[bool, int, int]:
        now = time.monotonic()
        cutoff = now - window_sec
        k = (rule_key, client_ip)
        with self._lock:
            q = self._hits[k]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(window_sec - (now - q[0])) + 1)
                return False, 0, retry_after
            q.append(now)
            return True, max(0, limit - len(q)), 0


class LoginAttemptTracker:
    """Lock out repeated failed login attempts for (username, client_ip)."""

    def __init__(self, max_failures: int = 8, lockout_sec: int = 300) -> None:
        self.max_failures = max_failures
        self.lockout_sec = lockout_sec
        self._lock = threading.Lock()
        self._failures: dict[tuple[str, str], list[float]] = {}
        self._locked_until: dict[tuple[str, str], float] = {}

    def reset(self) -> None:
        with self._lock:
            self._failures.clear()
            self._locked_until.clear()

    def is_locked(self, username: str, client_ip: str) -> int:
        k = (username.lower().strip(), client_ip)
        now = time.monotonic()
        with self._lock:
            until = self._locked_until.get(k, 0.0)
            if until > now:
                return max(1, int(until - now) + 1)
            if k in self._locked_until:
                del self._locked_until[k]
            return 0

    def record_failure(self, username: str, client_ip: str) -> int:
        k = (username.lower().strip(), client_ip)
        now = time.monotonic()
        cutoff = now - self.lockout_sec
        with self._lock:
            fails = [t for t in self._failures.get(k, []) if t > cutoff]
            fails.append(now)
            self._failures[k] = fails
            if len(fails) >= self.max_failures:
                self._locked_until[k] = now + self.lockout_sec
                return self.lockout_sec
            return 0

    def clear(self, username: str, client_ip: str) -> None:
        k = (username.lower().strip(), client_ip)
        with self._lock:
            self._failures.pop(k, None)
            self._locked_until.pop(k, None)


rate_limiter = SlidingWindowLimiter()
login_tracker = LoginAttemptTracker()
