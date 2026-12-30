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

"""When the hosting provider's support session stops working, and what its signing key needs."""

import logging
import time
from types import SimpleNamespace

import pytest

from app.auth import platform_support


@pytest.fixture()
def no_secrets(monkeypatch):
    """A server with nothing set to sign support sessions with."""
    for name in ("SESSION_SECRET", "PLATFORM_ADMIN_TOKEN"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(f"{name}_FILE", raising=False)
    for name in ("MANAGED_HOSTING", "MULTI_TENANT", "API_REPLICAS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(platform_support, "_FALLBACK_SIGNING_WARNED", False)


def test_managed_hosting_wants_a_signing_secret_of_at_least_16_characters(no_secrets, monkeypatch):
    monkeypatch.delenv("DOCKETHALL_TEST_PG", raising=False)
    monkeypatch.setenv("MANAGED_HOSTING", "true")
    monkeypatch.setenv("SESSION_SECRET", "x" * 15)
    with pytest.raises(RuntimeError, match="at least 16"):
        platform_support.platform_signing_key()
    monkeypatch.setenv("SESSION_SECRET", "x" * 16)
    assert len(platform_support.platform_signing_key()) == 32


@pytest.mark.parametrize(("replicas", "warned_of_replicas"), [("1", False), ("2", True)])
def test_the_missing_secret_warning_speaks_of_replicas_only_when_there_are_some(
    no_secrets, monkeypatch, caplog, replicas, warned_of_replicas
):
    monkeypatch.setenv("API_REPLICAS", replicas)
    with caplog.at_level(logging.WARNING):
        platform_support.platform_signing_key()
    assert "SESSION_SECRET" in caplog.text
    assert ("across replicas" in caplog.text) is warned_of_replicas


def test_a_support_session_ends_when_the_support_account_is_removed(api_client, support_account, monkeypatch):
    token = platform_support.issue_platform_token()
    assert platform_support.verify_platform_token(token) is True
    monkeypatch.delenv("PLATFORM_SUPPORT_USERNAME")
    assert platform_support.verify_platform_token(token) is False


def test_a_support_session_is_over_in_the_second_it_expires(api_client, support_account, monkeypatch):
    clock = SimpleNamespace(now=int(time.time()), time=lambda: clock.now)
    monkeypatch.setattr(platform_support, "_time", clock)
    token = platform_support.issue_platform_token()
    expires = int(token.split(".")[2])
    clock.now = expires - 1
    assert platform_support.verify_platform_token(token) is True
    clock.now = expires
    assert platform_support.verify_platform_token(token) is False
