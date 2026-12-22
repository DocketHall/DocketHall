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


"""One address can only sign up to speak, or read the list, so often."""

import pytest


@pytest.mark.parametrize(("method", "allowed"), [("POST", 20), ("GET", 60)])
def test_speaker_requests_are_limited(anon_client, monkeypatch, method, allowed):
    from app.rate_limit import rate_limiter

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    rate_limiter.reset()
    try:
        codes = [anon_client.request(method, "/api/agendas/public/999999/speakers", json={}).status_code for _ in range(allowed + 1)]
    finally:
        rate_limiter.reset()
    assert 429 not in codes[:-1]
    assert codes[-1] == 429
