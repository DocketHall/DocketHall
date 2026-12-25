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

"""When the day's limit stops a call, what counts towards it, and which model and key are used."""

import io
import json
import urllib.request

import pytest
from fastapi import HTTPException

from app.ai_assistant import providers
from tests.support.assistant import sql

GEMINI = "gemini-3.8-flash"
ASK = {"contents": [{"role": "user", "parts": [{"text": "Hello"}]}]}


@pytest.fixture(autouse=True)
def server_settings(api_client, monkeypatch):
    for name in ("GEMINI_API_KEY", "META_API_KEY", "META_AI_API_KEY", "GEMINI_MODEL", "AI_DAILY_SPEND_LIMIT_USD"):
        monkeypatch.delenv(name, raising=False)


def test_a_limit_of_zero_is_no_limit(monkeypatch):
    monkeypatch.setenv("AI_DAILY_SPEND_LIMIT_USD", "0")
    monkeypatch.setattr(urllib.request, "urlopen", lambda *_a, **_k: io.BytesIO(json.dumps({"candidates": []}).encode()))
    assert providers.call_gemini("test-key-12345", GEMINI, ASK) == {"candidates": []}


def test_a_call_still_running_counts_towards_the_limit(monkeypatch):
    # The estimate held for one call is the whole limit.
    monkeypatch.setenv("AI_DAILY_SPEND_LIMIT_USD", "0.01")
    with providers._reserve_daily_budget(True):
        with pytest.raises(HTTPException, match="Daily AI spend limit"), providers._reserve_daily_budget(True):
            pass


def test_a_residents_call_still_running_counts_towards_their_share(monkeypatch):
    monkeypatch.setenv("AI_DAILY_SPEND_LIMIT_USD", "0.02")
    with providers._reserve_daily_budget(True, public=True):
        with pytest.raises(HTTPException, match="public assistant's share"), providers._reserve_daily_budget(True, public=True):
            pass
        with providers._reserve_daily_budget(True):
            pass


def test_yesterdays_spending_is_not_counted_today():
    sql(
        "INSERT INTO ai_daily_usage (usage_date, request_count, estimated_cost_usd, public_cost_usd) "
        "VALUES (CURRENT_DATE - 1, 4, 0.75, 0.25)"
    )
    assert providers.get_today_usage() == (0.0, 0)
    assert providers.get_today_public_spend() == 0.0


@pytest.mark.parametrize("named,used", [
    ("gemini-3.8-pro", "gemini-3.8-pro"),
    ("gemini-1.0-retired", providers.DEFAULT_GEMINI_MODEL),
    ("muse-retired-0.1", providers.DEFAULT_MUSE_MODEL),
])
def test_a_model_that_is_no_longer_offered_is_replaced_by_its_providers_default(monkeypatch, named, used):
    monkeypatch.setenv("GEMINI_MODEL", named)
    assert providers.load_gemini_config()[1] == used


def test_a_muse_model_is_called_with_the_meta_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-key-12345")
    monkeypatch.setenv("META_API_KEY", "meta-key-12345")
    monkeypatch.setenv("GEMINI_MODEL", providers.DEFAULT_MUSE_MODEL)
    assert providers.load_gemini_config() == ("meta-key-12345", providers.DEFAULT_MUSE_MODEL, "env")
