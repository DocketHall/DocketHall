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

"""Changing the assistant's settings: which keys are accepted, what stays, and what the screen shows."""

import pytest

from app.ai_assistant import providers
from tests.support.assistant import fake_provider
from tests.support.questions import agree

SITES = ["https://1.1.1.1/"]


@pytest.fixture()
def configure(admin_client, monkeypatch):
    fake_provider(monkeypatch, "OK")
    for name in ("GEMINI_API_KEY", "META_API_KEY", "META_AI_API_KEY", "AI_DAILY_SPEND_LIMIT_USD"):
        monkeypatch.delenv(name, raising=False)
    return lambda **body: agree(admin_client, "PUT", "/api/ai/config", json={"model": "gemini-3.8-flash", **body})


def status(client):
    return client.get("/api/ai/status").json()


def test_a_key_of_ten_characters_is_long_enough_and_nine_are_not(configure):
    refused = configure(api_key="k" * 9)
    assert (refused.status_code, refused.json()["detail"]) == (400, "Gemini API key is required")
    assert configure(api_key="k" * 10).status_code == 200


def test_the_websites_stay_when_a_change_does_not_name_them(admin_client, configure):
    assert configure(api_key="gemini-key-12345", external_search_urls=SITES).status_code == 200
    assert configure(daily_spend_limit_usd=3).json()["external_search_urls"] == SITES
    assert status(admin_client)["external_search_urls"] == SITES


def test_the_public_assistant_is_told_which_websites_it_may_link_to(admin_client, anon_client, configure):
    def public_status(shown):
        module = {"enabled": True, "features": {"public_front_page": shown}}
        assert admin_client.patch("/api/modules/admin/ai_assistant", json=module).status_code == 200
        return anon_client.get("/api/ai/public/status").json()

    assert configure(api_key="gemini-key-12345", external_search_urls=SITES).status_code == 200
    assert public_status(True) == {"enabled": True, "configured": True, "external_search_urls": SITES}
    assert public_status(False) == {"enabled": False, "configured": False, "external_search_urls": []}


@pytest.mark.parametrize("removed,left", [("meta", (True, False)), ("gemini", (False, True))])
def test_removing_one_providers_key_keeps_the_others(admin_client, configure, removed, left):
    assert configure(api_key="gemini-key-12345", meta_api_key="meta-key-12345").status_code == 200
    assert agree(admin_client, "DELETE", f"/api/ai/config?provider={removed}").status_code == 200
    shown = status(admin_client)
    assert (shown["gemini_configured"], shown["meta_configured"]) == left


def test_a_new_key_is_tried_and_saved_when_the_limit_is_used_up(configure):
    assert configure(api_key="gemini-key-12345", daily_spend_limit_usd=1).status_code == 200
    providers.record_token_usage("gemini-3.8-flash", 0, 0, 5.0)
    assert configure(api_key="another-key-12345").status_code == 200


@pytest.mark.parametrize("limit,remaining", [(2, 1.5), (0, None)])
def test_the_screen_shows_what_is_left_of_the_limit(admin_client, configure, limit, remaining):
    assert configure(api_key="gemini-key-12345", daily_spend_limit_usd=limit).status_code == 200
    providers.record_token_usage("gemini-3.8-flash", 0, 0, 0.5)
    spent = status(admin_client)["today_spend_usd"]
    assert status(admin_client)["budget_remaining_usd"] == (None if remaining is None else pytest.approx(limit - spent))
    assert spent >= 0.5
