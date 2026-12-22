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


"""Old failed sign-ins are forgotten, but not while they still count."""

from types import SimpleNamespace

from tests.support.payments import sql


def test_only_old_failures_are_forgotten(api_client, monkeypatch):
    from app import rate_limit

    clock = SimpleNamespace(now=10_000.0, monotonic=lambda: clock.now)
    clock.time = clock.monotonic
    monkeypatch.setattr(rate_limit, "time", clock)
    monkeypatch.setattr(rate_limit, "is_shared_rate_limiting_enabled", lambda: True)
    tracker = rate_limit.LoginAttemptTracker(max_failures=5, lockout_sec=100)

    def fail(name, at):
        clock.now = 10_000.0 + at
        tracker.record_failure(name, "203.0.113.1")
        return sql("SELECT count(*) FROM public.login_lockout_state WHERE scope_key LIKE '%%pat%%'")[0]

    assert fail("pat", 0) == 2
    assert fail("pat", 90) == 2
    assert fail("sam", 150) == 2
    assert fail("sam", 500) == 0
