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

"""Tools."""
"""Removing the assistant's keys leaves its other settings alone."""

import pytest

from app.ai_assistant import provider_settings
from tests.support.payments import sql
from tests.support.questions import agree

LIMIT, SITES = 7.5, ["https://1.1.1.1/"]


@pytest.fixture()
def configured(admin_client, monkeypatch):

    for name in ("GEMINI_API_KEY", "META_API_KEY", "META_AI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(provider_settings, "call_gemini", lambda *a, **k: {"candidates": []})
    admin_client.put("/api/modules/admin/ai_assistant", json={"enabled": True})
    res = admin_client.put("/api/ai/config", json={
        "api_key": "gemini-key-12345", "model": "gemini-3.8-flash", "daily_spend_limit_usd": LIMIT, "external_search_urls": SITES})
    assert res.status_code == 200, res.text


@pytest.mark.parametrize("which", ["", "?provider=gemini"])
def test_the_key_is_gone_and_the_limit_and_websites_stay(admin_client, configured, which):
    answer = agree(admin_client, "DELETE", f"/api/ai/config{which}").json()
    status = admin_client.get("/api/ai/status").json()
    for shown in (answer, status):
        assert (shown["configured"], shown["gemini_configured"], shown["model"], shown["source"]) == (False, False, "gemini-3.8-flash", "none")
    assert (status["daily_spend_limit_usd"], status["external_search_urls"]) == (LIMIT, SITES)


def test_removing_the_other_providers_key_keeps_this_one(admin_client, configured):
    assert admin_client.delete("/api/ai/config?provider=meta").json()["configured"] is True
    assert admin_client.get("/api/ai/status").json()["gemini_configured"] is True


def test_a_key_set_on_the_server_is_still_reported(admin_client, configured, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "server-key-12345")
    answer = agree(admin_client, "DELETE", "/api/ai/config").json()
    assert (answer["configured"], answer["source"]) == (True, "env")


def test_a_mistyped_provider_removes_no_key(admin_client, configured):
    assert admin_client.delete("/api/ai/config?provider=gemni").status_code == 422
    assert admin_client.get("/api/ai/status").json()["gemini_configured"] is True


@pytest.mark.parametrize(("which", "logged"), [("", "all"), ("?provider=gemini", "gemini"), ("?provider=meta", "meta")])
def test_the_audit_log_says_whose_key_was_removed(admin_client, configured, which, logged):
    agree(admin_client, "DELETE", f"/api/ai/config{which}")
    found = sql("SELECT summary FROM core_audit_log WHERE action = 'ai.clear_config' ORDER BY id DESC LIMIT 1")
    assert found == (f"Removed AI Assistant key ({logged})",)
