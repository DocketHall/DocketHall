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


"""Slows down guessing the second detail of a bill, without shutting out the customers who know it."""
from __future__ import annotations

from ..rate_limit import LoginAttemptTracker, client_rate_key

_MINUTE = 60
_HOUR = 60 * _MINUTE


class LookupGuard:
    """Counts wrong second details, and says how long a client must wait before the next try.

    Only a client's own wrong details make it wait, so nobody can keep a customer away from a bill:

    - One client may be wrong 5 times about a bill or account, and about all of them together 15 times in 15 minutes
      or 30 times in 6 hours. So one address cannot try the same amount on account after account.
    - When clients together have been wrong 15 times about one bill or account, each client gets a single try at it
      every hour. So guessing from many addresses needs a new one for every guess.
    """

    def __init__(self) -> None:
        self._client_limits = {
            "short": LoginAttemptTracker(max_failures=15, account_max_failures=15, lockout_sec=15 * _MINUTE),
            "long": LoginAttemptTracker(max_failures=30, account_max_failures=30, lockout_sec=6 * _HOUR),
        }
        self._bill = LoginAttemptTracker(max_failures=5, account_max_failures=15, lockout_sec=15 * _MINUTE)
        self._single_try = LoginAttemptTracker(max_failures=1, account_max_failures=1, lockout_sec=_HOUR)

    def wait(self, term: str, client_ip: str) -> int:
        """Seconds until this client may look up this bill or account, or 0."""
        client = client_rate_key(client_ip)
        waits = [limit.is_locked(f"bills-{name}:{client}", client) for name, limit in self._client_limits.items()]
        # A "known device" is not held up by what other clients did.
        waits.append(self._bill.is_locked(f"bill:{term}", client, known_device=True))
        if self._bill.is_locked(f"bill:{term}", client):
            waits.append(self._single_try.is_locked(f"bill-once:{term}:{client}", client))
        return max(waits)

    def record_wrong_detail(self, term: str, client_ip: str) -> None:
        client = client_rate_key(client_ip)
        for name, limit in self._client_limits.items():
            limit.record_failure(f"bills-{name}:{client}", client)
        self._bill.record_failure(f"bill:{term}", client)
        self._single_try.record_failure(f"bill-once:{term}:{client}", client)
