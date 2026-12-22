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


"""Fixtures for the accounts tests."""

import pytest


@pytest.fixture()
def sent_emails(monkeypatch):
    """Emails that would have been sent, as (to, subject, body)."""
    from app import integrations

    sent = []
    monkeypatch.setattr(integrations, "send_direct_email", lambda to, subject, body, **_: sent.append((to, subject, body)) or True)
    return sent


@pytest.fixture()
def lockouts(monkeypatch):
    """Lockouts switched on, without the separate limit on requests per address."""
    from app import rate_limit

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setattr(rate_limit, "match_rate_limit_rule", lambda method, path: None)
    rate_limit.login_tracker.reset()
    yield rate_limit
    rate_limit.login_tracker.reset()


@pytest.fixture()
def support_account(monkeypatch):
    """The hosting provider's support account, which can sign in to any city."""
    creds = {"username": "support@host.example", "password": "Host-Support-Passw0rd"}
    monkeypatch.setenv("MANAGED_HOSTING", "true")
    monkeypatch.setenv("PLATFORM_SUPPORT_USERNAME", creds["username"])
    monkeypatch.setenv("PLATFORM_SUPPORT_PASSWORD", creds["password"])
    return creds
