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

"""A hosting provider is told at startup about every secret that is not kept in a secret file."""

import logging

import pytest

SECRETS = ["PLATFORM_ADMIN_TOKEN", "SESSION_SECRET", "SECRETS_ENCRYPTION_KEY", "SMTP_PASSWORD", "GEMINI_API_KEY", "META_API_KEY",
           "META_AI_API_KEY", "PLATFORM_SUPPORT_PASSWORD", "POSTGRES_PASSWORD", "S3_SECRET_KEY"]


@pytest.fixture()
def warnings(monkeypatch, caplog):
    """Start with none of the secrets set, and return what is logged about them."""
    from app import main

    monkeypatch.delenv("DOCKETHALL_TEST_PG", raising=False)
    monkeypatch.setenv("MANAGED_HOSTING", "true")
    for name in SECRETS:
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(f"{name}_FILE", raising=False)

    def look():
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger=main.logger.name):
            main._warn_plaintext_managed_secrets()
        return caplog.messages

    return look


@pytest.mark.parametrize("name", SECRETS)
def test_a_secret_in_the_environment_is_reported_without_its_value(warnings, monkeypatch, name):
    assert warnings() == []
    monkeypatch.setenv(name, "hunter2")
    [message] = warnings()
    assert f"{name} is supplied" in message and "hunter2" not in message
    monkeypatch.setenv(f"{name}_FILE", "/run/secrets/x")
    assert warnings() == []


def test_a_city_that_runs_its_own_server_is_not_warned(warnings, monkeypatch):
    monkeypatch.setenv("SESSION_SECRET", "hunter2")
    monkeypatch.delenv("MANAGED_HOSTING")
    assert warnings() == []
