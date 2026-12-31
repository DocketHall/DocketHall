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


"""Counting attempts must not let a flood of made-up names or addresses fill the server's memory."""

LIMIT = 10_000


def test_request_counts_are_bounded():
    from app.limits.rate_limit import SlidingWindowLimiter

    limiter = SlidingWindowLimiter()
    for i in range(LIMIT + 20):
        limiter.check("rule", f"client-{i}", 5, 60)
    assert len(limiter._hits) == LIMIT, "Only as many are forgotten as must be"


def test_failed_sign_in_counts_are_bounded():
    from app.limits.rate_limit import LoginAttemptTracker

    tracker = LoginAttemptTracker()
    for i in range(LIMIT + 20):
        tracker.record_failure(f"name-{i}", "203.0.113.5")
    assert len(tracker._failures) == LIMIT and len(tracker._account_failures) == LIMIT, "A flood must not wipe every count"


def test_no_more_request_counts_than_the_limit_are_ever_kept():
    from app.limits.rate_limit import SlidingWindowLimiter

    limiter = SlidingWindowLimiter()
    limiter.MAX_KEYS = 3
    for i in range(8):
        limiter.check("rule", f"client-{i}", 5, 60)
        assert len(limiter._hits) <= 3


def test_no_more_failed_sign_in_counts_than_the_limit_are_ever_kept():
    from app.limits.rate_limit import LoginAttemptTracker

    one_name, many_names = (LoginAttemptTracker(max_failures=100, account_max_failures=100) for _ in range(2))
    one_name.MAX_KEYS = many_names.MAX_KEYS = 3
    for i in range(8):
        one_name.record_failure("pat", f"198.51.100.{i}")
        assert len(one_name._failures) <= 3
        many_names.record_failure(f"name-{i}", "203.0.113.5")
        assert len(many_names._account_failures) <= 3
