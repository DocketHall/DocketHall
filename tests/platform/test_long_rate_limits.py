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


"""A limit over a long time is counted for all of that time."""

from types import SimpleNamespace

import pytest

from app.limits import rate_limit
from tests.support.payments import sql

LONG = 86400


def _clock(monkeypatch):
    clock = SimpleNamespace(now=1_000_000.0, time=lambda: clock.now, monotonic=lambda: clock.now)
    monkeypatch.setattr(rate_limit, "time", clock)
    return clock


@pytest.fixture()
def clock(monkeypatch):
    """The time that limits kept in this process go by."""
    monkeypatch.setenv("SHARED_RATE_LIMIT", "false")
    return _clock(monkeypatch)


@pytest.fixture()
def shared_clock(api_client, monkeypatch):
    """The time that limits kept in the database go by."""
    monkeypatch.setenv("SHARED_RATE_LIMIT", "true")
    limiter = rate_limit.SlidingWindowLimiter()
    limiter.reset()
    yield _clock(monkeypatch)
    limiter.reset()


def _held(rule):
    return sql("SELECT count(*) FROM public.rate_limit_hits WHERE rule_key = %s", rule)[0]


def test_with_shared_limits_a_long_limit_outlasts_the_sweep(shared_clock):
    limiter = rate_limit.SlidingWindowLimiter()

    def long():
        return limiter.check("long", "visitor", 1, LONG)[0]

    assert long() is True
    shared_clock.now += LONG - 60
    limiter.check("short", "visitor", 5, 60)
    assert long() is False


def test_with_shared_limits_each_request_is_swept_after_its_own_time(shared_clock):
    limiter = rate_limit.SlidingWindowLimiter()
    limiter.check("short", "visitor", 5, 60)
    shared_clock.now += 120
    limiter.check("other", "visitor", 5, 60)
    assert _held("short") == 0


def test_with_shared_limits_a_visitor_deletes_only_their_own_requests(shared_clock):
    """Nobody waits for the rows of another visitor, whom the lock does not hold back."""
    limiter = rate_limit.SlidingWindowLimiter()
    for visitor in ("one", "other"):
        limiter.check("short", visitor, 5, 60)
    shared_clock.now += 61
    limiter.check("short", "one", 5, 60)
    assert _held("short") == 2


def test_with_shared_limits_a_request_with_no_expiry_is_kept_for_a_day(shared_clock):
    sql(
        "INSERT INTO public.rate_limit_hits (rule_key, client_ip, hit_at) VALUES ('undated', 'visitor', %s)",
        shared_clock.now - LONG + 60,
    )
    limiter = rate_limit.SlidingWindowLimiter()
    limiter.check("short", "visitor", 5, 60)
    assert _held("undated") == 1
    shared_clock.now += 120
    limiter.check("short", "visitor", 5, 60)
    assert _held("undated") == 0


@pytest.mark.parametrize("pause", [0, 120])
def test_a_long_limit_is_kept_when_many_short_ones_fill_the_memory(clock, pause):
    limiter = rate_limit.SlidingWindowLimiter()
    limiter.MAX_KEYS = 3

    def long():
        return limiter.check("long", "visitor", 1, LONG)[0]

    assert long() is True
    clock.now += pause
    for i in range(8):
        limiter.check("short", f"visitor-{i}", 5, 60)
        assert len(limiter._hits) <= 3
    assert long() is False


def test_counts_whose_time_has_passed_are_forgotten_together(clock):
    limiter = rate_limit.SlidingWindowLimiter()
    limiter.MAX_KEYS = 3
    for i in range(3):
        limiter.check("short", f"visitor-{i}", 5, 60)
    clock.now += 60
    limiter.check("short", "newcomer", 5, 60)
    assert list(limiter._hits) == [("short", "newcomer")]
