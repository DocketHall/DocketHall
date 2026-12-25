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
    from app.rate_limit import SlidingWindowLimiter

    limiter = SlidingWindowLimiter()
    for i in range(LIMIT + 20):
        limiter.check("rule", f"client-{i}", 5, 60)
    assert len(limiter._hits) == LIMIT, "Only as many are forgotten as must be"


def test_failed_sign_in_counts_are_bounded():
    from app.rate_limit import LoginAttemptTracker

    tracker = LoginAttemptTracker()
    for i in range(LIMIT + 20):
        tracker.record_failure(f"name-{i}", "203.0.113.5")
    assert len(tracker._failures) == LIMIT and len(tracker._account_failures) == LIMIT, "A flood must not wipe every count"
