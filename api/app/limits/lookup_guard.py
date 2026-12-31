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


"""Slows down guessing at the public lookups, without shutting out the people who know the answer.

These limits always hold, also when ``RATE_LIMIT_ENABLED`` is off: they protect what residents told the city.
"""
from __future__ import annotations

import math
import re
from collections.abc import Callable

from fastapi import HTTPException, Request

from .rate_limit import LoginAttemptTracker, client_rate_key, get_client_ip
from ..text.words import counted

_MINUTE = 60
_HOUR = 60 * _MINUTE

_client_limits = {
    "short": LoginAttemptTracker(max_failures=15, account_max_failures=15, lockout_sec=15 * _MINUTE),
    "long": LoginAttemptTracker(max_failures=30, account_max_failures=30, lockout_sec=6 * _HOUR),
}
_per_bill = LoginAttemptTracker(max_failures=5, account_max_failures=15, lockout_sec=15 * _MINUTE)
_single_try = LoginAttemptTracker(max_failures=1, account_max_failures=1, lockout_sec=_HOUR)


def forget_wrong_guesses() -> None:
    for tracker in (*_client_limits.values(), _per_bill, _single_try):
        tracker.reset()


def _refuse_for(seconds: int, what: str) -> None:
    if seconds:
        minutes = math.ceil(seconds / 60)
        raise HTTPException(
            status_code=429,
            detail=f"Too many wrong {what} were entered. Try again in {counted(minutes, 'minute')}, or contact the city.",
            headers={"Retry-After": str(seconds)},
        )


def _client_wait(lookup: str, client: str) -> int:
    return max(limit.is_locked(f"{lookup}-{name}:{client}", client) for name, limit in _client_limits.items())


def _count_for_client(lookup: str, client: str) -> None:
    for name, limit in _client_limits.items():
        limit.record_failure(f"{lookup}-{name}:{client}", client)


class BillGuard:
    """Counts wrong second details of bills, and says how long a client must wait before the next try.

    Only a client's own wrong details make it wait, so nobody can keep a customer away from a bill:

    - One client may be wrong 5 times about a bill or account, and about all of them together 15 times in 15 minutes
      or 30 times in 6 hours. So one address cannot try the same amount on account after account.
    - When clients together have been wrong 15 times about one bill or account, each client gets a single try at it
      every hour. So guessing from many addresses needs a new one for every guess.
    """

    def refuse_if_waiting(self, term: str, request: Request) -> None:
        client = client_rate_key(get_client_ip(request))
        # A "known device" is not held up by what other clients did.
        waits = [_client_wait("bills", client), _per_bill.is_locked(f"bill:{term}", client, known_device=True)]
        if _per_bill.is_locked(f"bill:{term}", client):
            waits.append(_single_try.is_locked(f"bill-once:{term}:{client}", client))
        _refuse_for(max(waits), "details")

    def record_wrong_detail(self, term: str, request: Request) -> None:
        client = client_rate_key(get_client_ip(request))
        _count_for_client("bills", client)
        _per_bill.record_failure(f"bill:{term}", client)
        _single_try.record_failure(f"bill-once:{term}:{client}", client)


class NumberGuard:
    """Finds a record for anyone who knows its number, which ends in random characters.

    Every wrong guess is a different number, so they are counted for each client and not for each number: 15 in
    15 minutes or 30 in 6 hours. A number of another form belongs to no record and is not looked up or counted.
    """

    def __init__(self, lookup: str, form: str) -> None:
        self._lookup = lookup
        self._form = re.compile(form)

    def find[T](self, typed: str, request: Request, read: Callable[[str], T | None]) -> T | None:
        """What ``read`` finds for the number, given to it in capitals."""
        number = typed.strip().upper()
        if not self._form.fullmatch(number):
            return None
        client = client_rate_key(get_client_ip(request))
        _refuse_for(_client_wait(self._lookup, client), "numbers")
        found = read(number)
        if found is None:
            _count_for_client(self._lookup, client)
        return found
