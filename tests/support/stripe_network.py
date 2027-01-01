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
"""Stands in for the network under Stripe's library, so that a test sees what is sent and says what comes back."""

import json

import stripe


class StripeNetwork(stripe.HTTPClient):
    """Stands in for the network under Stripe's library."""

    name = "test"

    def __init__(self, code=200, body=None, fails=0):
        super().__init__()
        self.code, self.body, self.fails, self.asked = code, body or {}, fails, []

    def request(self, method, url, headers, post_data=None):
        self.asked.append((method, url, headers, post_data))
        if len(self.asked) <= self.fails:
            raise stripe.APIConnectionError("internal-socket-detail", should_retry=True)
        return self.body if isinstance(self.body, str) else json.dumps(self.body), self.code, {}

    def _sleep_time_seconds(self, *_args, **_kwargs):
        return 0


def stripe_answers(monkeypatch, **how) -> StripeNetwork:
    network = StripeNetwork(**how)
    monkeypatch.setattr(stripe, "RequestsClient", lambda **_: network)
    return network
